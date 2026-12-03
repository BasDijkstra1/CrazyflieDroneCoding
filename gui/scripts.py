"""
Python-scripts schrijven, opslaan en uitvoeren vanuit het control panel.

Een script draait als eigen proces (met dezelfde Python en dus met cflib). Wat het
print, komt live in de console van de interface; foutmeldingen staan er in het rood.
De noodstop stopt het script direct en probeert de motoren van de drones uit te zetten.

Een script krijgt deze omgevingsvariabelen:
  CF_DRONES   JSON met de drones uit de instellingen, bijvoorbeeld {"A": "radio://0/80/2M/E7E7E7E7E7"}
  CF_SIM      "1" als het panel met nepdrones draait
en kan `import cf_script` gebruiken (zie cf_script.py in de hoofdmap).
"""

import asyncio
import collections
import json
import os
import re
import signal
import sys
import time

import config
from gui import admin

NAME_RE = re.compile(r"[A-Za-z0-9_\-]{1,60}\.py")
MAX_CODE = 500_000
MAX_LINE = 2000
FLUSH_EVERY = 0.1        # s: uitvoer van een script gaat in pakketjes naar de browser, niet per regel
MAX_PER_FLUSH = 200      # regels per pakketje; print een script sneller, dan slaan we regels over
DISCONNECT_WAIT = 8.0    # s: zo lang mag het loskoppelen van de drones duren voor het script start
RADIO_FREE_WAIT = 1.0    # s: daarna even wachten tot de Crazyradio echt vrij is
SIM_PREFIX = "@@SIM "    # zo begint een regel met de toestand van de gesimuleerde drone (niet in de console)
WORLDS = ("leeg", "doos")


def sim_world(kind="doos"):
    """De kamer voor Simuleren: afmetingen uit Instellingen, startplek van de eerste drone."""
    import math
    L, W = float(config.ROOM_LENGTH), float(config.ROOM_WIDTH)
    first = next(iter(config.DRONES.values()), None)
    start = list(first["start"]) if first else [0.5, W / 2]
    yaw = float(first.get("start_yaw", 0.0)) if first else 0.0
    boxes = []
    if kind == "doos":
        # Een doos van 40 x 60 cm, 1,5 m voor de startplek: om tegenaan te vliegen of omheen te gaan
        a = math.radians(yaw)
        cx, cy = start[0] + 1.5 * math.cos(a), start[1] + 1.5 * math.sin(a)
        hx, hy = (0.2, 0.3) if abs(math.cos(a)) >= abs(math.sin(a)) else (0.3, 0.2)
        if 0.3 < cx < L - 0.3 and 0.3 < cy < W - 0.3:
            boxes.append([round(cx - hx, 2), round(cy - hy, 2), round(cx + hx, 2), round(cy + hy, 2)])
    return {"room": [L, W], "start": start, "start_yaw": yaw, "boxes": boxes, "ceiling": 2.5}
BACKLOG = 500


class ScriptError(Exception):
    pass


def scripts_dir():
    path = os.path.join(config.ROOT, admin.get("scripts_dir"))
    os.makedirs(path, exist_ok=True)
    return path


def standard_dir():
    """Map met de standaard scripts (in de repository, door jou te bewerken)."""
    return os.environ.get("CF_STANDARD_DIR") or os.path.join(config.ROOT, "standaard_scripts")


LEVEL_RE = re.compile(r"niveau:\s*(makkelijk|normaal|expert)", re.I)


def level_of(path):
    """Het niveau uit de beginregels van een script ('Niveau: makkelijk.'), standaard normaal."""
    try:
        with open(path, encoding="utf-8") as f:
            m = LEVEL_RE.search(f.read(1500))
    except OSError:
        return "normaal"
    return m[1].lower() if m else "normaal"


def _check(name):
    if not NAME_RE.fullmatch(name or ""):
        raise ScriptError("Ongeldige naam. Gebruik letters, cijfers, - en _, en eindig op .py")


def _std_path(name):
    _check(name)
    return os.path.join(standard_dir(), name)


def _path(name):
    """Het eigen bestand van de student (een aangepaste kopie of een eigen script)."""
    _check(name)
    return os.path.join(scripts_dir(), name)


def _run_path(name):
    """Waar een script echt staat: eigen kopie als die er is, anders het standaard script."""
    p = _path(name)
    return p if os.path.exists(p) else _std_path(name)


def _read_file(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


class ScriptRunner:
    def __init__(self, hub, sim, send):
        self.hub = hub
        self.sim = sim
        self.send = send                      # async functie: stuurt een dict naar alle browsers
        self.proc = None
        self.name = None
        self.started = 0.0
        self.log = collections.deque(maxlen=BACKLOG)
        self._stopping = False
        self._pending = collections.deque(maxlen=MAX_PER_FLUSH)   # regels die nog naar de browser moeten
        self._skipped = 0
        self._last_flush = 0.0
        self.simulating = False   # draait het script tegen de gesimuleerde drone?
        self.selected = None      # script dat open staat in het tabblad Scripts (voor de controllerknop)
        self._sim_state = None    # laatste toestand van de gesimuleerde drone

    # ---- bestanden

    def list(self):
        items = {}
        if os.path.isdir(standard_dir()):
            for f in os.listdir(standard_dir()):
                if NAME_RE.fullmatch(f):
                    st = os.stat(os.path.join(standard_dir(), f))
                    items[f] = {"name": f, "size": st.st_size, "mtime": st.st_mtime, "standard": True, "modified": False,
                                 "level": level_of(os.path.join(standard_dir(), f))}
        for f in os.listdir(scripts_dir()):
            if NAME_RE.fullmatch(f):
                st = os.stat(os.path.join(scripts_dir(), f))
                std = items.get(f)
                items[f] = {"name": f, "size": st.st_size, "mtime": st.st_mtime,
                            "standard": bool(std), "modified": bool(std),
                            "level": std["level"] if std else level_of(os.path.join(scripts_dir(), f))}
        return [items[k] for k in sorted(items)]

    def read(self, name):
        p = _run_path(name)
        if not os.path.exists(p):
            raise ScriptError("Dit script bestaat niet")
        self.selected = name          # openen in het tabblad = het script voor de controllerknop
        return _read_file(p)

    def save(self, name, code):
        if not isinstance(code, str) or len(code) > MAX_CODE:
            raise ScriptError("Het script is te groot")
        p = _path(name)
        std = _std_path(name)
        if os.path.exists(std) and _read_file(std) == code:
            # Gelijk aan het standaard script: geen eigen kopie nodig
            if os.path.exists(p):
                os.remove(p)
            return
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(code)
        os.replace(tmp, p)

    def delete(self, name):
        """Eigen script verwijderen, of bij een aangepast standaard script terugzetten naar het standaard script."""
        p = _path(name)
        if self.running() and self.name == name:
            raise ScriptError("Stop eerst het script dat nu draait")
        if not os.path.exists(p):
            if os.path.exists(_std_path(name)):
                raise ScriptError("Dit is een standaard script en kan hier niet weg. "
                                  "Haal het uit de map standaard_scripts als het weg moet.")
            return
        try:
            os.remove(p)
        except OSError as e:
            raise ScriptError(f"Verwijderen mislukt: {e.strerror or e}")

    # ---- uitvoeren

    def running(self):
        return self.proc is not None and self.proc.returncode is None

    def status(self):
        return {"running": self.running(), "name": self.name if self.running() else None,
                "simulating": self.simulating and self.running(),
                "log": list(self.log)}

    def _busy_drones(self):
        """Drones die al met de Crazyradio verbonden zijn (het script kan die dan niet gebruiken)."""
        if self.sim:
            return [], []
        connected = [n for n, d in self.hub.drones.items() if d.scf is not None]
        flying = [n for n, d in self.hub.drones.items() if d.mode != "idle"]
        return connected, flying

    async def start(self, name, free_radio=False, simulate=False, world="doos"):
        """
        Script starten. Het wordt ook het gekozen script voor de controllerknop "Script starten / stoppen".
        Geeft {"ok": True} of {"ok": False, "error": ..., "needs_disconnect": [...]}.
        simulate=True: het script krijgt een nagebootste cflib (map sim_cflib/) en vliegt in een kamer op
        het scherm. Geen radio nodig, en er is geen bescherming: botsen kan.
        """
        if self.running():
            return {"ok": False, "error": f"{self.name} draait al. Stop dat script eerst."}
        p = _run_path(name)
        if not os.path.exists(p):
            return {"ok": False, "error": "Sla het script eerst op"}
        self.selected = name
        if simulate:
            return await self._launch(name, p, simulate=True, world=world if world in WORLDS else "doos")
        connected, flying = self._busy_drones()
        if flying:
            return {"ok": False, "error": f"Drone {', '.join(flying)} is bezig. Laat eerst landen."}
        if connected:
            if not free_radio:
                return {"ok": False, "needs_disconnect": connected,
                        "error": f"Drone {', '.join(connected)} is verbonden met het panel. "
                                 "Het script kan de Crazyradio pas gebruiken als die verbinding dicht is."}
            loop = asyncio.get_running_loop()
            try:
                await asyncio.wait_for(asyncio.gather(*[
                    loop.run_in_executor(None, self.hub.drones[n].disconnect) for n in connected]),
                    DISCONNECT_WAIT)
            except asyncio.TimeoutError:
                return {"ok": False, "error": "Loskoppelen van de drone duurt te lang. Zet de drone uit en "
                                              "aan, of haal de Crazyradio eruit en steek hem er weer in"}
            await asyncio.sleep(RADIO_FREE_WAIT)   # cflib geeft de USB-stick net na het sluiten vrij
        return await self._launch(name, p)

    async def _launch(self, name, p, simulate=False, world="doos"):
        env = os.environ.copy()
        env["PYTHONUNBUFFERED"] = "1"
        env["PYTHONPATH"] = config.ROOT + os.pathsep + env.get("PYTHONPATH", "")
        env["CF_DRONES"] = json.dumps({n: c["uri"] for n, c in config.DRONES.items()})
        env["CF_SIM"] = "1" if self.sim else "0"
        env["CF_CACHE"] = config.CACHE_DIR      # zelfde cache als het paneel: verbinden gaat dan sneller
        if simulate:
            env["PYTHONPATH"] = os.path.join(config.ROOT, "sim_cflib") + os.pathsep + env["PYTHONPATH"]
            env["CF_SIM"] = "0"                    # cf_script.stop_if_sim() moet hier niet stoppen
            env["CF_SCRIPT_SIM"] = "1"
            env["CF_SIM_WORLD"] = json.dumps(sim_world(world))
        self.simulating = simulate
        self._sim_state = None
        self.proc = await asyncio.create_subprocess_exec(
            sys.executable, "-u", p, cwd=scripts_dir(), env=env,
            stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE, start_new_session=True)
        self.name = name
        self.started = time.time()
        self._stopping = False
        self._pending.clear()
        self._skipped = 0
        self.log.clear()
        await self._emit("start", f"▶ {name} gestart" + (" in de simulatie" if simulate else ""))
        proc = self.proc
        asyncio.create_task(self._pump(proc.stdout, "out"))
        asyncio.create_task(self._pump(proc.stderr, "err"))
        asyncio.create_task(self._wait(proc, name))
        return {"ok": True}

    async def _emit(self, kind, text):
        entry = {"kind": kind, "text": text, "t": round(time.time() - (self.started or time.time()), 2)}
        self.log.append(entry)
        await self.send({"type": "script", **entry, "running": self.running(), "name": self.name})

    async def _pump(self, stream, kind):
        """
        Leest de uitvoer van het script. Regels gaan per FLUSH_EVERY als één pakketje naar de browser:
        een script dat in een lus heel snel print, liet anders de browser vastlopen.
        """
        while True:
            try:
                line = await stream.readline()
            except ValueError:            # regel langer dan de buffer (64 kB): overslaan en doorgaan
                line = b"[regel te lang, overgeslagen]\n"
            if not line:
                await self._flush()
                return
            text = line.decode("utf-8", "replace").rstrip("\r\n")
            if self.simulating and kind == "out" and text.startswith(SIM_PREFIX):
                self._sim_state = text[len(SIM_PREFIX):]     # alleen de laatste toestand telt
                if time.time() - self._last_flush >= FLUSH_EVERY:
                    await self._flush()
                continue
            text = text[:MAX_LINE]
            entry = {"kind": kind, "text": text, "t": round(time.time() - (self.started or time.time()), 2)}
            self.log.append(entry)
            if len(self._pending) >= MAX_PER_FLUSH:
                self._skipped += 1        # de oudste regel valt weg; de laatste (vaak een foutmelding) blijven
            self._pending.append(entry)
            if time.time() - self._last_flush >= FLUSH_EVERY:
                await self._flush()

    async def _flush(self):
        self._last_flush = time.time()
        if self._sim_state is not None:
            raw, self._sim_state = self._sim_state, None
            try:
                await self.send({"type": "script_sim", "state": json.loads(raw)})
            except ValueError:
                pass
        if not self._pending and not self._skipped:
            return
        lines = list(self._pending)
        self._pending.clear()
        if self._skipped:
            lines.insert(0, {"kind": "err", "text": f"… {self._skipped} regels overgeslagen (het script print te snel)",
                             "t": lines[0]["t"] if lines else 0})
            self._skipped = 0
        await self.send({"type": "script", "lines": lines, "running": self.running(), "name": self.name})

    async def _wait(self, proc, name):
        limit = admin.get("script_max_seconds")
        try:
            if limit:
                await asyncio.wait_for(proc.wait(), limit)
            else:
                await proc.wait()
        except asyncio.TimeoutError:
            await self._emit("err", f"Maximale scripttijd van {limit} s bereikt, script gestopt")
            self._kill_group(proc, signal.SIGTERM)
            try:
                await asyncio.wait_for(proc.wait(), 3)
            except asyncio.TimeoutError:
                self._kill_group(proc, signal.SIGKILL)
                await proc.wait()
        code = proc.returncode
        await asyncio.sleep(0.1)            # laat de laatste regels nog binnenkomen
        await self._flush()
        if self._stopping:
            await self._emit("exit", f"■ {name} gestopt")
        elif code == 0:
            await self._emit("exit", f"✓ {name} klaar")
        else:
            await self._emit("exit", f"✗ {name} stopte met foutcode {code}")

    @staticmethod
    def _kill_group(proc, sig):
        try:
            os.killpg(proc.pid, sig)
        except (ProcessLookupError, PermissionError):
            pass

    async def stop(self):
        """Netjes stoppen (Ctrl+C-signaal), en als het script blijft hangen alsnog hard."""
        if not self.running():
            return
        proc = self.proc
        self._stopping = True
        self._kill_group(proc, signal.SIGINT)
        try:
            await asyncio.wait_for(proc.wait(), 2.5)
        except asyncio.TimeoutError:
            self._kill_group(proc, signal.SIGKILL)

    async def emergency(self):
        """Noodstop: het script direct doden en daarna de motoren van alle drones uitzetten."""
        was_running = self.running()
        if was_running:
            self._stopping = True
            self._kill_group(self.proc, signal.SIGKILL)
            await self._emit("err", "NOODSTOP: script direct gestopt" + (
                "" if self.simulating else ", motoren worden uitgezet"))
        if was_running and not self.sim and not self.simulating:
            loop = asyncio.get_running_loop()
            uris = [c["uri"] for c in config.DRONES.values()]
            await loop.run_in_executor(None, self._stop_motors, uris)

    def _stop_motors(self, uris):
        """
        Direct na het stoppen van het script: ruwe stop- en ontarmpakketjes, zonder eerst een volledige
        verbinding op te bouwen (dat duurde seconden, en zo lang bleef de drone in de lucht).
        De firmware zet de motoren ook zelf uit als de commando's wegvallen, maar pas na zo'n 2 s.
        """
        try:
            from drivers.crazyflie import stop_raw
            reached = stop_raw(uris)
        except Exception as e:
            self.hub.log(f"Noodstop na het script: Crazyradio niet bereikbaar ({e}). De drone stopt zelf "
                         f"zodra er geen commando's meer komen", "warn")
            return
        for uri in uris:
            if uri in reached:
                self.hub.log(f"{uri}: motoren uit en ontarmd", "warn")
            else:
                self.hub.log(f"{uri}: geen antwoord op de noodstop (de drone stopt zelf zodra er geen "
                             f"commando's meer komen)", "warn")
