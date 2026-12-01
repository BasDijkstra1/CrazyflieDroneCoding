"""
Xbox-controller (of een andere controller) via USB, gelezen door het paneel zelf.

De browser kan ook controllers lezen, maar Firefox op Ubuntu (een snap) mag dat standaard niet, en in
de kioskmodus zie je dat niet. Daarom leest het paneel de controller rechtstreeks uit Linux:
/dev/input/js0 (de joystick-driver, standaard aanwezig). Alleen de standaardbibliotheek van Python.

Indeling (Xbox, modus 2), gelijk aan die in de browser en de handleiding:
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

# Nummers zoals de Linux-driver (xpad) ze geeft voor een Xbox-controller
AX_LX, AX_LY, AX_RX, AX_RY = 0, 1, 3, 4
BTN_A, BTN_B, BTN_BACK = 0, 1, 6


def stick(raw):
    v = max(-1.0, min(1.0, raw / 32767.0))
    if abs(v) < DEAD:
        return 0.0
    return (abs(v) - DEAD) / (1 - DEAD) * (1 if v > 0 else -1)


class Gamepad:
    def __init__(self, hub, pattern=DEVICES):
        self.hub = hub
        self.pattern = pattern
        self.name = None               # naam van de gekoppelde controller, None = geen
        self.axes = {}
        self.buttons = {}
        self._lock = threading.Lock()
        self._running = False
        self._was_moving = False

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
            if self.name != "geen toegang":
                self.name = "geen toegang"
                self.hub.log(f"Controller gevonden, maar het paneel mag hem niet lezen ({path}). Draai "
                             "./install_ubuntu.sh opnieuw en log uit en weer in", "warn")
            return
        except OSError:
            return
        name = self._device_name(path)
        with self._lock:
            self.axes, self.buttons = {}, {}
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
                return
            if kind != JS_BUTTON:
                return
            was = self.buttons.get(number, 0)
            self.buttons[number] = value
        if init or not value or was:
            return
        if number == BTN_BACK:
            self.hub.log("Noodstop via de controller", "error")
            self.hub.emergency()
            app = self.hub.app
            loop = getattr(self.hub, "loop", None)
            if app is not None and loop is not None and "scripts" in app:
                import asyncio
                asyncio.run_coroutine_threadsafe(app["scripts"].emergency(), loop)
            return
        drone = self.target()
        if drone is None:
            return
        if number == BTN_A:
            threading.Thread(target=drone.takeoff, daemon=True).start()
        elif number == BTN_B:
            drone.land()

    # ---------------------------------------------------------------- sturen

    def target(self):
        """De drone die in het paneel gekozen is, anders de eerste."""
        drones = self.hub.drones
        name = getattr(self.hub, "selected", None)
        if name in drones:
            return drones[name]
        return next(iter(drones.values()), None)

    def values(self):
        with self._lock:
            a = dict(self.axes)
        # Omhoog op een stick is een negatieve waarde
        return {"vx": -stick(a.get(AX_RY, 0)), "vy": -stick(a.get(AX_RX, 0)),
                "yaw": -stick(a.get(AX_LX, 0)), "dz": -stick(a.get(AX_LY, 0))}

    def _control_loop(self):
        while self._running:
            time.sleep(SEND_EVERY)
            if self.name in (None, "geen toegang"):
                continue
            drone = self.target()
            if drone is None or drone.mode != "manual":
                self._was_moving = False
                continue
            v = self.values()
            moving = any(v.values())
            if moving or self._was_moving:      # bewegen: blijven sturen; losgelaten: één keer nul
                speed = config.MAX_SPEED
                drone.move(v["vx"] * speed, v["vy"] * speed, v["yaw"] * 60, v["dz"] * 0.3)
            self._was_moving = moving
