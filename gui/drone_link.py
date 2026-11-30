"""
Verbinding met één drone, voor de interface en voor main.py.

Regelt:
  - verbinden, verbreken en automatisch opnieuw verbinden
  - controle voor de start (accu, decks, sensoren, radio)
  - live telemetrie (positie, houding, gyro, versnelling, afstanden, accu, motoren)
  - handbesturing (opstijgen, bewegen, landen, motoren uit), binnen de kamer
    en op afstand van de andere drones
  - parameters lezen en schrijven (LED's, propellertest, positie resetten)

Dezelfde klasse werkt met een echte Crazyflie en met de simulator (zie drivers/).
"""

import math
import threading
import time
from types import SimpleNamespace

import config
from core import decks as deck_info
from core.safety import border_limit, border_rect
from core.errors import explain
from core.sensors import (RANGE_NAMES, decode_supervisor, mm_to_m, supervisor_problem,
                          supervisor_text, to_world)
from drivers import log_names, open_link, param_names, watch_log
from gui.aideck import CameraStream

GYRO_STILL = 4.0      # graden per seconde: daaronder staat de drone stil
MAX_YAW_RATE = 90.0   # graden/s
MAX_CLIMB = 0.5       # m/s
MIN_HEIGHT = 0.15
MOTOR_TEST_POWER = 12000   # van 65535, net genoeg om te draaien, niet om op te stijgen
MOTOR_TEST_TIME = 0.8      # s per motor
GROUND_Z = 0.08    # m: lager dan dit en niet aan het vliegen = op de grond
ARM_WAIT = 1.0     # s wachten na het armen, voor het opstijgen
DEADMAN = 0.5         # s zonder stuurcommando -> stil hangen


def _clamp(value, low, high):
    return max(low, min(high, value))


class GuardedCommander:
    """
    Zit tussen de code en de echte commander.
    Na 'motoren uit' worden alle stuurcommando's genegeerd, ook die van de missie.
    """

    def __init__(self, commander):
        self._c = commander
        self.killed = False

    def send_hover_setpoint(self, vx, vy, yawrate, z):
        if self.killed:
            self._c.send_stop_setpoint()
        else:
            self._c.send_hover_setpoint(vx, vy, yawrate, z)

    def send_stop_setpoint(self):
        self._c.send_stop_setpoint()

    def send_notify_setpoint_stop(self, *args):
        self._c.send_notify_setpoint_stop(*args)


class DroneLink:
    def __init__(self, name, cfg, hub):
        self.name = name
        self.cfg = cfg
        self.hub = hub
        # offline, connecting, reconnecting, connected, testing, flying, mission, error
        self.status = "offline"
        self.mode = "idle"        # idle, manual, mission, test
        self._ground_xy = None    # vaste plek zolang de drone op de grond staat
        self._held = None         # rustige waarden zolang hij stil op de grond staat
        self.scf = None
        self.guard = None
        self.led_on = False
        self.target_z = cfg["height"]
        self.decks_present = None  # lijst met deck-ids, bijv. ["bcFlow2", "bcBuzzer"]
        self.deck_results = {}     # deck-id -> {"busy", "ok", "text"}
        self.params = []           # alle parameters van deze drone
        self.logs = []             # alle logvariabelen van deze drone
        self.watch_names = []      # logvariabelen die de gebruiker wil zien
        self._watch = None
        self.raw = {}              # laatste waarde van elke ontvangen logvariabele
        self.camera = CameraStream()
        self.checks = []          # uitkomst van de laatste controle voor de start
        self.blocked = ""         # waarom handbesturing nu beperkt wordt
        self.reconnect_try = 0
        self.motor_result = None  # uitkomst van de laatste motortest

        self._lock = threading.Lock()
        self._closing = False
        self._cmd = (0.0, 0.0, 0.0, 0.0)
        self._cmd_time = 0.0
        self._land_request = threading.Event()
        self._vbat_avg = 0.0
        self.t = self._empty()

    # ------------------------------------------------------------------ status

    @staticmethod
    def _empty():
        return {
            "x": None, "y": None, "z": 0.0, "roll": 0.0, "pitch": 0.0, "yaw": 0.0,
            "gyro": [0.0, 0.0, 0.0], "acc": [0.0, 0.0, 0.0],
            "ranges": {r: None for r in RANGE_NAMES}, "zrange": None,
            "vbat": 0.0, "motors": [0, 0, 0, 0], "link": None, "updated": 0.0,
            "supervisor": None, "motor_log": False,
        }

    def _set_status(self, status):
        self.status = status

    @property
    def live(self):
        return self.status in ("connected", "flying", "mission", "testing")

    def nearest(self):
        """(naam, afstand) van de dichtstbijzijnde andere drone die verbonden is."""
        if self.t["x"] is None:
            return None
        best = None
        for other in self.hub.drones.values():
            if other is self or not other.live or other.t["x"] is None:
                continue
            d = math.hypot(other.t["x"] - self.t["x"], other.t["y"] - self.t["y"])
            if best is None or d < best[1]:
                best = (other.name, d)
        return best

    def snapshot(self):
        with self._lock:
            data = dict(self.t)
            data["ranges"] = dict(self.t["ranges"])
        near = self.nearest()
        data["firmware"] = supervisor_text(decode_supervisor(data["supervisor"]))
        data["decks"] = None if self.decks_present is None else [
            dict(d, result=self.deck_results.get(d["id"])) for d in deck_info.describe(self.decks_present)]
        data["watch"] = {n: self.raw.get(n) for n in self.watch_names}
        data["camera"] = self.camera.snapshot()
        data.update(status=self.status, mode=self.mode, target_z=self.target_z,
                    led=self.led_on, checks=self.checks, blocked=self.blocked,
                    reconnect_try=self.reconnect_try, motor_result=self.motor_result,
                    nearest=None if near is None else {"name": near[0], "dist": near[1]})
        return data

    # ------------------------------------------------------------- verbinden

    def connect(self, quiet=False):
        if self.status not in ("offline", "error", "reconnecting"):
            return self.live
        if self.status != "reconnecting":
            self._set_status("connecting")
        self._closing = False
        if not quiet:
            self.hub.log(f"{self.name}: verbinden…")
        try:
            self.scf = open_link(self.name, self.cfg, self.hub.sim, self._on_data,
                                 self._on_lost, self._on_link_quality,
                                 lambda text: self.hub.log(text, "warn"))
            self.guard = GuardedCommander(self.scf.cf.commander)
            self._detect_decks()
            self.t = self._empty()
            self.raw = {}
            self._vbat_avg = 0.0
            self.checks = []
            self._set_status("connected")
            self.reconnect_try = 0
            self.hub.log(f"{self.name}: verbonden", "ok")
            return True
        except Exception as e:
            self.scf = None
            if self.status != "reconnecting":
                self._set_status("error")
                self.hub.log(f"{self.name}: verbinden mislukt. {explain(e)}", "error")
            return False

    def _detect_decks(self):
        """Leest welke decks erop zitten. Elk deck mag, de drone verbindt altijd."""
        try:
            self.params = param_names(self.scf)
            self.logs = log_names(self.scf)
        except Exception:
            self.params, self.logs = [], []
        present = []
        for full in self.params:
            group, name = full.split(".", 1)
            if group != "deck" or not name.startswith("bc"):
                continue
            try:
                if int(float(self.scf.cf.param.get_value(full))) != 0:
                    present.append(name)
            except Exception:
                pass
        self.decks_present = present
        self.deck_results = {}
        labels = [deck_info.label(d) for d in present]
        self.hub.log(f"{self.name}: decks: {', '.join(labels) if labels else 'geen'}")
        if not deck_info.can_hover(present):
            self.hub.log(f"{self.name}: geen Flow-, Lighthouse- of Loco-deck. Verbinden en testen "
                         f"kan, zelf vliegen niet", "warn")

    def has(self, deck):
        return self.decks_present is not None and deck in self.decks_present

    def disconnect(self):
        if self.mode != "idle":
            self.hub.log(f"{self.name}: eerst landen, dan verbreken", "warn")
            return
        if self.scf is None:
            self._set_status("offline")
            return
        self._closing = True
        self.camera.stop()
        self._stop_watch()
        try:
            self.scf.close_link()
        finally:
            self.scf = None
            self._set_status("offline")
            self.hub.log(f"{self.name}: verbinding verbroken")

    def _on_lost(self, *args):
        if self._closing or self.status in ("offline", "reconnecting"):
            return
        was_flying = self.mode != "idle"
        self._land_request.set()
        if self.mode == "mission":
            self.hub.mission.stop_drone(self.name, quiet=True)
        self.mode = "idle"
        self.scf = None
        self.hub.log(f"{self.name}: radioverbinding verloren"
                     + (", de drone stopt zelf als er geen commando's meer komen" if was_flying else ""),
                     "error")
        self._set_status("reconnecting")
        threading.Thread(target=self._reconnect, daemon=True).start()

    def _reconnect(self):
        for attempt in range(1, config.RECONNECT_TRIES + 1):
            self.reconnect_try = attempt
            time.sleep(config.RECONNECT_WAIT)
            if self.status != "reconnecting":
                return  # gebruiker heeft zelf iets gedaan
            self.hub.log(f"{self.name}: opnieuw verbinden ({attempt}/{config.RECONNECT_TRIES})")
            if self.connect(quiet=True):
                time.sleep(0.5)
                if self.t["z"] > 0.15:
                    self.hub.log(f"{self.name}: hangt nog in de lucht, veilig landen", "warn")
                    self._land_now()
                return
        self.reconnect_try = 0
        self._set_status("error")
        self.hub.log(f"{self.name}: opnieuw verbinden lukt niet. Staat de drone aan en is "
                     f"de accu vol? Klik daarna op Verbinden.", "error")

    def check_after_landing(self):
        """
        Kijkt een halve seconde na het landen wat de firmware vindt. Zegt hij 'gecrasht' of 'scheef',
        dan vragen we herstel aan (dat kan zonder uit- en aanzetten). Blijft er een probleem, dan staat
        in het logboek precies wat de firmware meldt.
        """
        time.sleep(0.5)
        sv = decode_supervisor(self.t["supervisor"])
        if sv is None:
            return
        platform = getattr(self.scf.cf, "platform", None) if self.scf else None
        if (sv["crashed"] or sv["tumbled"]) and not sv["locked"] and platform is not None \
                and hasattr(platform, "send_crash_recovery_request"):
            platform.send_crash_recovery_request()
            time.sleep(0.5)
            sv = decode_supervisor(self.t["supervisor"])
        problem = supervisor_problem(sv)
        if problem:
            flags = ", ".join(k for k, v in sv.items() if v)
            self.hub.log(f"{self.name}: na het landen meldt de firmware: {supervisor_text(sv)} "
                         f"({flags}). {problem}", "warn")

    def _land_now(self):
        """Rustig landen zonder handbesturing, bijvoorbeeld na opnieuw verbinden."""
        cmd = self.guard
        z = _clamp(self.t["z"], 0.05, config.MAX_HEIGHT)
        steps = int(config.LAND_TIME * config.LOOP_HZ)
        try:
            for i in range(steps):
                cmd.send_hover_setpoint(0, 0, 0, max(z * (1 - i / steps), 0.05))
                time.sleep(1 / config.LOOP_HZ)
            cmd.send_stop_setpoint()
            cmd.send_notify_setpoint_stop()
        except Exception as e:
            self.hub.log(f"{self.name}: landen mislukt ({explain(e)})", "error")

    def _steady_at_rest(self, t):
        """
        Staat de drone stil op de grond en is hij niet gearmd, dan is elke beweging in de metingen ruis
        (trilling van de IMU, de Multi-ranger springt een paar centimeter). Dan tonen we hem ook stil:
        gyroscoop op nul, hoek, versnelling en afstanden rustig. Pakt iemand hem op (gyroscoop boven de
        drempel), armt hij of vliegt hij, dan gelden meteen weer de echte metingen.
        """
        sv = decode_supervisor(t["supervisor"])
        armed = bool(sv and (sv["armed"] or sv["flying"]))
        gyro = [self.raw.get("gyro.x", 0.0), self.raw.get("gyro.y", 0.0), self.raw.get("gyro.z", 0.0)]
        rest = (self.mode not in ("manual", "mission") and not armed and t["z"] < GROUND_Z
                and all(abs(g) < GYRO_STILL for g in gyro))
        if not rest:
            self._held = None
            return
        raw = {"roll": self.raw.get("stabilizer.roll", t["roll"]), "pitch": self.raw.get("stabilizer.pitch", t["pitch"]),
               "yaw": t["yaw"], "acc": list(t["acc"]), "ranges": dict(t["ranges"]), "zrange": t["zrange"]}
        h = self._held
        if h is None:
            self._held = h = raw
        else:
            def follow(old, new, k=0.05, jump=None):
                if new is None or old is None or (jump is not None and abs(new - old) > jump):
                    return new
                return old + (new - old) * k
            h["roll"] = follow(h["roll"], raw["roll"], 0.02)
            h["pitch"] = follow(h["pitch"], raw["pitch"], 0.02)
            h["yaw"] = h["yaw"] + ((raw["yaw"] - h["yaw"] + 540) % 360 - 180) * 0.02
            h["acc"] = [follow(a, b, 0.1) for a, b in zip(h["acc"], raw["acc"])]
            h["ranges"] = {k: follow(h["ranges"].get(k), v, 0.15, jump=0.15) for k, v in raw["ranges"].items()}
            h["zrange"] = follow(h["zrange"], raw["zrange"], 0.15, jump=0.15)
        t.update(roll=h["roll"], pitch=h["pitch"], yaw=h["yaw"], gyro=[0.0, 0.0, 0.0], acc=list(h["acc"]),
                 zrange=h["zrange"])
        t["ranges"].update(h["ranges"])

    def _on_link_quality(self, quality):
        with self._lock:
            self.t["link"] = quality

    # -------------------------------------------------------------- metingen

    def _on_data(self, data):
        """Wordt aangeroepen door de driver met nieuwe metingen."""
        pose = None
        new_ranges = False
        self.raw.update(data)
        if self.decks_present is not None and "bcMultiranger" not in self.decks_present:
            data = {k: v for k, v in data.items()
                    if not (k.startswith("range.") and k != "range.zrange")}
        with self._lock:
            t = self.t
            if "stateEstimate.x" in data:
                wx, wy, wyaw = to_world(data["stateEstimate.x"], data["stateEstimate.y"],
                                        data.get("stabilizer.yaw", 0.0),
                                        self.cfg["start"], self.cfg["start_yaw"])
                # Op de grond ziet de Flow deck de vloer te dichtbij en meet hij ruis: de positieschatting
                # loopt dan weg terwijl de drone stilstaat. Zolang hij niet vliegt, houden we x en y vast.
                if self.mode not in ("manual", "mission") and data["stateEstimate.z"] < GROUND_Z:
                    if self._ground_xy is None:
                        self._ground_xy = (tuple(self.cfg["start"]) if t["x"] is None else (t["x"], t["y"]))
                    wx, wy = self._ground_xy
                else:
                    self._ground_xy = None
                t.update(x=wx, y=wy, z=data["stateEstimate.z"], yaw=wyaw,
                         roll=data.get("stabilizer.roll", 0.0),
                         pitch=data.get("stabilizer.pitch", 0.0))
                pose = (wx, wy, t["z"], wyaw)
            if "gyro.x" in data:
                t["gyro"] = [data["gyro.x"], data["gyro.y"], data["gyro.z"]]
            if "acc.x" in data:
                t["acc"] = [data["acc.x"], data["acc.y"], data["acc.z"]]
            for r in RANGE_NAMES:
                key = f"range.{r}"
                if key in data:
                    t["ranges"][r] = mm_to_m(data[key])
                    new_ranges = True
            if "range.zrange" in data:
                t["zrange"] = mm_to_m(data["range.zrange"])
            if "pm.vbat" in data:
                t["vbat"] = data["pm.vbat"]
                self._vbat_avg = (data["pm.vbat"] if self._vbat_avg == 0.0
                                  else 0.9 * self._vbat_avg + 0.1 * data["pm.vbat"])
            if "supervisor.info" in data:
                t["supervisor"] = int(data["supervisor.info"])
            if "motor.m1" in data:
                t["motor_log"] = True
                t["motors"] = [data.get(f"motor.m{i}", 0) for i in range(1, 5)]
            self._steady_at_rest(t)
            t["updated"] = time.time()
            ranges = dict(t["ranges"])
            vbat = t["vbat"]

        # Tijdens een missie gaat alles ook naar de gedeelde toestand, de kaart en de CSV.
        shared = self.hub.shared
        if shared is not None and self.name in self.hub.mission_names:
            if pose:
                shared.update_pose(self.name, *pose)
            if new_ranges:
                shared.update_ranges(self.name, ranges, vbat)
                self.hub.mission.record(self.name)

    # --------------------------------------------------- controle voor de start

    def preflight(self, log=True):
        """Controleert of de drone veilig kan opstijgen. Geeft (ok, lijst) terug."""
        t = self.snapshot()
        now = time.time()
        items = []

        def item(ok, text):
            items.append({"ok": bool(ok), "text": text})

        item(self.status == "connected", "Verbonden" if self.status == "connected"
             else f"Niet klaar ({self.status})")
        if self.decks_present is not None:
            pos = [deck_info.label(d) for d in self.decks_present if d in deck_info.POSITION_DECKS]
            item(pos, f"Positie via {', '.join(pos)}" if pos else
                 "Geen Flow-, Lighthouse- of Loco-deck: deze drone weet zijn positie niet en kan "
                 "niet zelf blijven hangen. Motortest en decks testen kan wel")
        fresh = now - t["updated"] < 1.0
        item(fresh, "Sensoren sturen data" if fresh else
             "Geen sensordata. Zet de drone uit en aan en verbind opnieuw")
        v = self._vbat_avg or t["vbat"]
        item(v >= config.BATTERY_TAKEOFF_MIN,
             f"Accu {v:.2f} V" + ("" if v >= config.BATTERY_TAKEOFF_MIN else
                                  f", te laag (minimaal {config.BATTERY_TAKEOFF_MIN:.2f} V). Laad de accu op"))
        level = abs(t["roll"]) < 10 and abs(t["pitch"]) < 10
        on_ground = t["z"] < 0.1
        item(level and on_ground, "Staat recht op de grond" if level and on_ground else
             "Staat niet recht op de grond. Zet hem plat neer op de startplek")
        up = t["ranges"].get("up")
        item(up is None or up > 0.5, "Niets vlak boven de drone" if up is None or up > 0.5 else
             f"Er zit iets {up:.2f} m boven de drone. Haal het weg of kies een andere plek")
        sv = decode_supervisor(t["supervisor"])
        if sv is not None:
            problem = supervisor_problem(sv)
            item(problem is None, f"Firmware: {supervisor_text(sv)}" if problem is None else problem)
        if t["link"] is not None:
            item(t["link"] >= 50, f"Radio {t['link']:.0f} %" + ("" if t["link"] >= 50 else
                 ", slecht. Zet de Crazyradio dichterbij of kies een ander kanaal"))

        ok = all(i["ok"] for i in items)
        self.checks = items
        if log:
            if ok:
                self.hub.log(f"{self.name}: controle in orde", "ok")
            else:
                for i in items:
                    if not i["ok"]:
                        self.hub.log(f"{self.name}: {i['text']}", "warn")
        return ok, items

    # -------------------------------------------------------- handbesturing

    def ensure_armed(self):
        """
        De firmware laat de motoren pas draaien als de drone gearmd is. Bij de meeste
        Crazyflies gebeurt dat vanzelf, maar niet bij elke firmware of na een landing.
        Geeft (ok, uitleg) terug.
        """
        sv = decode_supervisor(self.t["supervisor"])
        if sv is None:
            return True, ""   # oude firmware zonder supervisor: niets te doen
        problem = supervisor_problem(sv)
        platform = getattr(self.scf.cf, "platform", None) if self.scf else None
        if sv["crashed"] and platform is not None and hasattr(platform, "send_crash_recovery_request"):
            platform.send_crash_recovery_request()
            time.sleep(0.5)
            sv = decode_supervisor(self.t["supervisor"])
            problem = supervisor_problem(sv)
        if problem:
            return False, problem
        if sv["armed"]:
            return True, ""
        if platform is None or not hasattr(platform, "send_arming_request"):
            return False, ("De drone moet gearmd worden, maar deze cflib-versie kan dat niet. "
                           "Update met: python -m pip install -U cflib")
        platform.send_arming_request(True)
        end = time.time() + 2.0
        while time.time() < end:
            time.sleep(0.1)
            sv = decode_supervisor(self.t["supervisor"])
            if sv and sv["armed"]:
                self.hub.log(f"{self.name}: gearmd", "ok")
                return True, ""
        return False, ("Armen lukt niet. " + (supervisor_problem(sv) or
                       "Zet de drone uit en weer aan en probeer opnieuw"))

    def takeoff(self):
        if self.status != "connected" or self.mode != "idle":
            self.hub.log(f"{self.name}: kan nu niet opstijgen ({self.status})", "warn")
            return
        ok, _ = self.preflight()
        if not ok:
            self.hub.log(f"{self.name}: opstijgen geweigerd, los eerst de punten hierboven op", "warn")
            return
        if self.decks_present is None or any(d in deck_info.POSITION_DECKS for d in self.decks_present):
            ok, why = self.settle_estimator()
            if not ok:
                self.hub.log(f"{self.name}: opstijgen geweigerd. {why}", "warn")
                return
        self.guard.killed = False
        self._land_request.clear()
        self.target_z = min(self.cfg["height"], config.MAX_HEIGHT)
        self._cmd_time = 0.0
        self.mode = "manual"
        self._set_status("flying")
        threading.Thread(target=self._manual_loop, daemon=True).start()
        self.hub.log(f"{self.name}: opstijgen naar {self.target_z:.2f} m")

    def move(self, vx, vy, yaw, dz):
        if self.mode != "manual":
            return
        speed = config.MAX_SPEED
        self._cmd = (_clamp(vx, -speed, speed), _clamp(vy, -speed, speed),
                     _clamp(yaw, -MAX_YAW_RATE, MAX_YAW_RATE), _clamp(dz, -MAX_CLIMB, MAX_CLIMB))
        self._cmd_time = time.time()

    def limit(self, vx, vy):
        """
        Haalt het deel van de beweging weg dat te dicht bij een obstakel komt, de kamer of de border uit
        gaat, of naar een andere drone toe gaat. Geeft (vx, vy, reden) terug.
        """
        t = self.t
        if t["x"] is None:
            return vx, vy, ""
        reason = ""

        # Obstakels (Multi-ranger), in het assenstelsel van de drone: vx = vooruit, vy = links.
        near = config.OBSTACLE_MIN
        ranges = t["ranges"]
        SLOW_ZONE = 0.35     # m: vanaf near + dit gaat de drone langzamer naar een obstakel toe
        PUSH_BACK = 0.12     # m/s: zit hij binnen near, dan stuurt hij zelf een stukje terug

        def toward(side, v, sign):
            """Snelheid in deze richting aanpassen aan de afstand tot het obstakel. Geeft (v, ingegrepen)."""
            d = ranges.get(side)
            if d is None or d >= near + SLOW_ZONE:
                return v, False
            if d < near:
                # te dichtbij: niet verder naar toe en rustig weg van het obstakel
                return (-sign * PUSH_BACK if v * sign > 0 or abs(v) < 1e-9 else v), True
            if v * sign > 0:
                return v * (d - near) / SLOW_ZONE, True
            return v, False

        vx, hit = toward("front", vx, 1)
        if hit and ranges["front"] < near + 0.05:
            reason = "obstakel voor de drone"
        vx, hit = toward("back", vx, -1)
        if hit and ranges["back"] < near + 0.05:
            reason = "obstakel achter de drone"
        vy, hit = toward("left", vy, 1)
        if hit and ranges["left"] < near + 0.05:
            reason = "obstakel links van de drone"
        vy, hit = toward("right", vy, -1)
        if hit and ranges["right"] < near + 0.05:
            reason = "obstakel rechts van de drone"

        a = math.radians(t["yaw"])
        wx = vx * math.cos(a) - vy * math.sin(a)
        wy = vx * math.sin(a) + vy * math.cos(a)
        m = config.ROOM_MARGIN
        x0, y0, x1, y1 = config.ROOM
        if (t["x"] <= x0 + m and wx < 0) or (t["x"] >= x1 - m and wx > 0):
            wx, reason = 0.0, "rand van de kamer"
        if (t["y"] <= y0 + m and wy < 0) or (t["y"] >= y1 - m and wy > 0):
            wy, reason = 0.0, "rand van de kamer"

        # De border: een vierkant rond de startplek. Alleen naar binnen sturen als je de rand raakt.
        wx, wy, borderd = border_limit(wx, wy, t["x"], t["y"], border_rect(self.cfg))
        if borderd:
            reason = "border bereikt, stuur naar binnen"

        for other in self.hub.drones.values():
            if other is self or not other.live or other.t["x"] is None or other.t["z"] < 0.08:
                continue
            dx, dy = other.t["x"] - t["x"], other.t["y"] - t["y"]
            d = math.hypot(dx, dy)
            if 0 < d < config.DRONE_MIN_DIST:
                ux, uy = dx / d, dy / d
                toward = wx * ux + wy * uy
                if toward > 0:
                    wx, wy = wx - toward * ux, wy - toward * uy
                    reason = f"te dicht bij {other.name}"
        return (wx * math.cos(a) + wy * math.sin(a),
                -wx * math.sin(a) + wy * math.cos(a), reason)

    def land(self):
        if self.mode == "manual":
            self._land_request.set()
            self.hub.log(f"{self.name}: landen")
        elif self.mode == "mission":
            self.hub.mission.stop_drone(self.name)

    def simulate_failure(self):
        """Alleen in simulatie: radio een paar seconden laten wegvallen."""
        if not self.hub.sim or self.scf is None:
            return
        self.hub.log(f"{self.name}: uitval gesimuleerd", "warn")
        self.scf.body.fail()
        self._on_lost()

    def kill(self):
        """Motoren direct uit. De drone valt naar beneden."""
        if self.guard is None:
            return
        self.guard.killed = True
        self._land_request.set()
        try:
            self.scf.cf.commander.send_stop_setpoint()
        except Exception:
            pass
        if self.mode == "mission":
            self.hub.mission.stop_drone(self.name)
        self.hub.log(f"{self.name}: motoren uit", "error")

    def _manual_loop(self):
        cmd = self.guard
        dt = 1 / config.LOOP_HZ
        low_since = None
        spun = False
        try:
            ok, why = self.ensure_armed()
            if not ok:
                self.hub.log(f"{self.name}: kan niet opstijgen. {why}", "error")
                return
            # Na het armen even wachten, zodat de motoren echt klaar zijn voor het opstijgen
            self.hub.log(f"{self.name}: gearmd, wacht even voor het opstijgen")
            wait_end = time.time() + ARM_WAIT
            while time.time() < wait_end and not self._land_request.is_set():
                cmd.send_hover_setpoint(0, 0, 0, 0.0)
                time.sleep(dt)
            steps = int(config.TAKEOFF_TIME * config.LOOP_HZ)
            for i in range(1, steps + 1):
                if self._land_request.is_set():
                    break
                cmd.send_hover_setpoint(0, 0, 0, self.target_z * i / steps)
                spun = spun or not self.t["motor_log"] or any(m > 0 for m in self.t["motors"])
                time.sleep(dt)
            if not spun and not self._land_request.is_set():
                sv = decode_supervisor(self.t["supervisor"])
                self.hub.log(f"{self.name}: de motoren draaien niet, de firmware houdt ze tegen "
                             f"(toestand: {supervisor_text(sv)}). "
                             + (supervisor_problem(sv) or ("De drone is niet gearmd. " if sv and not sv["armed"] else "")
                                + "Zet de drone uit en weer aan en probeer opnieuw"),
                             "error")
                self._land_request.set()

            last = time.time()
            while not self._land_request.is_set():
                now = time.time()
                # Accu bijna leeg: zelf landen.
                if 0 < self._vbat_avg < config.BATTERY_MIN:
                    low_since = low_since or now
                    if now - low_since > config.BATTERY_LOW_TIME:
                        self.hub.log(f"{self.name}: accu bijna leeg ({self._vbat_avg:.2f} V), landen", "warn")
                        break
                else:
                    low_since = None

                fresh = now - self._cmd_time < DEADMAN
                vx, vy, yaw, dz = self._cmd if fresh else (0.0, 0.0, 0.0, 0.0)
                vx, vy, reason = self.limit(vx, vy)
                if reason != self.blocked:
                    if reason:
                        self.hub.log(f"{self.name}: {reason}, die kant op kan niet", "warn")
                    self.blocked = reason
                self.target_z = _clamp(self.target_z + dz * (now - last), MIN_HEIGHT, config.MAX_HEIGHT)
                last = now
                # Positieve yawrate is met de klok mee in send_hover_setpoint.
                cmd.send_hover_setpoint(vx, vy, -yaw, self.target_z)
                time.sleep(dt)

            if not cmd.killed and self.scf is not None:
                z = _clamp(self.t["z"], 0.05, self.target_z)
                steps = int(config.LAND_TIME * config.LOOP_HZ)
                for i in range(steps):
                    cmd.send_hover_setpoint(0, 0, 0, max(z * (1 - i / steps), 0.03))
                    time.sleep(dt)
                for _ in range(int(0.3 * config.LOOP_HZ)):
                    cmd.send_hover_setpoint(0, 0, 0, 0.03)
                    time.sleep(dt)
            if self.scf is not None:
                cmd.send_stop_setpoint()
                cmd.send_notify_setpoint_stop()
                self.check_after_landing()
        except Exception as e:
            self.hub.log(f"{self.name}: fout tijdens vliegen. {explain(e)}", "error")
        finally:
            self.blocked = ""
            if self.mode == "manual":
                self.mode = "idle"
            if self.status == "flying":
                self._set_status("connected")
                if spun:
                    self.hub.log(f"{self.name}: geland", "ok")

    # ------------------------------------------------------------ missie

    def flight_scf(self):
        """Object dat core.flight.fly kan gebruiken, met de beveiligde commander."""
        return SimpleNamespace(cf=SimpleNamespace(commander=self.guard))

    # -------------------------------------------------------- parameters

    def param_set(self, name, value, quiet=False):
        if self.scf is None:
            raise RuntimeError("niet verbonden")
        self.scf.cf.param.set_value(name, str(value))
        if not quiet:
            self.hub.log(f"{self.name}: {name} = {value}")

    def param_get(self, name):
        if self.scf is None:
            raise RuntimeError("niet verbonden")
        return self.scf.cf.param.get_value(name)

    def settle_estimator(self, timeout=10.0):
        """
        Zorgt dat de drone weet waar hij staat voordat hij opstijgt.

        1. Wacht tot hij stilstaat (gyroscoop en versnellingsmeter rustig). Een drone die tijdens het
           resetten beweegt, begint met een verkeerde positie en drijft daarna weg.
        2. Zet de Kalman-schatter aan: die combineert gyroscoop, versnellingsmeter, Flow deck en hoogtemeter.
        3. Reset de positie en wacht tot de schatting rustig is (minder dan 1 cm spreiding in een seconde).
        Geeft (ok, uitleg) terug.
        """
        end = time.time() + timeout
        still_since = None
        while time.time() < end:
            t = self.snapshot()
            gyro_ok = all(abs(g) < GYRO_STILL for g in t["gyro"])
            acc = t["acc"]
            g_total = math.sqrt(sum(a * a for a in acc)) if any(acc) else 1.0
            acc_ok = abs(g_total - 1.0) < 0.08 or not any(acc)
            if gyro_ok and acc_ok:
                still_since = still_since or time.time()
                if time.time() - still_since >= 1.0:
                    break
            else:
                still_since = None
            time.sleep(0.1)
        else:
            return False, ("De drone staat niet stil (gyroscoop beweegt). Zet hem plat en rustig neer, "
                           "raak hem niet aan en probeer opnieuw")
        try:
            if str(self.param_get("stabilizer.estimator")).strip() not in ("2", "2.0"):
                self.param_set("stabilizer.estimator", 2, quiet=True)
                self.hub.log(f"{self.name}: Kalman-schatter aangezet")
        except Exception:
            pass   # oudere firmware of simulatie: dan staat hij al goed
        self.reset_estimator()
        samples = []
        while time.time() < end:
            t = self.snapshot()
            if t["x"] is not None:
                samples.append((time.time(), t["x"], t["y"], t["z"]))
            samples = [s_ for s_ in samples if time.time() - s_[0] <= 1.0]
            if len(samples) >= 5 and time.time() - samples[0][0] > 0.8:
                spread = max(max(s_[i] for s_ in samples) - min(s_[i] for s_ in samples) for i in (1, 2, 3))
                if spread < 0.01:
                    self.hub.log(f"{self.name}: staat stil, positie vergrendeld", "ok")
                    return True, ""
            time.sleep(0.1)
        return False, ("De positieschatting wordt niet rustig. Heeft de drone een Flow deck, ligt er een "
                       "vloer met een patroon onder en is het licht genoeg?")

    def arm(self):
        """Alleen armen (motoren klaarzetten), zonder op te stijgen."""
        if self.status != "connected" or self.mode != "idle":
            self.hub.log(f"{self.name}: armen kan alleen als hij verbonden is en op de grond staat", "warn")
            return False
        ok, why = self.ensure_armed()
        if ok:
            self.hub.log(f"{self.name}: gearmd. Klik op Opstijgen als je klaar bent", "ok")
        else:
            self.hub.log(f"{self.name}: armen lukt niet. {why}", "error")
        return ok

    def disarm(self):
        if self.status != "connected" or self.mode != "idle":
            return False
        platform = getattr(self.scf.cf, "platform", None) if self.scf else None
        if platform is None or not hasattr(platform, "send_arming_request"):
            self.hub.log(f"{self.name}: deze cflib-versie kan niet ontarmen", "warn")
            return False
        platform.send_arming_request(False)
        self.hub.log(f"{self.name}: niet meer gearmd")
        return True

    def reset_position(self):
        """
        Positie terug naar het startpunt, met alle sensoren samen: wacht tot de IMU (gyroscoop en
        versnellingsmeter) stilstaat, zet de Kalman-schatter aan (die combineert IMU, Flow deck en
        hoogtemeter), reset en wacht tot de schatting rustig is.
        """
        if self.status != "connected" or self.mode != "idle" or self.t["z"] > 0.1:
            self.hub.log(f"{self.name}: positie terugzetten kan alleen op de grond", "warn")
            return False
        self.hub.log(f"{self.name}: positie terugzetten, hou de drone stil op de startplek")
        ok, why = self.settle_estimator()
        if not ok:
            self.hub.log(f"{self.name}: {why}", "warn")
        return ok

    def reset_estimator(self):
        """Positie terug naar het startpunt. Zet de drone daarvoor eerst neer op de startplek."""
        if self.mode != "idle" or self.t["z"] > 0.1:
            self.hub.log(f"{self.name}: positie terugzetten kan alleen op de grond", "warn")
            return
        self._ground_xy = tuple(self.cfg["start"])   # op de grond: weer op het startpunt
        self.param_set("kalman.resetEstimation", 1, quiet=True)
        time.sleep(0.1)
        self.param_set("kalman.resetEstimation", 0, quiet=True)
        self.hub.log(f"{self.name}: positie teruggezet naar het startpunt (zet hem daarvoor wel op de startplek)")

    def set_led(self, on):
        # Bit 7 zet de handmatige LED-besturing aan, bits 0-6 zijn de LED's.
        self.param_set("led.bitmask", 255 if on else 0)
        self.led_on = on

    def motor_test(self):
        """
        Laat de motoren één voor één kort draaien op laag vermogen.
        Controleert via de log of elke motor het vermogen echt kreeg.
        Of hij ook echt draait, zie en hoor je zelf: kijk tijdens de test naar de drone.
        """
        if self.status != "connected" or self.mode != "idle":
            self.hub.log(f"{self.name}: motortest kan alleen als hij verbonden is en op de grond staat", "warn")
            return None
        if self.t["z"] > 0.1:
            self.hub.log(f"{self.name}: motortest alleen op de grond", "warn")
            return None
        self.mode = "test"
        self._set_status("testing")
        self.guard.killed = False
        self.motor_result = {"busy": True, "motors": [], "ok": None}
        self.hub.log(f"{self.name}: motortest, motoren draaien één voor één. Blijf uit de buurt")
        results = []
        try:
            for i in range(1, 5):
                self.param_set(f"motorPowerSet.m{i}", 0, quiet=True)
            self.param_set("motorPowerSet.enable", 1, quiet=True)
            for i in range(1, 5):
                self.param_set(f"motorPowerSet.m{i}", MOTOR_TEST_POWER, quiet=True)
                peak, end = 0, time.time() + MOTOR_TEST_TIME
                while time.time() < end:
                    if self.guard is None or self.guard.killed:
                        raise RuntimeError("motortest afgebroken")
                    peak = max(peak, self.t["motors"][i - 1] or 0)
                    time.sleep(0.05)
                self.param_set(f"motorPowerSet.m{i}", 0, quiet=True)
                ok = peak >= MOTOR_TEST_POWER * 0.5
                results.append({"motor": i, "ok": ok, "value": peak})
                self.motor_result = {"busy": True, "motors": list(results), "ok": None}
                self.hub.log(f"{self.name}: motor {i} " + ("kreeg vermogen" if ok else
                             "kreeg GEEN vermogen. Controleer de firmware of de motorstekker"),
                             "info" if ok else "error")
                time.sleep(0.3)
        except Exception as e:
            self.hub.log(f"{self.name}: motortest mislukt. {explain(e)}", "error")
        finally:
            try:
                for i in range(1, 5):
                    self.param_set(f"motorPowerSet.m{i}", 0, quiet=True)
                self.param_set("motorPowerSet.enable", 0, quiet=True)
            except Exception:
                pass
            if self.mode == "test":
                self.mode = "idle"
            if self.status == "testing":
                self._set_status("connected")
        ok = len(results) == 4 and all(r["ok"] for r in results)
        self.motor_result = {"busy": False, "motors": results, "ok": ok}
        if ok:
            self.hub.log(f"{self.name}: motortest in orde, alle 4 motoren kregen vermogen", "ok")
        return ok

    # ------------------------------------------------------------ decks testen

    def deck_test(self, deck):
        """Test één deck. Geeft True/False terug, of None als jij het moet beoordelen."""
        if not self.has(deck):
            self.hub.log(f"{self.name}: {deck_info.label(deck)} zit niet op deze drone", "warn")
            return False
        if self.status != "connected" or self.mode != "idle":
            self.hub.log(f"{self.name}: decks testen kan alleen als hij verbonden is en stilstaat", "warn")
            return False
        kind = deck_info.DECKS.get(deck, (None, None, None))[2]
        name = deck_info.label(deck)
        self.deck_results[deck] = {"busy": True, "ok": None, "text": deck_info.TESTS.get(kind, "bezig")}
        self.hub.log(f"{self.name}: test {name}. {deck_info.TESTS.get(kind, '')}")
        try:
            ok, text = getattr(self, f"_test_{kind}")() if kind else self._test_generic(deck)
        except Exception as e:
            ok, text = False, f"Test mislukt. {explain(e)}"
        self.deck_results[deck] = {"busy": False, "ok": ok, "text": text}
        self.hub.log(f"{self.name}: {name}: {text}", "ok" if ok else ("info" if ok is None else "error"))
        return ok

    def _test_buzzer(self):
        self.param_set("sound.effect", 6, quiet=True)      # opstartdeuntje
        time.sleep(2.5)
        self.param_set("sound.effect", 0, quiet=True)
        return None, "Deuntje gespeeld. Hoorde je het? Zo niet: zit het deck goed vast?"

    def _test_ring(self):
        old = {n: self.param_get(n) for n in ("ring.effect", "ring.solidRed", "ring.solidGreen",
                                               "ring.solidBlue", "ring.headlightEnable")}
        try:
            self.param_set("ring.effect", 7, quiet=True)   # vaste kleur
            for r, g, b in ((255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 255)):
                self.param_set("ring.solidRed", r, quiet=True)
                self.param_set("ring.solidGreen", g, quiet=True)
                self.param_set("ring.solidBlue", b, quiet=True)
                time.sleep(0.8)
            self.param_set("ring.effect", 0, quiet=True)
            self.param_set("ring.headlightEnable", 1, quiet=True)
            time.sleep(1.0)
        finally:
            for n, v in old.items():
                self.param_set(n, v, quiet=True)
        return None, "Rood, groen, blauw, wit en de koplampen getoond. Zag je ze alle vijf?"

    def _test_usd(self):
        if int(float(self.param_get("usd.canLog"))) == 1:
            return True, "SD-kaart klaar om te loggen"
        return False, ("SD-kaart niet klaar. Zit er een kaart in (FAT32) met een geldig "
                       "config.txt erop?")

    def _test_marker(self):
        old = self.param_get("activeMarker.mode")
        try:
            self.param_set("activeMarker.mode", 1, quiet=True)   # alle LED's aan
            time.sleep(2.0)
        finally:
            self.param_set("activeMarker.mode", old, quiet=True)
        return None, "LED's 2 seconden aangezet. Zag je ze branden (eventueel via een camera)?"

    def _test_lift(self):
        low = high = None
        end = time.time() + 12
        while time.time() < end:
            z = self.t["zrange"]
            if z is not None:
                low = z if low is None else min(low, z)
                high = z if high is None else max(high, z)
                if high - low >= 0.15:
                    return True, f"Hoogtesensor werkt (gemeten van {low:.2f} tot {high:.2f} m)"
            time.sleep(0.05)
        if high is None:
            return False, "Geen hoogtemetingen ontvangen. Zit het deck goed vast?"
        return False, (f"Hoogte veranderde maar {(high - low) * 100:.0f} cm. Til hem verder op, "
                       f"of maak de sensor onderaan schoon")

    def _test_hand(self):
        seen = set()
        end = time.time() + 15
        while time.time() < end:
            for s, d in self.t["ranges"].items():
                if d is not None and d < 0.30:
                    seen.add(s)
            if len(seen) == len(RANGE_NAMES):
                return True, "Alle vijf de afstandssensoren zagen je hand"
            time.sleep(0.05)
        nl = {"front": "voor", "back": "achter", "left": "links", "right": "rechts", "up": "boven"}
        missing = [nl[s] for s in RANGE_NAMES if s not in seen]
        return False, f"Niet gezien: {', '.join(missing)}. Hand dichterbij (onder 30 cm) of sensor schoonmaken"

    def _test_camera(self):
        host, port = self.camera_address()
        self.camera_start(host, port)
        end = time.time() + 6
        while time.time() < end and self.camera.frames < 3:
            if not self.camera.running and self.camera.error:
                break
            time.sleep(0.2)
        if self.camera.frames >= 3:
            w, h = self.camera.size
            return True, f"Camerabeeld ontvangen ({w}x{h}, {self.camera.fps:.0f} beelden/s)"
        self.camera.stop()
        return False, self.camera.error or "Geen camerabeeld binnen 6 seconden"

    def _test_generic(self, deck):
        group = deck_info.DECKS.get(deck, (None, None, None))[1]
        params = [p for p in self.params if group and p.startswith(group + ".")]
        if params:
            return None, (f"Herkend. Geen vaste test, maar je kunt de {len(params)} parameters "
                          f"({group}.…) hieronder lezen en schrijven")
        return None, "Herkend. Geen vaste test; lees en schrijf zijn parameters en logwaarden hieronder"

    # ------------------------------------------------------------ camera (AI-deck)

    def camera_address(self):
        if self.hub.sim:
            from drivers import sim_aideck
            return "127.0.0.1", sim_aideck.start()
        return "192.168.4.1", 5000

    def camera_start(self, host=None, port=None):
        if self.hub.sim and host in (None, "", "192.168.4.1"):
            host, port = self.camera_address()
        self.camera.start(host or "192.168.4.1", int(port or 5000))

    def camera_stop(self):
        self.camera.stop()

    # ------------------------------------------------------------ logwaarden volgen

    def watch(self, names):
        """Deze logvariabelen live laten zien (maximaal 6)."""
        names = [n for n in names if n in self.logs][:6]
        self.watch_names = names
        self._stop_watch()
        if self.scf is not None and names:
            self._watch = watch_log(self.scf, names, self._on_data)

    def _stop_watch(self):
        if self._watch is not None:
            self._watch.stop()
            self._watch = None

    def prop_test(self):
        if self.mode != "idle":
            self.hub.log(f"{self.name}: propellertest kan alleen op de grond", "warn")
            return
        self.param_set("health.startPropTest", 1)
        self.hub.log(f"{self.name}: propellertest gestart, blijf uit de buurt")
