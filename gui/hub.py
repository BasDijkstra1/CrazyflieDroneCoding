"""
De hub houdt alle drones, de missie en het logboek bij elkaar.
De webserver (server.py) en main.py gebruiken hem allebei.
"""

import collections
import os
import queue
import threading
import time

import config
from gui import admin, buzz
from core import decks as deck_info
from core.errors import explain
from drivers import scan as driver_scan
from drivers.crazyflie import address_of, merge_duplicates, same_drone
from core.data_logger import list_sessions, load_info, load_session
from gui.drone_link import MAX_CLIMB, MAX_YAW_RATE, DroneLink
from gui.mission import Mission

AUTO_DECK_TESTS = {"buzzer", "ring", "usd", "marker"}

PARAM_HINTS = [
    "led.bitmask", "health.startPropTest", "kalman.resetEstimation",
    "stabilizer.estimator", "stabilizer.controller", "commander.enHighLevel",
    "deck.bcFlow2", "deck.bcMultiranger", "motorPowerSet.enable", "motorPowerSet.m1",
]


class Hub:
    def __init__(self, sim, echo=True):
        self.sim = sim
        self.echo = echo
        self.drones = {n: DroneLink(n, c, self) for n, c in config.DRONES.items()}
        self.mission = Mission(self)
        self.shared = None
        self.csv_logger = None
        self.mission_names = set()
        self.clients = set()
        self.app = None            # webserver, als die er is
        self.loop = None           # asyncio-lus van de webserver (voor de noodstop via de controller)
        self.selected = None       # drone die in het paneel gekozen is (voor de controller)
        from gui.gamepad import Gamepad
        self.gamepad = Gamepad(self)
        self.scan_state = {"busy": False, "time": None, "found": [], "progress": 0.0}
        self._scan_lock = threading.Lock()
        self.check_busy = False
        self._logs = queue.Queue()
        self.log_history = collections.deque(maxlen=200)
        self.on_config = None      # de webserver zet hier een functie die de nieuwe instellingen naar de browsers stuurt
        for problem in config.LOAD_PROBLEMS:
            self.log(problem, "warn")

    # ------------------------------------------------------------ logboek

    def log(self, text, level="info", popup=None):
        """popup: ook als venster met OK laten zien. Standaard bij fouten (level "error")."""
        entry = {"t": time.time(), "text": text, "level": level,
                 "popup": level == "error" if popup is None else bool(popup)}
        self._logs.put(entry)
        self.log_history.append(entry)   # zo staat het logboek er na verversen van de pagina weer
        logger = self.csv_logger
        if logger is not None:
            logger.event(text, level)
        if self.echo:
            print(f"[{level}] {text}")

    def drain_logs(self):
        items = []
        while not self._logs.empty():
            items.append(self._logs.get_nowait())
        return items

    # ------------------------------------------------------------ berichten

    def config_message(self):
        return {
            "type": "config",
            "sim": self.sim,
            "drones": {n: {k: c[k] for k in ("uri", "height", "start", "start_yaw",
                                             "zone", "priority")}
                       for n, c in config.DRONES.items()},
            "room": config.ROOM,
            "margin": config.ROOM_MARGIN,
            "map": {"min": config.MAP_MIN, "max": config.MAP_MAX},
            "limits": {"speed": config.MAX_SPEED, "yaw": MAX_YAW_RATE, "climb": MAX_CLIMB,
                       "height": config.MAX_HEIGHT, "obstacle": config.OBSTACLE_MIN},
            "border": {"range": config.BORDER_RANGE, "max": config.limits_info()["BORDER_RANGE"]["limit"],
                       "height_max": config.limits_info()["MAX_HEIGHT"]["limit"],
                       "speed_max": config.limits_info()["MAX_SPEED"]["limit"]},
            "mapping": bool(admin.get("mapping_enabled")),
            "buzz": buzz.usable(),
            "buzz_preset": admin.get("buzz_preset"),
            "flight_time": config.FLIGHT_TIME,
            "pattern": config.PATTERN,
            "patterns": config.PATTERNS,
            "max_range": config.MAX_RANGE,
            "min_dist": config.DRONE_MIN_DIST,
            "battery": {"min": config.BATTERY_MIN, "takeoff": config.BATTERY_TAKEOFF_MIN},
            "params": PARAM_HINTS,
            "buzzer_effects": deck_info.BUZZER_EFFECTS,
            "ring_effects": deck_info.RING_EFFECTS,
        }

    def state_message(self):
        return {
            "type": "state",
            "t": time.time(),
            "drones": {n: d.snapshot() for n, d in self.drones.items()},
            "mission": self.mission.snapshot(),
            "scan": self.scan_state,
            "check_busy": self.check_busy,
            "gamepad": self.gamepad.snapshot(),
            "logs": self.drain_logs(),
        }

    # ------------------------------------------------------------ acties

    def land_all(self):
        for d in self.drones.values():
            d.land()

    def emergency(self):
        """Noodstop: bij alle verbonden drones direct motoren uit en ontarmen, daarna de missie stoppen."""
        hit = 0
        for d in self.drones.values():
            if d.scf is not None:
                d._stop_at = time.time()           # ook een opstijgen dat nog wordt voorbereid, stopt
            if d.guard is not None and d.scf is not None:
                d.kill()
                hit += 1
        if hit:
            self.log("NOODSTOP: alle motoren uit", "error")
        else:
            self.log("Noodstop gedrukt, maar er is geen drone met het paneel verbonden", "warn", popup=True)
        self.mission.stop()

    # ------------------------------------------------------------ zoeken en testen

    def name_for_uri(self, uri):
        for n, d in self.drones.items():
            if same_drone(d.cfg["uri"], uri):
                return n
        return None

    def scan(self, thorough=False):
        """
        Zoekt drones in de buurt. Drones die al verbonden zijn, tellen als gevonden.
        Geeft de lijst terug: [{"uri", "name"}], name = None als hij nog niet in de instellingen staat.
        thorough=True zoekt ook op alle adressen E7E7E7E7E0 t/m EF (duurt langer).
        """
        with self._scan_lock:
            busy = self.scan_state["busy"]
            if not busy:
                if self.mission.active or self.mission.busy:
                    self.log("Zoeken kan niet tijdens een missie", "warn")
                    return self.scan_state["found"]
                flying = [d.name for d in self.drones.values() if d.mode != "idle" and d.scf is not None]
                if flying:
                    # Zoeken deelt de Crazyradio: stuurcommando's naar een vliegende drone lopen dan vertraging op
                    self.log(f"Zoeken kan niet terwijl {', '.join(flying)} vliegt. Land eerst", "warn")
                    return self.scan_state["found"]
                self.scan_state = dict(self.scan_state, busy=True, progress=0.0)
        if busy:
            # Er wordt al gezocht (bijvoorbeeld bij het opstarten): wachten op die uitkomst
            end = time.time() + 120
            while self.scan_state["busy"] and time.time() < end:
                time.sleep(0.2)
            return self.scan_state["found"]
        self.log("Grondig zoeken naar drones… (dit duurt even)" if thorough else "Zoeken naar drones…")

        def progress(text, part=None):
            if part is not None:
                self.scan_state = dict(self.scan_state, progress=round(part, 2))
            if text:
                self.log(text, "warn" if part is None else "info")

        try:
            addresses = sorted({address_of(d.cfg["uri"]) for d in self.drones.values()})
            known = [d.cfg["uri"] for d in self.drones.values()]
            uris = driver_scan(self.sim, addresses, known, thorough, progress)
            uris = merge_duplicates(uris, known)     # één drone op buurkanalen of andere snelheid telt één keer
            connected = [d.cfg["uri"] for d in self.drones.values() if d.live]
            for uri in connected:
                if not any(same_drone(uri, u) for u in uris):
                    uris.append(uri)
            found = [{"uri": u, "name": self.name_for_uri(u)} for u in uris]
            self.scan_state = {"busy": False, "time": time.time(), "found": found, "progress": 1.0}
            known = [f["name"] for f in found if f["name"]]
            new = [f["uri"] for f in found if not f["name"]]
            missing = [n for n in self.drones if n not in known]
            if not found:
                self.log("Geen drones gevonden. Staan ze aan en zit de Crazyradio in de pc?"
                         + ("" if thorough else " Probeer Grondig zoeken."), "warn")
            else:
                self.log(f"{len(found)} drone(s) gevonden" + (f": {', '.join(known)}" if known else ""), "ok")
            for uri in new:
                self.log(f"Nieuwe drone gevonden op {uri}. Klik Toevoegen om hem te gebruiken", "warn")
            for n in missing:
                self.log(f"{n} niet gevonden. Staat hij aan en klopt het adres in Instellingen?"
                         + ("" if thorough else " Probeer Grondig zoeken."), "warn")
            return found
        except Exception as e:
            self.scan_state = dict(self.scan_state, busy=False)
            self.log(f"Zoeken mislukt. {explain(e)}", "error")
            return []

    def add_found(self, uri, force=False):
        """Een gevonden drone toevoegen aan de instellingen, met een vrije naam en startplek."""
        s = config.current_settings()
        if len(s["drones"]) >= config.drone_max():
            if config.drone_max() < 2:
                self.log("Meerdere drones gebruiken staat uit. Een beheerder zet dat aan op de admin-pagina.", "warn")
            else:
                self.log(f"Er zijn al {config.drone_max()} drones, meer kan niet.", "warn")
            return None
        used = {d["name"] for d in config.all_drones()}
        name = next(c for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" if c not in used)
        # Startplek: de plek langs y die het verst van de andere startplekken ligt.
        ys = [d["start"][1] for d in s["drones"]]
        m, width = s["ROOM_MARGIN"], s["ROOM_WIDTH"]
        options = [m + i * 0.05 for i in range(int((width - 2 * m) / 0.05) + 1)]
        # De eerste drone start in het midden van de breedte, een volgende zo ver mogelijk van de andere
        y = round(width / 2, 2) if not ys else max(options, key=lambda c: min(abs(c - o) for o in ys))
        heights = [d["height"] for d in s["drones"]]
        height = round(max(heights) + 0.2, 2) if heights else 0.4
        s["drones"].append({"name": name, "uri": uri, "height": min(height, s["MAX_HEIGHT"]),
                            "start": [0.5, round(y, 2)], "start_yaw": 0.0})
        errors = self.save_settings(s, force=force)
        if errors:
            self.log(f"Toevoegen lukt niet automatisch: {errors[0]} Pas het aan in Instellingen.", "error")
            return None
        for f in self.scan_state["found"]:
            if same_drone(f["uri"], uri):
                f["name"] = name
        self.log(f"Drone {name} toegevoegd. Controleer zijn startplek en hoogte in Instellingen", "ok")
        if self.on_config:
            self.on_config()       # meteen in beeld, ook als hij via "Zoeken, verbinden en motortest" kwam
        return name

    def check_all(self, motor_test=True):
        """Zoeken, verbinden met alle gevonden drones en daarna een motortest per drone."""
        if self.check_busy:
            return {}
        if self.busy():
            self.log("Land eerst alle drones", "warn")
            return {}
        self.check_busy = True
        results = {}
        try:
            found = self.scan()
            # Een nieuwe drone meteen toevoegen, maar alleen als het er precies één is. Zijn het er meer
            # (in een lokaal staan vaak meer drones aan), dan kiest de student zelf met Toevoegen.
            new = [f for f in found if not f["name"]]
            free = config.drone_max() - len(config.current_settings()["drones"])
            if new and free > 0:
                if len(new) == 1:
                    self.add_found(new[0]["uri"], force=True)
                else:
                    self.log(f"{len(new)} nieuwe drones gevonden. Kies je eigen drone met Toevoegen "
                             "(lijst onder de zoekknoppen)", "warn")
            names = [f["name"] for f in found if f["name"]]
            todo = [self.drones[n] for n in names if not self.drones[n].live]
            threads = [threading.Thread(target=d.connect) for d in todo]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            time.sleep(1.0)  # eerste metingen afwachten
            ready = [self.drones[n] for n in names if self.drones[n].status == "connected"]
            if not ready:
                self.log("Geen drone om te testen", "warn")
                return results
            for d in ready:
                d.preflight()
            if motor_test:
                for d in ready:   # na elkaar, zodat je ziet welke drone draait
                    results[d.name] = d.motor_test()
                good = [n for n, ok in results.items() if ok]
                bad = [n for n, ok in results.items() if not ok]
                self.log("Motortest klaar: " + (f"in orde: {', '.join(good)}" if good else "")
                         + ("; " if good and bad else "") + (f"NIET in orde: {', '.join(bad)}" if bad else ""),
                         "ok" if not bad else "warn")
            # Decks die je zonder handwerk kunt testen: geluid, lampjes, SD-kaart.
            for d in ready:
                for deck in d.decks_present or []:
                    kind = deck_info.DECKS.get(deck, (None, None, None))[2]
                    if kind in AUTO_DECK_TESTS:
                        d.deck_test(deck)
            return results
        finally:
            self.check_busy = False

    def busy(self):
        # Een drone die niet verbonden is, kan niet vliegen of testen: die telt niet als bezig
        return (self.mission.active or self.mission.busy or self.check_busy
                or any(d.mode != "idle" and d.scf is not None for d in self.drones.values()))

    def save_settings(self, new, force=False):
        """Instellingen opslaan. Geeft een lijst met fouten terug (leeg = gelukt). force: ook tijdens zoeken."""
        if self.busy() and not force:
            return ["Instellingen kun je pas aanpassen als alle drones op de grond staan"]
        new_names = [d.get("name") for d in new.get("drones", [])]
        if not all(new_names):
            return ["Geef elke drone een naam (bijvoorbeeld A)"]
        connected = [n for n, d in self.drones.items() if d.status not in ("offline", "error")]
        removed = [n for n in connected if n not in new_names]
        if removed:
            return [f"Verbreek eerst drone {', '.join(removed)} voordat je hem weghaalt"]
        old_uri = {n: d.cfg["uri"] for n, d in self.drones.items()}
        errors = config.save(new)
        if errors:
            return errors
        for n, cfg in config.DRONES.items():
            if n in self.drones:
                d = self.drones[n]
                if d.status not in ("offline", "error") and cfg["uri"] != old_uri.get(n):
                    self.log(f"{n}: nieuw radio-adres werkt na opnieuw verbinden", "warn")
                d.cfg = cfg
            else:
                self.drones[n] = DroneLink(n, cfg, self)
        for n in [n for n in self.drones if n not in config.DRONES]:
            del self.drones[n]
        self.log("Instellingen opgeslagen", "ok")
        return []

    # ------------------------------------------------------------ eerdere vluchten

    def set_limit(self, key, value):
        """
        Schuifjes in het paneel: maximale hoogte, bereik van de border of maximale snelheid.
        Mag ook tijdens het vliegen (het plafond van Admin begrenst het toch). Geeft een lijst met fouten.
        """
        errors = config.set_value(key, value)
        if errors:
            for e in errors:
                self.log(e, "warn")
            return errors
        if not self.mission.active:
            for n, cfg in config.DRONES.items():
                if n in self.drones:
                    self.drones[n].cfg = cfg
        return []

    def check_drone_max(self, n):
        """Mag het aantal drones naar n? Een drone die wegvalt moet eerst zijn losgekoppeld."""
        keep = {d["name"] for d in config.all_drones()[:n]}
        busy = [x for x, d in self.drones.items() if x not in keep and d.status not in ("offline", "error")]
        if busy:
            return f"Verbreek eerst drone {', '.join(busy)} voordat je het aantal drones verlaagt"
        return None

    def sync_drones(self):
        """Na een wijziging van het aantal drones: de drones in de hub gelijk trekken met config."""
        for n, cfg in config.DRONES.items():
            if n in self.drones:
                self.drones[n].cfg = cfg
            else:
                self.drones[n] = DroneLink(n, cfg, self)
        for n in [n for n in self.drones if n not in config.DRONES]:
            del self.drones[n]

    def sessions(self):
        out = []
        for folder in list_sessions(config.DATA_DIR)[:50]:
            info = load_info(folder)
            name = os.path.basename(folder)
            files = sorted(f for f in os.listdir(folder) if not f.startswith("."))
            out.append({
                "name": name,
                "started": info.get("started"),
                "sim": info.get("sim", False),
                "pattern": info.get("pattern"),
                "drones": list(info.get("drones", {})) or
                          [f[6:-4] for f in files if f.startswith("drone_") and f.endswith(".csv")],
                "coverage": info.get("coverage_live"),
                "reason": info.get("end_reason"),
                "files": [{"name": f, "url": f"/data/{name}/{f}"} for f in files],
            })
        return out

    def replay(self, name):
        """Metingen van een vlucht, 10 per seconde, om af te spelen in de interface."""
        folder = os.path.join(config.DATA_DIR, os.path.basename(name))
        if not os.path.isdir(folder):
            raise FileNotFoundError(f"Vlucht {name} bestaat niet")
        session = load_session(folder)
        info = load_info(folder)
        keys = ["t", "x", "y", "z", "yaw", "front", "back", "left", "right", "up", "vbat"]
        drones = {}
        t0 = min((rows[0]["t"] for rows in session.values() if rows), default=0.0)
        for n, rows in session.items():
            out, last = [], -1.0
            for r in rows:
                if r["x"] is None or r["t"] - last < 0.1:
                    continue
                last = r["t"]
                out.append([round(r["t"] - t0, 2) if k == "t" else
                            (None if r[k] is None else round(r[k], 3)) for k in keys])
            drones[n] = out
        room = info.get("room") or [config.ROOM[2], config.ROOM[3]]
        return {"name": name, "keys": keys, "drones": drones, "room": room,
                "zones": {n: c.get("zone") for n, c in info.get("drones", {}).items()},
                "heights": {n: c["height"] for n, c in info.get("drones", {}).items()}}
