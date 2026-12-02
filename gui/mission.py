"""
De missie: alle drones die klaar zijn brengen samen de kamer in kaart.

Eén functie doet alles: verbinden, controleren, opstijgen, verkennen, landen,
kaart maken, exporteren en het verslag schrijven. De interface en main.py
gebruiken allebei deze klasse.
"""

import os
import threading
import time
from collections import Counter

import build_map
import config
from core import decks as deck_info
from core.data_logger import CsvLogger
from core.drone_state import SharedState
from core.errors import explain
from core.flight import fly
from core.mapping import LiveMapper
from gui.drone_link import ARM_WAIT


class Mission:
    def __init__(self, hub):
        self.hub = hub
        self.active = False
        self.busy = False          # bezig met voorbereiden of afronden
        self.phase = ""
        self.started = 0.0
        self.duration = config.FLIGHT_TIME
        self.names = []
        self.result = None         # samenvatting van de laatste missie
        self.shared = None
        self.mapper = None
        self.coverage = 0.0
        self.events = Counter()
        self._last_cov = 0.0

    def snapshot(self):
        return {
            "active": self.active,
            "busy": self.busy,
            "phase": self.phase,
            "elapsed": time.time() - self.started if self.active else 0.0,
            "duration": self.duration,
            "drones": self.names,
            "coverage": self.coverage,
            "target": config.COVERAGE_TARGET,
            "result": self.result,
        }

    # ------------------------------------------------------------ starten

    def start(self, duration=None, pattern=None, names=None, confirm=None):
        """
        Geeft True terug als de missie gestart is.
        names: alleen deze drones (standaard alle). confirm: functie die wordt
        aangeroepen vlak voor het opstijgen (main.py wacht daar op Enter).
        """
        hub = self.hub
        if self.active or self.busy:
            hub.log("Er loopt al een missie", "warn")
            return False
        if any(d.mode == "manual" for d in hub.drones.values()):
            hub.log("Land eerst alle drones die met de hand vliegen", "warn")
            return False
        self.busy = True
        try:
            return self._start(duration, pattern, names, confirm)
        finally:
            self.busy = False
            self.phase = ""

    def _start(self, duration, pattern, names, confirm):
        hub = self.hub
        wanted = [d for n, d in hub.drones.items() if names is None or n in names]

        # 1. Verbinden met wie nog niet verbonden is, allemaal tegelijk.
        self.phase = "verbinden"
        todo = [d for d in wanted if d.status in ("offline", "error")]
        threads = [threading.Thread(target=d.connect) for d in todo]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        time.sleep(1.0)  # eerste metingen afwachten

        # 2. Controle voor de start. Wie niet klaar is, doet niet mee.
        self.phase = "controleren"
        ready = []
        for d in wanted:
            if d.status != "connected":
                hub.log(f"{d.name}: doet niet mee ({d.status})", "warn")
                continue
            if d.decks_present is not None and not deck_info.can_map(d.decks_present):
                hub.log(f"{d.name}: doet niet mee, voor de kaart zijn een Flow deck en een "
                        f"Multi-ranger nodig", "warn")
                continue
            ok, _ = d.preflight()
            if ok:
                ready.append(d)
            else:
                hub.log(f"{d.name}: doet niet mee, controle niet in orde", "warn")
        if not ready:
            hub.log("Geen enkele drone is klaar om te vliegen. Bekijk de meldingen hierboven.", "error")
            return False

        # 3. Zones opnieuw verdelen over de drones die meedoen.
        self.names = [d.name for d in ready]
        all_cfgs = config.drones_for(self.names)
        for d in ready:
            d.cfg = all_cfgs[d.name]

        if confirm is not None:
            self.phase = "wachten"
            if not confirm(self.names):
                hub.log("Missie afgebroken")
                return False

        self.phase = "positie resetten"
        hub.log("Positie resetten, drones niet bewegen...")
        for d in ready:
            try:
                ok, why = d.settle_estimator()
                if not ok:
                    hub.log(f"{d.name}: {why}", "warn")
            except Exception as e:
                hub.log(f"{d.name}: {explain(e)}", "warn")

        # 4. Alles klaarzetten voor de vlucht.
        self.duration = float(duration or config.FLIGHT_TIME)
        config.FLIGHT_TIME = self.duration
        pattern = pattern if pattern in config.PATTERNS else config.PATTERN
        self.shared = SharedState(self.names)
        self.shared.on_log = self._flight_log
        self.mapper = LiveMapper()
        self.coverage = 0.0
        self.events = Counter()
        self.result = None
        hub.csv_logger = CsvLogger(config.DATA_DIR, self.names)
        self.info = {
            "started": time.time(),
            "sim": hub.sim,
            "pattern": pattern,
            "room": [config.ROOM[2], config.ROOM[3]],
            "flight_time": self.duration,
            "coverage_target": config.COVERAGE_TARGET,
            "min_dist": config.DRONE_MIN_DIST,
            "drones": all_cfgs,
            "settings": config.current_settings(),
        }
        hub.csv_logger.write_info(self.info)
        hub.mission_names = set(self.names)
        hub.shared = self.shared

        self.active = True
        self.started = time.time()
        hub.log(f"Missie gestart met {', '.join(self.names)}: {config.PATTERNS[pattern].lower()}, "
                f"maximaal {self.duration:.0f} s", "ok")

        threads = [threading.Thread(target=self._run_drone, args=(d, all_cfgs, pattern), daemon=True)
                   for d in ready]
        for t in threads:
            t.start()
        threading.Thread(target=self._finish, args=(threads,), daemon=True).start()
        return True

    # ------------------------------------------------------------ tijdens de vlucht

    def _flight_log(self, text, level="info"):
        """Meldingen van de vlucht zelf: tellen voor het verslag en naar het logboek."""
        reason = text.split(": ", 1)[-1]
        if not reason.startswith(("opstijgen", "landen", "verkennen")):
            self.events[reason] += 1
        self.hub.log(text, level)

    def record(self, name):
        """Nieuwe meting van een drone: opslaan en op de kaart zetten."""
        shared, logger, mapper = self.shared, self.hub.csv_logger, self.mapper
        if shared is None or logger is None:
            return
        state = shared.get(name)
        logger.write(state)
        others = [(o.x, o.y) for o in shared.others(name) if o.has_pose]
        mapper.add(state, others)

        now = time.time()
        if now - self._last_cov > 1.0:
            self._last_cov = now
            self.coverage = mapper.coverage()
            target = config.COVERAGE_TARGET / 100.0
            if target > 0 and self.coverage >= target and not shared.done_event.is_set():
                shared.done_event.set()
                self.hub.log(f"Dekking {self.coverage * 100:.0f} % bereikt, alle drones landen", "ok")

    def _run_drone(self, drone, all_cfgs, pattern):
        drone.guard.killed = False
        drone.mode = "mission"
        drone._set_status("mission")
        try:
            ok, why = drone.ensure_armed()
            if not ok:
                self.hub.log(f"{drone.name}: kan niet opstijgen. {why}", "error")
                self.shared.stop_drone(drone.name)
                return
            # Net gearmd: de Brushless heeft even nodig voordat de motoren reageren (net als bij handbesturing)
            wait = ARM_WAIT - (time.time() - drone._armed_at)
            end = time.time() + max(wait, 0.0)
            while time.time() < end and not self.shared.stop_event.is_set():
                time.sleep(0.05)
            drone.apply_climb_speed()
            if drone._flow_off:
                threading.Thread(target=drone._flow_back_on, args=(time.time(),), daemon=True).start()
            fly(drone.flight_scf(), drone.name, drone.cfg, self.shared, all_cfgs, pattern)
        except Exception as e:
            self.hub.log(f"{drone.name}: fout in missie. {explain(e)}", "error")
        finally:
            drone._disarm_after_landing()       # propellers meteen stil (de Brushless draait anders stationair door)
            if drone.mode == "mission":
                drone.mode = "idle"
            if drone.status == "mission":
                drone._set_status("connected")

    # ------------------------------------------------------------ afronden

    def _finish(self, threads):
        for t in threads:
            t.join()
        hub = self.hub
        shared = self.shared
        if shared.stop_event.is_set():
            reason = "gestopt met de noodstop of de stopknop"
        elif shared.done_event.is_set():
            reason = f"kamer in kaart gebracht ({self.coverage * 100:.0f} % gezien)"
        elif time.time() - self.started >= self.duration:
            reason = "vliegtijd voorbij"
        else:
            reason = "alle drones gestopt (geland, accu leeg of uitgevallen)"
        hub.log(f"Missie klaar: {reason}", "ok")

        logger = hub.csv_logger
        folder = logger.folder
        self.info.update(end_reason=reason, ended=time.time(), coverage_live=self.coverage,
                         events=dict(self.events))
        logger.write_info(self.info)
        hub.shared = None
        hub.mission_names = set()
        hub.csv_logger = None
        logger.close()
        for d in hub.drones.values():
            d.cfg = config.DRONES.get(d.name, d.cfg)
        self.active = False

        self.busy = True
        self.phase = "kaart maken"
        try:
            summary = build_map.run(folder)
            self.coverage = summary["coverage"]
            name = os.path.basename(folder)
            self.result = {
                "session": name,
                "coverage": summary["coverage"],
                "closest": summary["closest"],
                "reason": reason,
                "files": [{"name": f, "url": f"/data/{name}/{f}"} for f in summary["files"]],
            }
            hub.log(f"Kaart, export en verslag staan in data/{name}", "ok")
        except Exception as e:
            hub.log(f"Kaart maken mislukt. {explain(e)}", "error")
        finally:
            self.busy = False
            self.phase = ""

    # ------------------------------------------------------------ stoppen

    def stop_drone(self, name, quiet=False):
        """Eén drone uit de missie halen, de rest gaat door."""
        if self.shared is not None and name in self.names:
            self.shared.stop_drone(name)
            if not quiet:
                self.hub.log(f"{name}: uit de missie gehaald, de andere drones gaan door", "warn")

    def stop(self):
        if self.shared is not None and self.active:
            self.shared.stop_event.set()
            self.hub.log("Missie gestopt, alle drones landen", "warn")
