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
import os
import threading
import time
from types import SimpleNamespace

import config
from core import decks as deck_info
from core.errors import explain
from core.sensors import (RANGE_NAMES, decode_supervisor, mm_to_m, supervisor_problem,
                          supervisor_text, to_world)
from drivers import log_names, open_link, param_names, watch_log
from gui import admin
from gui.aideck import CameraStream

GYRO_BIAS_MAX = 1.5   # graden per seconde: een gemiddelde gyro-afwijking hierboven geeft wegdrijven na het opstijgen
TILT_MAX = 2.5        # graden: scheef staan op de grond
GYRO_STILL = 4.0      # graden per seconde: daaronder staat de drone stil
SETTLE_XY = 0.01      # m: schommelen x of y meer, dan staat dat in het logboek (geen weigering)
SETTLE_Z = 0.03       # m: idem voor de hoogte (de hoogtemeter ruist op de grond meer)
MAX_YAW_RATE = 90.0   # graden/s
MAX_CLIMB = 0.5       # m/s
MIN_HEIGHT = 0.15
MOTOR_TEST_POWER = 12000   # van 65535, net genoeg om te draaien, niet om op te stijgen
MOTOR_TEST_TIME = 0.8      # s per motor
OBSTACLE_SLOW = 0.25  # m: zo ver voor de obstakelgrens begint de drone (bij stilstand) af te remmen
OBSTACLE_REACT = 0.6  # s: per m/s snelheid begint het afremmen zoveel eerder (reactietijd + uitrollen)
OBSTACLE_IGNORE = 0.05 # m: kortere metingen zijn geen obstakel maar een fout of iets op de drone zelf
PUSH_AFTER = 0.15     # s: pas terugduwen als een obstakel zo lang binnen de grens blijft (geen losse uitschieters)
SQUAL_LOW = 30        # kwaliteit van het Flow deck (motion.squal): daaronder ziet hij de vloer slecht
TOUCHDOWN_HEIGHT = 0.06  # m: lager dan dit tijdens het landen = op de grond, motoren uit
GROUND_JUMP = 0.03    # m per meting (50 ms): zo'n sprong in de hoogtemeting is iets dat onder de drone schuift;
                      # zelf stijgen of dalen gaat hooguit 1,5 cm per meting (0,3 m/s)
HOLD_CLIMB = 0.08     # m/s: met Hoogte vasthouden (en niet zelf hoger/lager sturen) stijgt en daalt de
                      # firmware hooguit zo snel. Een hand die eronder schuift is dan sneller dan de drone
                      # zelf en dus te herkennen. Stuur je zelf hoger of lager, dan geldt even CLIMB_SPEED
HOLD_JUMP = 0.011     # m per meting: met Hoogte vasthouden telt al een kleinere sprong als iets eronder
HOLD_QUIET = 1.0      # s na hoger/lager sturen: dan beweegt de drone zelf nog, niets meenemen
HOLD_KP = 2.0         # 1/s: zo snel stuurt de firmware naar het doel (posCtlPid.zKp)
HOLD_START = 0.15     # m/s: zo snel moet de meting veranderen zonder dat de drone zelf beweegt: iets schuift eronder
HOLD_NOISE = 0.05     # m/s: langzamer is ruis van de hoogtemeter
HOLD_SETTLE = 0.5     # s rustige meting: dan is de hand op zijn plek en stopt het meeschuiven
HOLD_SLIDE_MAX = 3.0  # s: langer schuift het paneel nooit mee (daarna regelt de firmware weer zelf)
ARM_WAIT = 1.0        # s tussen armen en opstijgen
PARAM_WAIT = 10.0     # s: zo lang wachten op de parameterwaarden na het verbinden
FLOW_ON_HEIGHT = 0.15 # m: tot deze hoogte stijgt de drone op zonder het Flow deck (alleen IMU en hoogtemeter)
FLOW_ON_MAX = 6.0     # s: hoe dan ook na deze tijd het Flow deck weer aan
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


def rainbow_rgb(step, per_round=36):
    """Kleur (r, g, b) van stap `step` in de regenboog: elke stap is 360/per_round graden verder."""
    h = (step % per_round) * 360 / per_round
    return tuple(round(255 * (1 - max(0, min((n + h / 60) % 6, 4 - (n + h / 60) % 6, 1)))) for n in (5, 3, 1))


class DroneLink:
    def __init__(self, name, cfg, hub):
        self.name = name
        self.cfg = cfg
        self.hub = hub
        # offline, connecting, reconnecting, connected, testing, flying, mission, error
        self.status = "offline"
        self.mode = "idle"        # idle, manual, mission, test
        self._preparing = False   # bezig met controle voor het opstijgen
        self._lamp_lock = threading.Lock()   # lampjes-opdrachten komen netjes na elkaar, ook met een regenboog erbij
        self._stop_at = 0.0       # laatste noodstop, motoren uit of landen
        self._armed_at = 0.0      # wanneer de drone voor het laatst gearmd is
        self._flow_off = False    # Flow deck tijdelijk uit voor het opstijgen (zie flow_ground_mode)
        self._near_since = {}     # per kant: sinds wanneer er een obstakel binnen de grens is
        self._blocked_logged = {} # per melding: wanneer hij voor het laatst in het logboek kwam
        self.scf = None
        self.guard = None
        self.led_on = False
        self.hold_height = False  # schakelaar in het paneel: niet reageren op wat er onder de drone schuift
        self.ground_offset = 0.0  # m: zoveel is de ondergrond onder de drone hoger (-) of lager (+) geworden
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
            "ranges": {r: None for r in RANGE_NAMES}, "zrange": None, "squal": None,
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
        data["vbat_avg"] = round(self._vbat_avg, 3) if self._vbat_avg else data.get("vbat")
        data["decks"] = None if self.decks_present is None else [
            dict(d, result=self.deck_results.get(d["id"])) for d in deck_info.describe(self.decks_present)]
        data["watch"] = {n: self.raw.get(n) for n in self.watch_names}
        data["camera"] = self.camera.snapshot()
        data.update(status=self.status, mode=self.mode, target_z=self.target_z,
                    led=self.led_on, hold_height=self.hold_height, checks=self.checks, blocked=self.blocked,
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
            self._flow_off = False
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
        # Parameterwaarden komen pas even na het verbinden binnen. get_value() wacht daar per
        # parameter tot 60 s op; met ruim 20 decks kon verbinden dan minutenlang hangen. Hier
        # wachten we hooguit PARAM_WAIT, en lezen we daarna alleen als de waarden er zijn.
        param = self.scf.cf.param
        end = time.time() + PARAM_WAIT
        while not getattr(param, "is_updated", True) and time.time() < end:
            time.sleep(0.1)
        if not getattr(param, "is_updated", True):
            self.decks_present = None
            self.deck_results = {}
            self.hub.log(f"{self.name}: decks konden niet gelezen worden (de drone antwoordt traag). "
                         f"Verbreek en verbind opnieuw", "warn")
            return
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
                         f"({flags}). {problem}", "warn", popup=True)

    def _disarm_after_landing(self):
        """
        Na het landen ontarmen. De Brushless laat de propellers stationair draaien zolang hij gearmd is;
        zo staan ze meteen stil. Opstijgen armt vanzelf opnieuw.
        """
        zr = self.t.get("zrange")
        h = zr if zr is not None else self.t.get("z")
        if h is not None and h > 0.15:
            return                     # nog in de lucht (bijv. fout tijdens een missie): niet laten vallen
        platform = getattr(self.scf.cf, "platform", None) if self.scf else None
        if platform is not None and hasattr(platform, "send_arming_request"):
            try:
                platform.send_arming_request(False)
            except Exception:
                pass

    def _touched_down(self):
        """Staat de drone op de grond? Liefst de hoogtemeter (meet tot wat eronder ligt), anders de geschatte z."""
        zr = self.t.get("zrange")
        h = zr if zr is not None else self.t.get("z")
        return h is not None and h < TOUCHDOWN_HEIGHT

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
            self._disarm_after_landing()
        except Exception as e:
            self.hub.log(f"{self.name}: landen mislukt ({explain(e)})", "error")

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
            if "motion.squal" in data:
                t["squal"] = int(data["motion.squal"])
            if "pm.vbat" in data:
                t["vbat"] = data["pm.vbat"]
                self._vbat_avg = (data["pm.vbat"] if self._vbat_avg == 0.0
                                  else 0.9 * self._vbat_avg + 0.1 * data["pm.vbat"])
            if "supervisor.info" in data:
                t["supervisor"] = int(data["supervisor.info"])
            if "motor.m1" in data:
                t["motor_log"] = True
                t["motors"] = [data.get(f"motor.m{i}", 0) for i in range(1, 5)]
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
        # Hoogte op de grond: liefst de hoogtemeter zelf; de geschatte z kan op de grond al wegdrijven
        height = t["zrange"] if t["zrange"] is not None else t["z"]
        on_ground = height < 0.1
        item(level and on_ground, "Staat recht op de grond" if level and on_ground else
             f"Staat niet recht op de grond (kanteling {t['roll']:.0f}° / {t['pitch']:.0f}°, hoogte "
             f"{height * 100:.0f} cm). Zet hem plat neer op de startplek")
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
                self._armed_at = time.time()
                self.hub.log(f"{self.name}: gearmd", "ok")
                return True, ""
        return False, ("Armen lukt niet. " + (supervisor_problem(sv) or
                       "Zet de drone uit en weer aan en probeer opnieuw"))

    def takeoff(self):
        if self.status != "connected" or self.mode != "idle":
            self.hub.log(f"{self.name}: kan nu niet opstijgen ({self.status})", "warn", popup=True)
            return
        if self._preparing:
            self.hub.log(f"{self.name}: is al bezig met voorbereiden voor het opstijgen")
            return
        self._preparing = True
        self.hub.log(f"{self.name}: opstijgen, eerst controle en stilstaan (kan tot 10 s duren)")
        asked = time.time()
        try:
            self._takeoff(asked)
        finally:
            self._preparing = False

    def _takeoff(self, asked):
        ok, items = self.preflight()
        if not ok:
            why = "; ".join(i["text"] for i in items if not i["ok"])
            self.hub.log(f"{self.name}: opstijgen geweigerd. {why}", "warn", popup=True)
            return
        if self.decks_present is None or any(d in deck_info.POSITION_DECKS for d in self.decks_present):
            ok, why = self.settle_estimator(abort=lambda: self._stop_at >= asked or self.status != "connected")
            if not ok:
                self.hub.log(f"{self.name}: opstijgen afgebroken" if why == "afgebroken"
                             else f"{self.name}: opstijgen geweigerd. {why}", "warn", popup=why != "afgebroken")
                if self._flow_off:
                    self.flow_ground_mode(False)
                return
        # Noodstop, motoren uit of landen tijdens de voorbereiding: niet alsnog opstijgen.
        if self._stop_at >= asked or self.status != "connected" or self.mode != "idle":
            self.hub.log(f"{self.name}: opstijgen afgebroken", "warn")
            if self._flow_off:
                self.flow_ground_mode(False)
            return
        self.guard.killed = False
        self._land_request.clear()
        self.apply_climb_speed()
        self.target_z = min(self.cfg["height"], config.MAX_HEIGHT)
        self._cmd_time = 0.0
        self.mode = "manual"
        self._set_status("flying")
        threading.Thread(target=self._manual_loop, daemon=True).start()
        if self._flow_off:
            threading.Thread(target=self._flow_back_on, args=(time.time(),), daemon=True).start()


    def move(self, vx, vy, yaw, dz):
        if self.mode != "manual":
            return
        speed = config.MAX_SPEED
        self._cmd = (_clamp(vx, -speed, speed), _clamp(vy, -speed, speed),
                     _clamp(yaw, -MAX_YAW_RATE, MAX_YAW_RATE), _clamp(dz, -min(MAX_CLIMB, config.CLIMB_SPEED), min(MAX_CLIMB, config.CLIMB_SPEED)))
        self._cmd_time = time.time()

    def limit(self, vx, vy):
        """
        Haalt het deel van de beweging weg dat te dicht bij een obstakel komt (Multi-ranger) of naar een
        andere drone toe gaat. Geeft (vx, vy, reden) terug.
        Er zijn bewust geen muren op basis van de geschatte positie (kamerrand, border): die schatting
        van het Flow deck loopt weg, en dan stopt de drone voor een muur die er niet is.
        """
        t = self.t
        if t["x"] is None:
            return vx, vy, ""
        reason = ""

        # Obstakels (Multi-ranger), in het assenstelsel van de drone: vx = vooruit, vy = links.
        # Voor de grens remt de drone af; hoe harder hij vliegt, hoe eerder dat begint. Is hij toch
        # binnen de grens gekomen (doorschieten, wegdrijven), dan duwt hij zich rustig terug, ook
        # als niemand stuurt. Zo stopt hij echt op de ingestelde afstand.
        near = config.OBSTACLE_MIN
        ranges = t["ranges"]
        blocked = []

        now = time.time()

        def toward_obstacle(v, side):
            """
            v is de snelheid richting dit obstakel (positief = ernaartoe). Geeft de toegestane snelheid
            en hoe hard de drone zich van dit obstakel af moet duwen.
            """
            d = ranges.get(side)
            if d is None or d < OBSTACLE_IGNORE:
                self._near_since.pop(side, None)
                return v, 0.0
            if d < near:
                blocked.append(side)
                since = self._near_since.setdefault(side, now)
                # Volle snelheid wegschuiven vanaf 5 cm binnen de grens, daarvoor naar verhouding
                push = config.OBSTACLE_PUSH * min(1.0, (near - d) / 0.05) if now - since >= PUSH_AFTER else 0.0
                return min(v, 0.0), push
            self._near_since.pop(side, None)
            zone = OBSTACLE_SLOW + max(v, 0.0) * OBSTACLE_REACT
            if v <= 0 or d >= near + zone:
                return v, 0.0
            return v * (d - near) / zone, 0.0

        vx, push_front = toward_obstacle(vx, "front")
        vx, push_back = toward_obstacle(-vx, "back")
        vx = -vx + push_back - push_front
        vy, push_left = toward_obstacle(vy, "left")
        vy, push_right = toward_obstacle(-vy, "right")
        vy = -vy + push_right - push_left
        top = config.MAX_SPEED
        vx, vy = _clamp(vx, -top, top), _clamp(vy, -top, top)
        if blocked:
            nl = {"front": "voor", "back": "achter", "left": "links van", "right": "rechts van"}
            reason = "obstakel " + nl[blocked[0]] + " de drone"

        a = math.radians(t["yaw"])
        wx = vx * math.cos(a) - vy * math.sin(a)
        wy = vx * math.sin(a) + vy * math.cos(a)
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
        self._stop_at = time.time()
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

    def simulate_fault(self, kind):
        """Alleen in simulatie: een storing nadoen, zodat je ziet welke melding het paneel geeft."""
        if not self.hub.sim or self.scf is None:
            return
        if kind == "link":
            self.simulate_failure()
            return
        from drivers import sim as sim_driver
        if kind not in sim_driver.FAULTS:
            return
        self.hub.log(f"{self.name}: storing nagedaan: {sim_driver.FAULTS[kind]}", "warn", popup=False)
        sim_driver.apply_fault(self.scf.body, kind)
        if kind == "battery":
            self._vbat_avg = config.BATTERY_MIN - 0.08   # anders duurt het even voor het gemiddelde zakt
        elif kind == "reset":
            self._vbat_avg = 0.0

    def arm(self):
        """Alleen armen: de motoren zijn dan klaar, maar de drone stijgt nog niet op."""
        if self.status != "connected" or self.mode != "idle":
            self.hub.log(f"{self.name}: armen kan alleen als hij verbonden is en op de grond staat", "warn")
            return False
        ok, why = self.ensure_armed()
        if ok:
            self._armed_at = time.time()
            self.hub.log(f"{self.name}: gearmd. Klik op Opstijgen als je klaar bent", "ok")
        else:
            self.hub.log(f"{self.name}: armen lukt niet. {why}", "error")
        return ok

    def disarm(self):
        """Motoren weer vergrendelen (alleen op de grond)."""
        if self.status != "connected" or self.mode != "idle":
            return False
        platform = getattr(self.scf.cf, "platform", None) if self.scf else None
        if platform is None or not hasattr(platform, "send_arming_request"):
            self.hub.log(f"{self.name}: deze cflib-versie kan niet ontarmen", "warn")
            return False
        platform.send_arming_request(False)
        self.hub.log(f"{self.name}: niet meer gearmd")
        return True

    def kill(self):
        """
        Motoren direct uit en ontarmen. De drone valt naar beneden.
        Eerst drie keer stop (een los pakketje kan verloren gaan), dan ontarmen: daarna voert de
        firmware zelf ook geen stuurcommando's meer uit tot er opnieuw gearmd wordt.
        """
        self._stop_at = time.time()
        if self.guard is None:
            return
        self.guard.killed = True
        self._land_request.set()
        cf = self.scf.cf if self.scf else None
        if cf is not None:
            for _ in range(3):
                try:
                    cf.commander.send_stop_setpoint()
                except Exception:
                    pass
            platform = getattr(cf, "platform", None)
            if platform is not None and hasattr(platform, "send_arming_request"):
                try:
                    platform.send_arming_request(False)
                except Exception:
                    pass
        flying = self.mode != "idle" or (self.t.get("z") or 0) > 0.1
        if self.mode == "mission":
            self.hub.mission.stop_drone(self.name)
        self.hub.log(f"{self.name}: motoren uit en ontarmd" + (", de drone valt" if flying else ""), "error")

    def _manual_loop(self):
        cmd = self.guard
        dt = 1 / config.LOOP_HZ
        low_since = None
        squal_since, squal_warned = None, False
        last_zr = None
        self.ground_offset = 0.0
        spun = False
        crashed = False
        hold_rows = []                # metingen met Hoogte vasthouden aan, voor het nakijken (zie _save_hold_rows)
        flight_start = time.time()
        try:
            ok, why = self.ensure_armed()
            if not ok:
                self.hub.log(f"{self.name}: kan niet opstijgen. {why}", "error")
                return
            # Net gearmd: de firmware heeft even nodig voordat de motoren reageren.
            wait = ARM_WAIT - (time.time() - self._armed_at)
            if wait > 0:
                end = time.time() + wait
                while time.time() < end and not self._land_request.is_set():
                    time.sleep(0.05)
            if not self._land_request.is_set():
                self.hub.log(f"{self.name}: opstijgen naar {self.target_z:.2f} m")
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

            if self.hold_height and not self._land_request.is_set():
                self.apply_climb_speed()          # vasthouden stond al aan: nu pas rustig (opstijgen gaat in het gewone tempo)
            last = time.time()
            while not self._land_request.is_set():
                now = time.time()
                # Accu bijna leeg: zelf landen.
                if 0 < self._vbat_avg < config.BATTERY_MIN:
                    low_since = low_since or now
                    if now - low_since > config.BATTERY_LOW_TIME:
                        self.hub.log(f"{self.name}: accu bijna leeg ({self._vbat_avg:.2f} V), landen", "warn", popup=True)
                        break
                else:
                    low_since = None
                # De firmware meldt een crash of omvallen: dan draaien de motoren niet meer
                sv = decode_supervisor(self.t["supervisor"])
                if sv and (sv["crashed"] or sv["tumbled"]) and spun:
                    self.hub.log(f"{self.name}: de firmware meldt dat de drone is gecrasht of omgevallen, "
                                 f"de motoren zijn uit. Zet hem rechtop en probeer opnieuw", "error")
                    crashed = True
                    break
                # Ziet het Flow deck de vloer slecht, dan drijft de drone weg zonder dat hij het merkt
                squal, zr = self.t.get("squal"), self.t.get("zrange")
                if squal is not None and zr is not None and zr >= FLOW_ON_HEIGHT and squal < SQUAL_LOW:
                    squal_since = squal_since or now
                    if now - squal_since > 1.0 and not squal_warned:
                        squal_warned = True
                        self.hub.log(f"{self.name}: het Flow deck ziet de vloer slecht (kwaliteit {squal}, "
                                     f"goed is boven {SQUAL_LOW}). Daardoor kan de drone wegdrijven. "
                                     f"Meer licht of een vloer met meer contrast helpt", "warn", popup=True)
                else:
                    squal_since = None

                fresh = now - self._cmd_time < DEADMAN
                vx, vy, yaw, dz = self._cmd if fresh else (0.0, 0.0, 0.0, 0.0)
                vx, vy, reason = self.limit(vx, vy)
                if reason != self.blocked:
                    # Dezelfde melding hooguit eens per 5 s: bij een muur wisselt hij anders steeds aan en uit
                    if reason and now - self._blocked_logged.get(reason, 0) > 5.0:
                        self._blocked_logged[reason] = now
                        self.hub.log(f"{self.name}: {reason}, die kant op kan niet", "warn")
                    self.blocked = reason
                self.target_z = _clamp(self.target_z + dz * (now - last), MIN_HEIGHT, config.MAX_HEIGHT)
                if self.hold_height:
                    # Met vasthouden: zelf hoger/lager sturen in het gewone tempo, daarna weer rustig
                    want = config.CLIMB_SPEED if dz or now - getattr(self, "_steered_at", 0.0) <= HOLD_QUIET \
                        else min(config.CLIMB_SPEED, HOLD_CLIMB)
                    if abs(want - self._climb_now()) > 1e-6:
                        self.apply_climb_speed(want)
                last = now
                zr = self.t.get("zrange")
                if zr != last_zr:                 # nieuwe meting van de hoogtemeter
                    self._follow_ground(zr, last_zr, bool(dz))
                    last_zr = zr
                    if self.hold_height and zr is not None and len(hold_rows) < 20 * 600:
                        hold_rows.append((round(now - flight_start, 3), round(zr, 4), round(self.t.get("z") or 0.0, 4),
                                          round(self.target_z, 4), round(self.ground_offset, 4),
                                          round(getattr(self, "_z_sent", 0.0), 4), int(bool(dz))))
                # Hoogte boven wat er nu onder ligt: het doel min wat er bij is gekomen
                z_send = _clamp(self.target_z + self.ground_offset, 0.05, config.HARD_MAX_HEIGHT)
                self._z_sent = z_send
                # Positieve yawrate is met de klok mee in send_hover_setpoint.
                cmd.send_hover_setpoint(vx, vy, -yaw, z_send)
                time.sleep(dt)

            if not cmd.killed and not crashed and self.scf is not None:
                if self.hold_height:
                    self.apply_climb_speed(config.CLIMB_SPEED)   # landen in het gewone tempo
                z = _clamp(self.t["z"], 0.05, self.target_z)
                steps = int(config.LAND_TIME * config.LOOP_HZ)
                down = False
                for i in range(steps):
                    cmd.send_hover_setpoint(0, 0, 0, max(z * (1 - i / steps), 0.03))
                    time.sleep(dt)
                    if i > steps // 3 and self._touched_down():
                        down = True          # staat op de grond: motoren meteen uit, niet nog doordraaien
                        break
                if not down:
                    for _ in range(int(0.15 * config.LOOP_HZ)):
                        cmd.send_hover_setpoint(0, 0, 0, 0.03)
                        time.sleep(dt)
                        if self._touched_down():
                            break
            if self.scf is not None:
                cmd.send_stop_setpoint()
                cmd.send_notify_setpoint_stop()
                self._disarm_after_landing()
                self.check_after_landing()
        except Exception as e:
            self.hub.log(f"{self.name}: fout tijdens vliegen. {explain(e)}", "error")
        finally:
            self._save_hold_rows(hold_rows)
            self.blocked = ""
            if self.mode == "manual":
                self.mode = "idle"
            if self.status == "flying":
                self._set_status("connected")
                if spun and not cmd.killed and not crashed:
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

    def apply_climb_speed(self, speed=None):
        """
        Hoogste stijg- en daalsnelheid in de firmware (posCtlPid.zVelMax, standaard 1 m/s). De hoogte
        wordt gemeten vanaf wat er onder de drone ligt: schuift er iets onder, dan wil hij meteen omhoog.
        Met deze grens gaat dat rustig. Aan te passen bij Instellingen: Maximale stijgsnelheid.
        """
        if "posCtlPid.zVelMax" not in (self.params or []):
            return
        try:
            if speed is None:
                speed = min(config.CLIMB_SPEED, HOLD_CLIMB) if self.hold_height and self.mode == "manual" \
                    else config.CLIMB_SPEED
            self.param_set("posCtlPid.zVelMax", round(float(speed), 2), quiet=True)
            self._climb = float(speed)
        except Exception as e:
            self.hub.log(f"{self.name}: stijgsnelheid instellen lukt niet. {explain(e)}", "warn")

    def flow_ground_mode(self, on):
        """
        Vlak boven de grond ziet de camera van het Flow deck te weinig: hij zit te laag om scherp te
        zien en er valt weinig licht onder. Die metingen laten de positie wegdrijven, zodat opstijgen
        mislukt. Daarom gebruikt de drone bij het opstijgen alleen de IMU en de hoogtemeter
        (motion.disable = 1), en komt het Flow deck erbij zodra hij FLOW_ON_HEIGHT hoog is.
        Geeft False als de firmware dat niet kan (dan blijft alles zoals het was).
        """
        if "motion.disable" not in (self.params or []):
            return False
        if on and not admin.get("takeoff_imu"):
            return False
        try:
            self.param_set("motion.disable", 1 if on else 0, quiet=True)
        except Exception:
            return False
        self._flow_off = on
        return True

    def _flow_back_on(self, start):
        """Zet het Flow deck weer aan zodra de drone hoog genoeg is, landt of na FLOW_ON_MAX."""
        try:
            while time.time() - start < FLOW_ON_MAX:
                t = self.snapshot()
                zr = t.get("zrange")
                if self.mode == "idle" or (zr is not None and zr >= FLOW_ON_HEIGHT):
                    break
                time.sleep(0.05)
        finally:
            if self._flow_off and self.scf is not None:
                self.flow_ground_mode(False)
                if self.mode != "idle":
                    self.hub.log(f"{self.name}: Flow deck doet weer mee")

    def settle_estimator(self, timeout=10.0, abort=lambda: False):
        """
        Zorgt dat de drone weet waar hij staat voordat hij opstijgt.

        1. Wacht tot hij stilstaat (gyroscoop en versnellingsmeter rustig). Een drone die tijdens het
           resetten beweegt, begint met een verkeerde positie en drijft daarna weg.
        2. Zet de Kalman-schatter aan: die combineert gyroscoop, versnellingsmeter, Flow deck en hoogtemeter.
        3. Zet het Flow deck tot 15 cm uit, reset de positie en wacht tot de hoogte rustig is
           (minder dan 3 cm spreiding in een seconde). x en y tellen niet mee, zie hieronder.
        Geeft (ok, uitleg) terug.
        """
        end = time.time() + timeout
        still_since = None
        while time.time() < end:
            if abort():
                return False, "afgebroken"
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
        if self.flow_ground_mode(True):
            self.hub.log(f"{self.name}: opstijgen op IMU en hoogtemeter, Flow deck komt erbij op "
                         f"{FLOW_ON_HEIGHT * 100:.0f} cm")
        elif admin.get("takeoff_imu") and "motion.disable" not in (self.params or []):
            self.hub.log(f"{self.name}: deze firmware kan het Flow deck niet tijdelijk uitzetten "
                         f"(motion.disable ontbreekt); opstijgen gaat met het Flow deck aan", "warn")
        self.reset_estimator()
        # Alleen de hoogte moet rustig zijn. x en y schommelen op de grond vaak flink: de camera van het
        # Flow deck ziet vlak boven de vloer te weinig, en zonder die camera loopt de IMU-schatting langzaam
        # weg. Dat corrigeert het Flow deck vanaf 15 cm vanzelf, dus daarvoor weigeren we niet meer.
        samples = []
        while time.time() < end:
            if abort():
                return False, "afgebroken"
            t = self.snapshot()
            if t["x"] is not None:
                samples.append((time.time(), t["x"], t["y"], t["z"]))
            samples = [s_ for s_ in samples if time.time() - s_[0] <= 1.0]
            if len(samples) >= 5 and time.time() - samples[0][0] > 0.8:
                spread_xy = max(max(s_[i] for s_ in samples) - min(s_[i] for s_ in samples) for i in (1, 2))
                spread_z = max(s_[3] for s_ in samples) - min(s_[3] for s_ in samples)
                if spread_z < SETTLE_Z:
                    if spread_xy >= SETTLE_XY:
                        self.hub.log(f"{self.name}: x/y schommelen op de grond {spread_xy * 100:.0f} cm; "
                                     f"in de lucht corrigeert het Flow deck dat")
                    self.reset_estimator(quiet=True)   # vlak voor het opstijgen nog één keer op nul
                    self.hub.log(f"{self.name}: staat stil, positie vergrendeld", "ok")
                    return True, ""
            time.sleep(0.1)
        detail = (f" (hoogte schommelt {spread_z * 100:.1f} cm)" if "spread_z" in locals() else "")
        return False, ("De hoogtemeting wordt niet rustig" + detail + ". Zit het Flow deck goed vast onder "
                       "de drone en ligt hij plat op een vlakke ondergrond?")

    def reset_estimator(self, quiet=False):
        self.param_set("kalman.resetEstimation", 1, quiet=True)
        time.sleep(0.1)
        self.param_set("kalman.resetEstimation", 0, quiet=True)
        if not quiet:
            self.hub.log(f"{self.name}: positie op nul gezet")

    def calibrate_sensors(self, seconds=3.0):
        """
        Meet 3 seconden hoe de sensoren er op de grond uitzien en zet de positieschatting op nul.
        De firmware kalibreert de gyroscoop alleen bij het opstarten (stilstaand en plat). Is de afwijking
        nu groot, dan zegt het logboek dat de drone uit en aan moet. Een scheef staande drone telt ook mee.
        """
        if self.scf is None or self.status != "connected" or self.mode != "idle" or self._preparing:
            self.hub.log(f"{self.name}: calibreren kan alleen als hij verbonden is en op de grond staat", "warn")
            return None
        self.hub.log(f"{self.name}: sensoren calibreren, hou hem {seconds:.0f} seconden stil op een vlakke ondergrond")
        rows = []
        end = time.time() + seconds
        while time.time() < end:
            if self.status != "connected" or self.mode != "idle":
                self.hub.log(f"{self.name}: calibreren afgebroken", "warn")
                return None
            t = self.snapshot()
            rows.append((list(t["gyro"]), list(t["acc"]), t["roll"], t["pitch"]))
            time.sleep(0.1)
        if len(rows) < 5:
            self.hub.log(f"{self.name}: te weinig metingen binnengekomen om te calibreren", "warn", popup=True)
            return None
        n = len(rows)
        gyro_mean = [sum(r[0][i] for r in rows) / n for i in range(3)]
        gyro_move = max(max(r[0][i] for r in rows) - min(r[0][i] for r in rows) for i in range(3))
        if gyro_move > GYRO_STILL:
            self.hub.log(f"{self.name}: calibreren mislukt: de drone beweegt. Zet hem plat neer, raak hem niet aan "
                         "en probeer opnieuw", "warn", popup=True)
            return None
        roll = sum(r[2] for r in rows) / n
        pitch = sum(r[3] for r in rows) / n
        acc_n = [math.sqrt(sum(a * a for a in r[1])) for r in rows if any(r[1])]
        acc = sum(acc_n) / len(acc_n) if acc_n else None
        problems = []
        bias = max(abs(g) for g in gyro_mean)
        if bias > GYRO_BIAS_MAX:
            problems.append(f"de gyroscoop heeft een afwijking van {bias:.1f} graden per seconde. De firmware meet die "
                            "alleen bij het opstarten: zet de drone uit, leg hem plat en stil neer en zet hem weer aan")
        if abs(roll) > TILT_MAX or abs(pitch) > TILT_MAX:
            problems.append(f"hij staat scheef (roll {roll:.1f}°, pitch {pitch:.1f}°). Leg hem op een vlakke ondergrond")
        if acc is not None and abs(acc - 1.0) > 0.05:
            problems.append(f"de versnellingsmeter meet {acc:.2f} g in plaats van 1.00 g")
        self.reset_estimator(quiet=True)
        meting = (f"gyro-afwijking {bias:.2f} °/s, roll {roll:.1f}°, pitch {pitch:.1f}°"
                  + (f", {acc:.2f} g" if acc is not None else ""))
        if problems:
            self.hub.log(f"{self.name}: calibratie klaar, positie op nul ({meting}). Let op: " + "; ".join(problems),
                         "warn", popup=True)
        else:
            self.hub.log(f"{self.name}: sensoren in orde en positie op nul gezet ({meting})", "ok")
        return not problems

    def set_hold_height(self, on):
        self.hold_height = on
        if not on:
            self.ground_offset = 0.0
        if self.mode == "manual" and self.scf is not None:
            # Met vasthouden rustiger stijgen en dalen: dan is wat eronder schuift goed te zien (HOLD_CLIMB)
            threading.Thread(target=self.apply_climb_speed, daemon=True).start()
        self.hub.log(f"{self.name}: hoogte vasthouden {'aan: reageert niet op wat eronder komt' if on else 'uit: volgt de ondergrond'}")

    def _follow_ground(self, zr, last_zr, climbing):
        """
        De drone meet zijn hoogte vanaf wat er onder hem ligt. Schuift er een hand onder, dan zakt die
        meting en wil de firmware omhoog. Met "hoogte vasthouden" schuift het paneel het doel even hard mee.

        Per meting rekent het paneel uit hoeveel de drone zelf bewogen kan hebben: de firmware stijgt of
        daalt met snelheid HOLD_KP x (doel - meting), hooguit HOLD_CLIMB. Wat de meting daarnaast
        verandert, komt van iets dat eronder schuift. Is dat sneller dan HOLD_START, dan begint een
        schuifmoment: tot het weer HOLD_SETTLE rustig is, gaat elke verandering boven de ruis mee in het
        doel. Zo blijft de drone op zijn hoogte, ook als de hand na een snelle start langzaam verder schuift.
        """
        now = time.time()
        if climbing:
            self._steered_at = now
            self._slide_until = 0.0
        prev_t = getattr(self, "_zr_time", None)
        self._zr_time = now
        if zr is None or last_zr is None or climbing or prev_t is None:
            return
        dt = max(now - prev_t, 0.02)
        jump = zr - last_zr
        if not self.hold_height or now - getattr(self, "_steered_at", 0.0) <= HOLD_QUIET:
            if jump < -0.08 and now - self._blocked_logged.get("onder", 0) > 5.0:
                self._blocked_logged["onder"] = now
                self.hub.log(f"{self.name}: iets onder de drone ({-jump * 100:.0f} cm), hij stijgt mee. "
                             f"Zet 'Hoogte vasthouden' aan om dat te voorkomen")
            return
        # Wat de drone zelf deed: de firmware stuurt naar het doel dat het paneel stuurde
        err = getattr(self, "_z_sent", last_zr) - last_zr
        own = _clamp(HOLD_KP * err, -self._climb_now(), self._climb_now()) * dt
        obj = jump - own                      # deel van de verandering dat van wat eronder schuift komt
        speed = abs(obj) / dt
        sliding = now < getattr(self, "_slide_until", 0.0)
        if not sliding:
            if speed < HOLD_START:
                return
            self._slide_start = now
            if obj < -0.05 and now - self._blocked_logged.get("onder", 0) > 5.0:
                self._blocked_logged["onder"] = now
                self.hub.log(f"{self.name}: iets onder de drone, hij blijft op dezelfde hoogte")
        if speed >= HOLD_NOISE:
            self.ground_offset += obj
            self._slide_until = min(now + HOLD_SETTLE, self._slide_start + HOLD_SLIDE_MAX)

    def _save_hold_rows(self, rows):
        """Metingen van Hoogte vasthouden bewaren als CSV in data/hoogte_vasthouden/, om na te kijken."""
        if len(rows) < 20:
            return
        try:
            folder = os.path.join(config.DATA_DIR, "hoogte_vasthouden")
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, f"{self.name}_{time.strftime('%Y%m%d_%H%M%S')}.csv")
            with open(path, "w", encoding="utf-8") as f:
                f.write("tijd_s,hoogtemeter_m,geschatte_z_m,doel_m,verschuiving_m,gestuurd_m,zelf_sturen\n")
                for r in rows:
                    f.write(",".join(str(v) for v in r) + "\n")
            self.hub.log(f"{self.name}: metingen van Hoogte vasthouden bewaard in "
                         f"{os.path.relpath(path, config.ROOT)}")
        except OSError:
            pass

    def _climb_now(self):
        """Stijgsnelheid die nu in de firmware staat (zie apply_climb_speed)."""
        return getattr(self, "_climb", config.CLIMB_SPEED)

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
        self.hub.log(f"{self.name}: {name}: {text}", "ok" if ok else ("info" if ok is None else "error"), popup=False)
        return ok

    # ---- lampjes (LED-ring / light dome): netjes na elkaar, in één draad

    def _lamps_reachable(self):
        """Lampjes mogen aan en uit, ook tijdens het vliegen: een parameter schrijven stoort de besturing niet."""
        if self.scf is None or self.status not in ("connected", "flying", "mission"):
            self.hub.log(f"{self.name}: de lampjes bedienen kan alleen als hij verbonden is", "warn")
            return False
        return True

    def _ring_ready(self):
        if not self._lamps_reachable():
            return False
        if not self.has("bcLedRing") or "ring.effect" not in (self.params or []):
            namen = ", ".join(deck_info.label(d) for d in sorted(self.decks_present or [])) or "geen decks"
            self.hub.log(f"{self.name}: de drone kent de lampjesinstelling ring.effect niet, dus de firmware ziet "
                         f"geen LED-ring. Gevonden decks: {namen}. Zit het deck goed vast en is de firmware "
                         "bijgewerkt?", "warn")
            return False
        return True

    def ring_stop(self, off=True):
        """Stopt een lopende regenboog. off=False: er komt meteen een nieuwe opdracht, dus niet eerst uitzetten."""
        run = getattr(self, "_rainbow_run", None)
        if run is not None:
            run["off"] = off
            run["stop"].set()

    @staticmethod
    def _byte(v):
        """Een kleurwaarde van 0 tot 255, wat de pagina ook stuurt."""
        try:
            return max(0, min(255, int(float(v))))
        except (TypeError, ValueError):
            return 0

    def ring_set(self, effect=7, r=0, g=0, b=0, head=None):
        if not self._ring_ready():
            return
        try:
            effect = max(0, min(255, int(float(effect))))
        except (TypeError, ValueError):
            effect = 0
        r, g, b = self._byte(r), self._byte(g), self._byte(b)
        self.ring_stop(off=False)
        with self._lamp_lock:      # wacht tot een lopende regenboog zijn huidige stap af heeft
            if effect == 7:
                for n, v in (("ring.solidRed", r), ("ring.solidGreen", g), ("ring.solidBlue", b)):
                    self.param_set(n, v, quiet=True)
            self.param_set("ring.effect", effect, quiet=True)
            if head is not None:
                self.param_set("ring.headlightEnable", 1 if head else 0, quiet=True)
        self.hub.log(f"{self.name}: lampjes ingesteld (effect {effect}" + (f", kleur {r}/{g}/{b}" if effect == 7 else "") + ")")

    def _rainbow(self, show, off, rounds=2):
        """
        Twee keer door alle kleuren; show(r, g, b) zet een kleur, off() zet de lampjes uit. Stopt met ring_stop().
        Een mislukte schrijfactie (even slechte radio) slaat die stap over; na 5 mislukte stappen achter
        elkaar stopt de test met een melding. Alleen kanalen die veranderen worden geschreven.
        """
        self.ring_stop(off=False)
        run = self._rainbow_run = {"stop": threading.Event(), "off": True}
        stop = run["stop"]
        self.hub.log(f"{self.name}: regenboogtest gestart")
        failed = 0
        last = [None, None, None]
        try:
            for step in range(int(rounds) * 36):
                if stop.is_set() or self.scf is None or self.status not in ("connected", "flying", "mission"):
                    break
                rgb = rainbow_rgb(step)
                with self._lamp_lock:
                    if stop.is_set():
                        break
                    try:
                        show(rgb, [i for i in range(3) if rgb[i] != last[i]])
                        last = list(rgb)
                        failed = 0
                    except Exception as e:
                        failed += 1
                        last = [None, None, None]
                        if failed >= 5:
                            self.hub.log(f"{self.name}: regenboogtest gestopt, schrijven naar de lampjes lukt niet. "
                                         f"{explain(e)}", "warn")
                            break
                stop.wait(0.2)
        finally:
            if run["off"] and self.scf is not None and self.status in ("connected", "flying", "mission"):
                try:
                    with self._lamp_lock:
                        off()
                except Exception:
                    pass
            self.hub.log(f"{self.name}: regenboogtest " + ("gestopt" if stop.is_set() else "klaar"))

    def ring_rainbow(self, rounds=2):
        if not self._ring_ready():
            return
        self.ring_stop(off=False)
        with self._lamp_lock:
            self.param_set("ring.effect", 7, quiet=True)
        names = ("ring.solidRed", "ring.solidGreen", "ring.solidBlue")

        def show(rgb, changed):
            for i in changed:
                self.param_set(names[i], rgb[i], quiet=True)
        self._rainbow(show, lambda: self.param_set("ring.effect", 0, quiet=True), rounds)

    # ---- Color LED deck (onder of boven): één kleur als getal W-R-G-B in colorLedBot.wrgb8888 / colorLedTop.wrgb8888

    def _led_param(self, which):
        deck = "bcColorLedBot" if which == "Bot" else "bcColorLedTop"
        name = f"colorLed{which}.wrgb8888"
        if not self._lamps_reachable():
            return None
        if not self.has(deck):
            self.hub.log(f"{self.name}: {deck_info.label(deck)} zit niet op deze drone", "warn")
            return None
        if name not in (self.params or []):
            groep = [p for p in (self.params or []) if p.startswith(f"colorLed{which}.")]
            self.hub.log(f"{self.name}: parameter {name} bestaat niet in deze firmware. Wel gevonden: "
                         f"{', '.join(groep) or 'niets'}", "warn")
            return None
        return name

    def led_set(self, which, r=0, g=0, b=0, w=0):
        name = self._led_param(which)
        if not name:
            return
        w, r, g, b = self._byte(w), self._byte(r), self._byte(g), self._byte(b)
        self.ring_stop(off=False)
        with self._lamp_lock:
            self.param_set(name, (w << 24) | (r << 16) | (g << 8) | b, quiet=True)
        self.hub.log(f"{self.name}: Color LED ({'onder' if which == 'Bot' else 'boven'}) kleur {r}/{g}/{b}")

    def led_rainbow(self, which, rounds=2):
        name = self._led_param(which)
        if name:
            self._rainbow(lambda rgb, changed: self.param_set(name, (rgb[0] << 16) | (rgb[1] << 8) | rgb[2], quiet=True),
                          lambda: self.param_set(name, 0, quiet=True), rounds)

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
