"""
Xbox-controller (of een andere controller) via USB, gelezen door het paneel zelf.

De browser kan ook controllers lezen, maar Firefox op Ubuntu (een snap) mag dat standaard niet, en in
de kioskmodus zie je dat niet. Daarom leest het paneel de controller rechtstreeks uit Linux:
/dev/input/js0 (de joystick-driver, standaard aanwezig). Alleen de standaardbibliotheek van Python.

Welke knop en welke stick wat doet, staat in de instellingen (config.CONTROLLER) en is aan te passen
in Instellingen, tabblad Controller. Standaard (Xbox, modus 2):
  linker stick omhoog/omlaag = hoger/lager      linker stick links/rechts = draaien
  rechter stick omhoog/omlaag = vooruit/achteruit  rechter stick links/rechts = links/rechts
  A = opstijgen   B = landen   Back/View = noodstop voor alle drones
De grenzen van het paneel (obstakels, hoogte, snelheid) gelden net zo.

Toegang: deploy/99-crazyradio.rules geeft de groep plugdev toegang tot /dev/input/js*.
"""

import glob
import os
import struct
import threading
import time

import config

DEVICES = "/dev/input/js*"
EVENT = struct.Struct("<IhBB")      # tijd (ms), waarde, soort, nummer
JS_BUTTON, JS_AXIS, JS_INIT = 0x01, 0x02, 0x80
DEAD = 0.15                          # kleine uitslag van een stick telt niet
SEND_EVERY = 0.1                     # s tussen twee stuurcommando's
SPEED_STEPS = (0.25, 0.5, 0.75, 1.0) # Sneller/Langzamer: dit deel van de maximale snelheid

# Namen bij de nummers die Linux (driver xpad) aan een Xbox-controller geeft. Alleen om te tonen.
XBOX_AXES = {0: "Linker stick links/rechts", 1: "Linker stick omhoog/omlaag", 2: "Linker trekker (LT)",
             3: "Rechter stick links/rechts", 4: "Rechter stick omhoog/omlaag", 5: "Rechter trekker (RT)",
             6: "Kruistoets links/rechts", 7: "Kruistoets omhoog/omlaag"}
XBOX_BUTTONS = {0: "A", 1: "B", 2: "X", 3: "Y", 4: "LB", 5: "RB", 6: "Back / View", 7: "Start / Menu",
                8: "Xbox-knop", 9: "Linker stick indrukken", 10: "Rechter stick indrukken"}

# Standaardnummers, voor de tests en als de indeling leeg is
AX_LX, AX_LY, AX_RX, AX_RY = 0, 1, 3, 4
BTN_A, BTN_B, BTN_BACK = 0, 1, 6


def stick(raw):
    v = max(-1.0, min(1.0, raw / 32767.0))
    if abs(v) < DEAD:
        return 0.0
    return (abs(v) - DEAD) / (1 - DEAD) * (1 if v > 0 else -1)


class Gamepad:
    def __init__(self, hub, pattern=None):
        self.hub = hub
        self.pattern = pattern or os.environ.get("CF_GAMEPAD") or DEVICES   # CF_GAMEPAD: voor tests
        self.name = None               # naam van de gekoppelde controller, None = geen
        self.axes = {}
        self.buttons = {}
        self.rest = {}                 # beginstand per as; trekkers (LT/RT) rusten op -1 in plaats van 0
        self.speed_step = len(SPEED_STEPS) - 1
        self._lock = threading.Lock()
        self._running = False
        self._was_moving = False

    def mapping(self):
        return getattr(config, "CONTROLLER", None) or {"axes": {}, "buttons": {}}

    def snapshot(self):
        """Voor het paneel: is er een controller, en wat wordt er nu ingedrukt (tabblad Controller)."""
        if self.name is None:
            return None
        with self._lock:
            axes = {str(k): round(self._level(k, v), 2) for k, v in sorted(self.axes.items())}
            buttons = {str(k): bool(v) for k, v in sorted(self.buttons.items())}
        return {"name": self.name, "axes": axes, "buttons": buttons,
                "speed": SPEED_STEPS[self.speed_step],
                "axis_names": {str(k): XBOX_AXES.get(k, f"As {k}") for k in sorted(self.axes)},
                "button_names": {str(k): XBOX_BUTTONS.get(k, f"Knop {k}") for k in sorted(self.buttons)}}

    # ---------------------------------------------------------------- starten

    def start(self):
        if self._running:
            return
        self._running = True
        threading.Thread(target=self._find_loop, daemon=True, name="gamepad").start()
        threading.Thread(target=self._control_loop, daemon=True, name="gamepad-sturen").start()

    def stop(self):
        self._running = False

    def _find_loop(self):
        """Zoekt elke 2 s naar een controller; is er een, dan lezen tot hij wordt losgekoppeld."""
        while self._running:
            paths = sorted(glob.glob(self.pattern))
            if paths:
                self._read(paths[0])
            time.sleep(2.0)

    def _device_name(self, path):
        base = os.path.basename(path)
        try:
            with open(f"/sys/class/input/{base}/device/name") as f:
                return f.read().strip()
        except OSError:
            return "controller"

    def _read(self, path):
        try:
            f = open(path, "rb", buffering=0)
        except PermissionError:
            if not getattr(self, "_denied", False):
                self._denied = True
                self.hub.log(f"Controller gevonden, maar het paneel mag hem niet lezen ({path}). Draai "
                             "./install_ubuntu.sh opnieuw en log uit en weer in", "warn")
            return
        except OSError:
            return
        name = self._device_name(path)
        with self._lock:
            self.axes, self.buttons, self.rest = {}, {}, {}
        self.name = name
        self.hub.log(f"Controller verbonden via USB: {name}", "ok")
        try:
            with f:
                while self._running:
                    data = f.read(EVENT.size)
                    if not data or len(data) < EVENT.size:
                        break
                    _, value, kind, number = EVENT.unpack(data)
                    self._event(value, kind, number)
        except OSError:
            pass
        finally:
            self.name = None
            with self._lock:
                self.axes, self.buttons = {}, {}
            self.hub.log("Controller losgekoppeld", "warn")

    def _event(self, value, kind, number):
        init = bool(kind & JS_INIT)        # beginstand bij het openen: geen knopdruk
        kind &= ~JS_INIT
        with self._lock:
            if kind == JS_AXIS:
                self.axes[number] = value
                if init:
                    self.rest[number] = value
                return
            if kind != JS_BUTTON:
                return
            was = self.buttons.get(number, 0)
            self.buttons[number] = value
        if init or not value or was:
            return
        action = self.mapping().get("buttons", {}).get(str(number))
        if action:
            self.do(action)

    # ---------------------------------------------------------------- knoppen

    def do(self, action):
        hub = self.hub
        if action == "emergency":
            hub.log("Noodstop via de controller", "error")
            hub.emergency()
            app, loop = hub.app, getattr(hub, "loop", None)
            if app is not None and loop is not None and "scripts" in app:
                import asyncio
                asyncio.run_coroutine_threadsafe(app["scripts"].emergency(), loop)
            return
        if action in ("faster", "slower"):
            self.speed_step = max(0, min(len(SPEED_STEPS) - 1, self.speed_step + (1 if action == "faster" else -1)))
            hub.log(f"Controller: snelheid {SPEED_STEPS[self.speed_step] * 100:.0f} % van het maximum")
            return
        if action == "script":
            self._script()
            return
        if action == "next_drone":
            names = list(hub.drones)
            if names:
                i = names.index(hub.selected) if hub.selected in names else -1
                hub.selected = names[(i + 1) % len(names)]
                hub.log(f"Controller stuurt nu drone {hub.selected}")
            return
        drone = self.target()
        if drone is None:
            return
        if action == "takeoff":
            threading.Thread(target=drone.takeoff, daemon=True).start()
        elif action == "land":
            drone.land()
        elif action == "kill":
            drone.kill()
        elif action == "arm":
            threading.Thread(target=drone.arm, daemon=True).start()
        elif action == "disarm":
            threading.Thread(target=drone.disarm, daemon=True).start()
        elif action == "hold":
            drone.set_hold_height(not drone.hold_height)

    def _script(self):
        """
        Het script dat open staat in het tabblad Scripts starten (de opgeslagen versie), of stoppen als er
        al een draait. Verbonden drones worden eerst losgekoppeld, net als bij Uitvoeren in het tabblad.
        """
        hub = self.hub
        app, loop = hub.app, getattr(hub, "loop", None)
        if app is None or loop is None or "scripts" not in app:
            return
        import asyncio
        runner = app["scripts"]

        async def go():
            if runner.running():
                hub.log(f"Controller: script {runner.name} stoppen")
                await runner.stop()
                return
            name = runner.selected
            if not name:
                hub.log("Controller: open eerst een script in het tabblad Scripts", "warn", popup=True)
                return
            hub.log(f"Controller: script {name} starten")
            r = await runner.start(name, free_radio=True)
            if not r.get("ok"):
                hub.log(f"Controller: script {name} starten lukt niet. {r.get('error', '')}", "warn", popup=True)
        asyncio.run_coroutine_threadsafe(go(), loop)

    # ---------------------------------------------------------------- sturen

    def target(self):
        """De drone die in het paneel gekozen is, anders de eerste."""
        drones = self.hub.drones
        name = getattr(self.hub, "selected", None)
        if name in drones:
            return drones[name]
        return next(iter(drones.values()), None)

    def _is_trigger(self, number):
        return abs(self.rest.get(number, 0)) > 16000

    def _level(self, number, raw):
        """Uitslag van -1 tot 1; een trekker van 0 (los) tot 1 (helemaal ingedrukt)."""
        rest = self.rest.get(number, 0)
        if abs(rest) > 16000:
            return max(0.0, min(1.0, abs(raw - rest) / 65534.0))
        return max(-1.0, min(1.0, raw / 32767.0))

    def values(self):
        """Sticks naar bewegingen volgens de indeling. Omhoog op een stick is negatief, vandaar het minteken."""
        with self._lock:
            a = dict(self.axes)
        out = {"vx": 0.0, "vy": 0.0, "yaw": 0.0, "dz": 0.0}
        for num, m in self.mapping().get("axes", {}).items():
            if m["action"] not in out:
                continue
            n = int(num)
            if self._is_trigger(n):             # trekker: indrukken is de positieve kant
                lvl = self._level(n, a.get(n, self.rest[n]))
                v = 0.0 if lvl < DEAD else (lvl - DEAD) / (1 - DEAD)
            else:
                v = -stick(a.get(n, 0))
            out[m["action"]] += -v if m.get("invert") else v
        return {k: max(-1.0, min(1.0, v)) for k, v in out.items()}

    def _control_loop(self):
        while self._running:
            time.sleep(SEND_EVERY)
            if self.name is None:
                continue
            drone = self.target()
            if drone is None or drone.mode != "manual":
                self._was_moving = False
                continue
            v = self.values()
            moving = any(v.values())
            if moving or self._was_moving:      # bewegen: blijven sturen; losgelaten: één keer nul
                speed = config.MAX_SPEED * SPEED_STEPS[self.speed_step]
                drone.move(v["vx"] * speed, v["vy"] * speed, v["yaw"] * 60, v["dz"] * 0.3)
            self._was_moving = moving
