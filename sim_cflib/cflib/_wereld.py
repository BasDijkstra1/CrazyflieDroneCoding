"""
Nagebootste wereld voor "Simuleren" in het tabblad Scripts.

Dit is geen echte cflib. Het paneel zet deze map vooraan in het zoekpad van Python, zodat een script
dat `import cflib` doet, deze versie krijgt. De drone vliegt dan in een kamer op het scherm in plaats
van echt. Er zit geen bescherming in: vliegt het script tegen een muur of doos, dan botst de drone.

De kamer, de startplek en de obstakels komen van het paneel (omgevingsvariabele CF_SIM_WORLD).
Elke 0,1 s gaat de toestand als regel "@@SIM {json}" naar de uitvoer; het paneel tekent die en laat
die regels niet in de console zien.
"""

import json
import math
import os
import sys
import threading
import time

HZ = 50                 # stappen per seconde
TAU = 0.25              # s: zo snel volgt de drone een nieuwe snelheid (traagheid)
RADIUS = 0.06           # m: zo groot is de drone (vanaf het midden tot de propellers)
RANGE_MAX = 4.0         # m: verder ziet de Multi-ranger niets
WATCHDOG_HOLD = 0.5     # s zonder commando: stil hangen (zoals de firmware)
WATCHDOG_OFF = 2.0      # s zonder commando: motoren uit en vallen
EMIT_EVERY = 0.1        # s tussen twee toestanden naar het paneel


def _load():
    try:
        w = json.loads(os.environ.get("CF_SIM_WORLD", "{}"))
    except ValueError:
        w = {}
    room = w.get("room") or [4.5, 3.5]
    start = w.get("start") or [0.5, room[1] / 2]
    return {
        "room": [float(room[0]), float(room[1])],
        "ceiling": float(w.get("ceiling", 2.5)),
        "start": [float(start[0]), float(start[1])],
        "start_yaw": float(w.get("start_yaw", 0.0)),
        # obstakels: [x_min, y_min, x_max, y_max] in meter, vanaf de hoek van de kamer
        "boxes": [[float(v) for v in b] for b in w.get("boxes", [])],
    }


class World:
    def __init__(self):
        cfg = _load()
        self.room, self.ceiling, self.boxes = cfg["room"], cfg["ceiling"], cfg["boxes"]
        self.x, self.y = cfg["start"]
        self.start = tuple(cfg["start"])
        self.yaw = cfg["start_yaw"]          # graden, 0 = langs x, linksom positief
        self.start_yaw = self.yaw
        self.z = 0.0
        self.vx = self.vy = self.vz = 0.0    # wereld, m/s
        self.yaw_rate = 0.0
        self.target = None                   # ("vel", vx_w, vy_w, vz, yawrate) of ("pos", x, y, z, yaw) of ("hover", ...)
        self.last_cmd = 0.0
        self.armed = False
        self.crashed = False
        self.motors_on = False
        self.vbat = 4.10
        self.lock = threading.Lock()
        self.warned = set()
        self.trail = []
        self._last_emit = 0.0
        self._running = True
        threading.Thread(target=self._loop, daemon=True).start()

    # -------------------------------------------------------------- commando's

    def note(self, key, text):
        """Een melding één keer laten zien."""
        if key not in self.warned:
            self.warned.add(key)
            print(f"[simulatie] {text}", flush=True)

    def setpoint(self, kind, *values):
        with self.lock:
            self.last_cmd = time.time()
            if self.crashed:
                return
            if kind == "stop":
                self.target = None
                self.motors_on = False
                return
            if not self.armed:
                self.note("arm", "de drone is niet gearmd, de motoren draaien niet. Gebruik eerst "
                                 "scf.cf.platform.send_arming_request(True) en wacht 1 seconde")
                return
            self.motors_on = True
            self.target = (kind,) + values

    def arm(self, on):
        with self.lock:
            self.armed = bool(on) and not self.crashed
            if not on:
                self.motors_on = False
                self.target = None

    # -------------------------------------------------------------- metingen

    def estimate(self):
        """Positie zoals de drone hem zelf ziet: vanaf de startplek, x in de startrichting."""
        a = math.radians(self.start_yaw)
        dx, dy = self.x - self.start[0], self.y - self.start[1]
        return dx * math.cos(a) + dy * math.sin(a), -dx * math.sin(a) + dy * math.cos(a)

    def from_estimate(self, ex, ey):
        a = math.radians(self.start_yaw)
        return (self.start[0] + ex * math.cos(a) - ey * math.sin(a),
                self.start[1] + ex * math.sin(a) + ey * math.cos(a))

    def to_body(self, wx, wy):
        a = math.radians(self.yaw)
        return wx * math.cos(a) + wy * math.sin(a), -wx * math.sin(a) + wy * math.cos(a)

    def to_world(self, bx, by):
        a = math.radians(self.yaw)
        return bx * math.cos(a) - by * math.sin(a), bx * math.sin(a) + by * math.cos(a)

    def ray(self, angle_deg):
        """Afstand vanaf de drone in deze richting (graden t.o.v. de wereld) tot muur of doos."""
        a = math.radians(angle_deg)
        dx, dy = math.cos(a), math.sin(a)
        best = RANGE_MAX + 1
        L, W = self.room
        # muren van de kamer
        for t in ((L - self.x) / dx if dx > 1e-9 else None, -self.x / dx if dx < -1e-9 else None,
                  (W - self.y) / dy if dy > 1e-9 else None, -self.y / dy if dy < -1e-9 else None):
            if t is not None and t >= 0:
                best = min(best, t)
        # dozen (alleen als de drone lager vliegt dan... dozen gaan tot het plafond)
        for x0, y0, x1, y1 in self.boxes:
            for t in self._hit_box(dx, dy, x0, y0, x1, y1):
                best = min(best, t)
        return None if best > RANGE_MAX else best

    def _hit_box(self, dx, dy, x0, y0, x1, y1):
        tmin, tmax = 0.0, 1e9
        for p, d, lo, hi in ((self.x, dx, x0, x1), (self.y, dy, y0, y1)):
            if abs(d) < 1e-9:
                if p < lo or p > hi:
                    return []
            else:
                t1, t2 = (lo - p) / d, (hi - p) / d
                tmin, tmax = max(tmin, min(t1, t2)), min(tmax, max(t1, t2))
        return [tmin] if tmin <= tmax else []

    def ranges(self):
        """Afstanden in meter (None = niets gezien), zoals de Multi-ranger."""
        return {
            "front": self.ray(self.yaw), "left": self.ray(self.yaw + 90),
            "back": self.ray(self.yaw + 180), "right": self.ray(self.yaw - 90),
            "up": (self.ceiling - self.z) if self.ceiling - self.z < RANGE_MAX else None,
        }

    def log_value(self, name):
        r = self.ranges()
        mm = lambda v: 8000 if v is None else int(v * 1000)   # noqa: E731
        bx, by = self.to_body(self.vx, self.vy)
        ex, ey = self.estimate()
        values = {
            "stateEstimate.x": ex, "stateEstimate.y": ey,
            "stateEstimate.z": self.z, "stateEstimate.vx": bx, "stateEstimate.vy": by,
            "stateEstimate.vz": self.vz, "stabilizer.yaw": self.yaw - self.start_yaw,
            "stabilizer.roll": -by * 10, "stabilizer.pitch": bx * 10,
            "stateEstimate.roll": -by * 10, "stateEstimate.pitch": bx * 10, "stateEstimate.yaw": self.yaw - self.start_yaw,
            "range.front": mm(r["front"]), "range.back": mm(r["back"]), "range.left": mm(r["left"]),
            "range.right": mm(r["right"]), "range.up": mm(r["up"]), "range.zrange": int(self.z * 1000),
            "pm.vbat": self.vbat, "pm.batteryLevel": int(max(0, min(100, (self.vbat - 3.3) / 0.9 * 100))),
            "gyro.x": 0.0, "gyro.y": 0.0, "gyro.z": self.yaw_rate, "acc.x": 0.0, "acc.y": 0.0, "acc.z": 1.0,
            "motion.squal": 80, "motion.deltaX": 0, "motion.deltaY": 0,
            "supervisor.info": (2 if self.armed else 1) | (8 if self.motors_on else 0) | (128 if self.crashed else 0),
        }
        if name not in values:
            raise KeyError(f"{name} bestaat niet in de simulatie")
        return values[name]

    # -------------------------------------------------------------- natuurkunde

    def _loop(self):
        dt = 1 / HZ
        while self._running:
            time.sleep(dt)
            with self.lock:
                self._step(dt)
            now = time.time()
            if now - self._last_emit >= EMIT_EVERY:
                self._last_emit = now
                self._emit()

    def _step(self, dt):
        idle = time.time() - self.last_cmd
        if self.motors_on and idle > WATCHDOG_OFF:
            self.note("wd", "al 2 seconden geen commando: de motoren gaan uit (zoals bij de echte drone)")
            self.motors_on = False
            self.target = None
        want = (0.0, 0.0, 0.0, 0.0)
        if self.motors_on and self.target is not None and idle <= WATCHDOG_HOLD:
            kind = self.target[0]
            if kind == "vel":                     # wereldsnelheid
                want = self.target[1:5]
            elif kind == "hover":                 # vx, vy (drone), yawrate, hoogte
                bvx, bvy, yr, z = self.target[1:5]
                wx, wy = self.to_world(bvx, bvy)
                want = (wx, wy, max(-1.0, min(1.0, (z - self.z) * 2.0)), yr)
            elif kind == "pos":                   # x, y, z (vanaf de start), yaw
                tx, ty, tz, tyaw = self.target[1:5]
                gx, gy = self.from_estimate(tx, ty)
                ex, ey = gx - self.x, gy - self.y
                eyaw = (self.start_yaw + tyaw - self.yaw + 180) % 360 - 180
                lim = lambda v, m: max(-m, min(m, v))   # noqa: E731
                want = (lim(ex * 1.5, 1.0), lim(ey * 1.5, 1.0), lim((tz - self.z) * 2.0, 1.0), lim(eyaw * 2, 90))
        if not self.motors_on:
            # vallen of op de grond blijven
            want = (0.0, 0.0, -2.0 if self.z > 0 else 0.0, 0.0)
        k = min(1.0, dt / TAU)
        self.vx += (want[0] - self.vx) * k
        self.vy += (want[1] - self.vy) * k
        self.vz += (want[2] - self.vz) * (1.0 if not self.motors_on else k)
        self.yaw_rate = want[3]
        if self.z <= 0.0 and self.vz < 0:
            self.vz = 0.0
        if self.z <= 0.01:                        # op de grond schuift hij niet
            self.vx *= 0.5
            self.vy *= 0.5
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.z = max(0.0, self.z + self.vz * dt)
        self.yaw = (self.yaw + self.yaw_rate * dt + 180) % 360 - 180
        if self.motors_on:
            self.vbat = max(3.3, self.vbat - 0.0004 * dt * HZ / 10)
        self._check_crash()
        if not self.trail or math.hypot(self.x - self.trail[-1][0], self.y - self.trail[-1][1]) > 0.02:
            self.trail.append((round(self.x, 3), round(self.y, 3)))
            del self.trail[:-600]

    def _check_crash(self):
        if self.crashed or self.z < 0.02:
            return
        L, W = self.room
        what = None
        if self.x < RADIUS or self.y < RADIUS or self.x > L - RADIUS or self.y > W - RADIUS:
            what = "de muur"
        for x0, y0, x1, y1 in self.boxes:
            if x0 - RADIUS < self.x < x1 + RADIUS and y0 - RADIUS < self.y < y1 + RADIUS:
                what = "een obstakel"
        if self.z > self.ceiling - RADIUS:
            what = "het plafond"
        if what:
            self.crashed = True
            self.motors_on = False
            self.armed = False
            self.target = None
            self.vx = self.vy = 0.0
            self.x = min(max(self.x, RADIUS), L - RADIUS)
            self.y = min(max(self.y, RADIUS), W - RADIUS)
            print(f"[simulatie] BOTSING: de drone raakte {what} op x={self.x:.2f} m, y={self.y:.2f} m "
                  f"(hoogte {self.z:.2f} m) en is neergestort", flush=True)

    def _emit(self):
        with self.lock:
            r = self.ranges()
            state = {
                "x": round(self.x, 3), "y": round(self.y, 3), "z": round(self.z, 3), "yaw": round(self.yaw, 1),
                "armed": self.armed, "motors": self.motors_on, "crashed": self.crashed,
                "ranges": {k: (None if v is None else round(v, 3)) for k, v in r.items()},
                "room": self.room, "boxes": self.boxes, "start": self.start,
                "trail": self.trail[-300:],
            }
        sys.stdout.write("@@SIM " + json.dumps(state, separators=(",", ":")) + "\n")
        sys.stdout.flush()


_world = None


def world():
    global _world
    if _world is None:
        _world = World()
    return _world
