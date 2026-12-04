"""
Nep-Crazyflie: python start_interface.py --sim  of  python main.py --sim

Bootst de onderdelen na die DroneLink gebruikt: commander, param en logging.
Vliegt in de nepkamer uit sim_world.py (de kamer uit de instellingen + een doos).
"""

import math
import random
import threading
import time
from types import SimpleNamespace

import config

from drivers.sim_world import inside_obstacle, ray_distance

G = 9.81
AUTO_ARM = False  # zoals jouw drone: eerst armen, anders draaien de motoren niet
OUTAGE = 4.0  # s, zo lang valt de radio weg bij "Uitval testen"
BODIES = []   # alle vliegende nepdrones, voor de bovensensor
_BY_NAME = {}  # nepdrones blijven bestaan bij opnieuw verbinden


class SimCommander:
    def __init__(self, body):
        self.b = body

    def send_hover_setpoint(self, vx, vy, yawrate, z):
        if self.b.failed:
            return  # verbinding weg: commando komt nooit aan
        if not self.b.can_fly():
            return  # supervisor houdt de motoren uit, net als echt
        with self.b.lock:
            # Net als de echte Crazyflie: positieve yawrate = met de klok mee.
            self.b.cmd = (vx, vy, -yawrate, z)
            self.b.cmd_time = time.time()
            self.b.active = True

    def send_stop_setpoint(self):
        with self.b.lock:
            if self.b.active:
                self.b.armed = AUTO_ARM   # na de landing moet je opnieuw armen
            self.b.active = False

    def send_notify_setpoint_stop(self, *args):
        pass


class SimPlatform:
    def __init__(self, body):
        self.b = body

    def send_arming_request(self, do_arm):
        b = self.b
        if do_arm and not b.locked and not b.crashed and abs(b.roll) < 30 and abs(b.pitch) < 30:
            b.armed = True
        elif not do_arm:
            b.armed = False

    def send_crash_recovery_request(self):
        self.b.crashed = False


ALL_DECKS = ["bcFlow2", "bcFlow", "bcMultiranger", "bcZRanger2", "bcBuzzer", "bcLedRing",
             "bcAI", "bcUSD", "bcLighthouse4", "bcLoco", "bcActiveMarker", "bcCPPM"]


def sim_decks(name, uri):
    """Welke decks een nepdrone heeft. De nieuwe drone heeft geen Flow deck."""
    if uri == EXTRA_URI:
        return {"bcAI", "bcBuzzer", "bcLedRing", "bcUSD"}
    extra = {"A": {"bcBuzzer"}, "B": {"bcLedRing"}}.get(name, set())
    return {"bcFlow2", "bcMultiranger"} | extra


class SimParam:
    def __init__(self, body):
        self.b = body
        decks = sim_decks(body.name, body.cfg.get("uri"))
        self.values = {f"deck.{d}": "1" if d in decks else "0" for d in ALL_DECKS}
        self.values.update({
            "sound.effect": "0", "sound.freq": "4000", "sound.neffect": "14",
            "ring.effect": "6", "ring.solidRed": "20", "ring.solidGreen": "20",
            "ring.solidBlue": "20", "ring.headlightEnable": "0", "ring.neffect": "19",
            "usd.canLog": "1", "usd.logging": "0",
            "activeMarker.mode": "3", "activeMarker.front": "1",
        })
        self.values.update({
            "led.bitmask": "0",
            "health.startPropTest": "0", "kalman.resetEstimation": "0",
            "stabilizer.estimator": "2", "stabilizer.controller": "1",
            "commander.enHighLevel": "0", "motion.disable": "0", "posCtlPid.zVelMax": "1.0",
            "motorPowerSet.enable": "0", "motorPowerSet.m1": "0", "motorPowerSet.m2": "0",
            "motorPowerSet.m3": "0", "motorPowerSet.m4": "0",
        })
        self.history = []   # (naam, waarde) van alles wat gezet is, voor de tests

    @property
    def toc(self):
        groups = {}
        for full in self.values:
            g, n = full.split(".", 1)
            groups.setdefault(g, {})[n] = None
        return type("Toc", (), {"toc": groups})()

    def set_value(self, name, value):
        if name not in self.values:
            raise KeyError(f"{name} bestaat niet")
        self.values[name] = str(value)
        self.history.append((name, str(value)))
        if name == "kalman.resetEstimation" and str(value) == "1":
            self.b.reset_estimate()
        if name == "health.startPropTest" and str(value) == "1":
            self.b.prop_test_until = time.time() + 2.0

    def get_value(self, name):
        if name not in self.values:
            raise KeyError(f"{name} bestaat niet")
        return self.values[name]


class SimBody:
    def __init__(self, name, cfg, on_data):
        self.name = name
        self.cfg = cfg
        self.on_data = on_data
        self.lock = threading.Lock()
        self.x, self.y = cfg["start"]
        self.yaw = cfg["start_yaw"]
        self.z = 0.0
        self.vx = self.vy = 0.0
        self.roll = self.pitch = 0.0
        self.origin = (self.x, self.y, self.yaw)
        self.drift = [0.0, 0.0]
        self.vbat = 4.15
        self.cmd = (0.0, 0.0, 0.0, 0.0)
        self.cmd_time = 0.0
        self.active = False
        self.prop_test_until = 0.0
        self.failed = False
        self.failed_until = 0.0
        self.armed = AUTO_ARM
        self.override = {}   # voor tests: bijv. {"range.front": 150, "range.zrange": 300}
        self.timed = {}      # storing die vanzelf weer weggaat: {sensor: (waarde, tot)}
        self.dead_motor = None   # storing "motor kapot": deze motor (0-3) krijgt geen vermogen
        self.locked = False
        self.crashed = False
        self.gyro = [0.0, 0.0, 0.0]
        self.acc = [0.0, 0.0, 1.0]
        self._running = False

    def reset_estimate(self):
        with self.lock:
            if self.z < 0.02:
                # Op de grond: doen alsof iemand hem terugzet op de startplek.
                self.x, self.y = self.cfg["start"]
                self.yaw = self.cfg["start_yaw"]
            self.origin = (self.x, self.y, self.yaw)
            self.drift = [0.0, 0.0]

    def start(self):
        if self._running:
            return
        self._running = True
        BODIES.append(self)
        threading.Thread(target=self._loop, daemon=True).start()

    def stop(self):
        self._running = False
        if self in BODIES:
            BODIES.remove(self)

    def fail(self, seconds=OUTAGE):
        """Verbinding valt een tijdje weg: geen data meer, motoren stoppen."""
        with self.lock:
            self.active = False
            self.failed = True
            self.failed_until = time.time() + seconds

    def _loop(self):
        dt = 0.02
        tick = 0
        while self._running:
            self._step(dt)
            tick += 1
            if tick % 2 == 0 and not self.failed:
                self.on_data(self._sample())
            time.sleep(dt)

    def _step(self, dt):
        with self.lock:
            if self.active and time.time() - self.cmd_time > 2.0:
                self.active = False
            a = math.radians(self.yaw)
            if self.active:
                bvx, bvy, yawrate, tz = self.cmd
                tvx = bvx * math.cos(a) - bvy * math.sin(a)
                tvy = bvx * math.sin(a) + bvy * math.cos(a)
                k = min(1.0, dt * 4)
                ax, ay = (tvx - self.vx) * k / dt, (tvy - self.vy) * k / dt
                self.vx += ax * dt
                self.vy += ay * dt
                # De firmware houdt de hoogte boven wat eronder ligt: komt er iets onder, dan stijgt hij mee
                # Net als de firmware niet sneller dan posCtlPid.zVelMax omhoog of omlaag
                vmax = float(self.param.values.get("posCtlPid.zVelMax", "1.0")) * dt
                self.z += max(-vmax, min(vmax, (tz + self._under() - self.z) * min(1.0, dt * 3)))
                self.yaw += yawrate * dt
            else:
                ax, ay = -self.vx * 5, -self.vy * 5
                self.vx *= 0.8
                self.vy *= 0.8
                self.z = max(0.0, self.z - 1.5 * dt)
            if self.z < 0.01:
                self.vx = self.vy = 0.0

            # Niet door muren of de doos heen: daar stopt de drone.
            x0, y0, x1, y1 = config.ROOM
            nx = min(max(self.x + self.vx * dt, x0 + 0.05), x1 - 0.05)
            ny = min(max(self.y + self.vy * dt, y0 + 0.05), y1 - 0.05)
            if inside_obstacle(nx, ny):
                self.vx = self.vy = 0.0
            else:
                self.x, self.y = nx, ny

            # Houding volgt uit de versnelling, in het assenstelsel van de drone.
            fwd = ax * math.cos(a) + ay * math.sin(a)
            side = -ax * math.sin(a) + ay * math.cos(a)
            flying = self.z > 0.02
            noise = 0.6 if flying else 0.0
            new_pitch = math.degrees(math.atan2(fwd, G)) + random.gauss(0, noise)
            new_roll = -math.degrees(math.atan2(side, G)) + random.gauss(0, noise)
            self.gyro = [(new_roll - self.roll) / dt * 0.2, (new_pitch - self.pitch) / dt * 0.2,
                         (yawrate if self.active else 0.0) + random.gauss(0, noise)]
            self.roll += (new_roll - self.roll) * 0.2
            self.pitch += (new_pitch - self.pitch) * 0.2
            self.acc = [fwd / G + random.gauss(0, 0.01), side / G + random.gauss(0, 0.01),
                        1.0 + random.gauss(0, 0.01 if flying else 0.002)]

            speed = math.hypot(self.vx, self.vy)
            self.drift[0] += random.gauss(0, 0.004) * speed
            self.drift[1] += random.gauss(0, 0.004) * speed
            if flying:
                self.vbat -= 0.0025 * dt

    def _under(self):
        """
        Hoe hoog het ding is dat nu onder de drone ligt (storing "hand eronder"), in meter. Net als een
        echte hand komt het er in HAND_RAMP seconden onder en gaat het er net zo weer onder vandaan.
        """
        v = self.timed.get("under")
        if not v:
            return 0.0
        height, until = v
        now = time.time()
        start = until - FAULT_TIME
        if now >= until:
            return 0.0
        part = min(1.0, (now - start) / HAND_RAMP, (until - now) / HAND_RAMP)
        return height * max(0.0, part)

    def can_fly(self):
        return self.armed and not self.locked and not self.crashed

    def supervisor_info(self):
        # Zoals de echte firmware: na het armen staat 'kan gearmd worden' uit.
        bits = [not self.locked and not self.armed, self.armed, AUTO_ARM, self.can_fly(),
                self.active and self.z > 0.05, False, self.locked, self.crashed]
        return sum(1 << i for i, on in enumerate(bits) if on)

    def _motor_values(self):
        now = time.time()
        p = self.param.values
        values = self._motor_values_raw(now, p)
        if self.dead_motor is not None:
            values[self.dead_motor] = 0
        return values

    def _motor_values_raw(self, now, p):
        if p["motorPowerSet.enable"] == "1" and not self.active:
            return [int(float(p[f"motorPowerSet.m{i}"])) for i in range(1, 5)]
        if now < self.prop_test_until:
            i = int((self.prop_test_until - now) * 2) % 4
            return [20000 if n == i else 0 for n in range(4)]
        if self.active:
            base = 34000 + abs(self.pitch) * 400 + abs(self.roll) * 400
            return [int(base + random.gauss(0, 600)) for _ in range(4)]
        return [0, 0, 0, 0]

    def _up_distance(self):
        for other in BODIES:
            if other is not self and other.z > self.z + 0.05:
                if math.hypot(other.x - self.x, other.y - self.y) < 0.12:
                    return int((other.z - self.z - 0.03) * 1000)
        return 8000

    def _sample(self):
        with self.lock:
            ox, oy, oyaw = self.origin
            a = math.radians(-oyaw)
            dx, dy = self.x - ox, self.y - oy
            lx = math.cos(a) * dx - math.sin(a) * dy + self.drift[0]
            ly = math.sin(a) * dx + math.cos(a) * dy + self.drift[1]
            data = {
                "stateEstimate.x": lx, "stateEstimate.y": ly, "stateEstimate.z": self.z,
                "stabilizer.roll": self.roll, "stabilizer.pitch": self.pitch,
                "stabilizer.yaw": self.yaw - oyaw,
                "gyro.x": self.gyro[0],
                "gyro.y": self.gyro[1],
                "gyro.z": self.gyro[2],
                "acc.x": self.acc[0],
                "acc.y": self.acc[1],
                "acc.z": self.acc[2],
                "pm.vbat": self.vbat + random.gauss(0, 0.005),
                "supervisor.info": self.supervisor_info(),
                "range.zrange": int(max(self.z, 0.005) * 1000),
                "range.up": self._up_distance(),
            }
            x, y, yaw = self.x, self.y, self.yaw
        for sensor, offset in (("front", 0), ("left", 90), ("back", 180), ("right", -90)):
            d = ray_distance(x, y, yaw + offset)
            data[f"range.{sensor}"] = 8000 if d is None else int((d + random.gauss(0, 0.005)) * 1000)
        for i, m in enumerate(self._motor_values(), start=1):
            data[f"motor.m{i}"] = m
        data["motion.squal"] = 80 if self.z < 2 else 0
        data.update(self.override)
        now = time.time()
        for key, (value, until) in list(self.timed.items()):
            if now > until:
                self.timed.pop(key, None)
            elif key == "under":       # iets onder de drone: de hoogtemeter ziet het dichterbij
                data["range.zrange"] = max(5, data["range.zrange"] - int(self._under() * 1000))
            else:
                data[key] = value
        return data


class SimSyncCrazyflie:
    """Zelfde vorm als cflib's SyncCrazyflie, voor zover DroneLink die gebruikt."""

    def __init__(self, body):
        self.body = body
        self.cf = SimpleNamespace(
            commander=SimCommander(body),
            platform=SimPlatform(body),
            param=body.param,
            link_uri=f"sim://{body.name}",
        )

    def close_link(self):
        self.body.stop()
        _BY_NAME.pop(self.body.name, None)


EXTRA_URI = "radio://0/80/2M/E7E7E7E7E7"  # nepdrone die nog niet in de instellingen staat


def scan(addresses, known_uris=(), thorough=False, progress=lambda text: None):
    """Alle nepdrones uit de instellingen, plus één nieuwe om Toevoegen te kunnen testen."""
    time.sleep(2.5 if thorough else 1.0)
    found = [config.DRONES[n]["uri"] for n in config.DRONES]
    if EXTRA_URI not in found:
        found.append(EXTRA_URI)
    return found


def open_link(name, cfg, on_data, on_lost, on_quality, warn):
    time.sleep(0.6)  # verbinden duurt even, net als echt
    body = _BY_NAME.get(name)
    if body is not None and time.time() < body.failed_until:
        raise RuntimeError("Too many packets lost")
    if body is None:
        body = SimBody(name, cfg, on_data)
        body.param = SimParam(body)
        _BY_NAME[name] = body
    with body.lock:
        body.failed = False
        body.on_data = on_data
    body.start()
    on_quality(100.0)
    return SimSyncCrazyflie(body)


# ---------------------------------------------------------------- storingen nadoen (alleen simulatie)

FAULT_TIME = 5.0   # s: zo lang duurt een tijdelijke storing (obstakel, hand eronder)
HAND_RAMP = 0.6    # s: zo lang doet de hand erover om onder de drone te komen (0,25 m in 0,6 s = 0,4 m/s)

FAULTS = {
    # naam: tekst in het logboek
    "link": "verbinding valt weg",
    "battery": "accu bijna leeg",
    "floor": "Flow deck ziet de vloer slecht",
    "front": "obstakel vlak voor de drone (5 s)",
    "under": "hand onder de drone (5 s)",
    "crash": "drone gecrasht of omgevallen",
    "motor": "motor 2 krijgt geen vermogen",
    "reset": "alle storingen weg",
}


def apply_fault(body, kind):
    """Doet een storing na op een nepdrone, zodat je de melding van het paneel kunt zien."""
    now = time.time()
    with body.lock:
        if kind == "battery":
            body.vbat = config.BATTERY_MIN - 0.08
        elif kind == "floor":
            body.override["motion.squal"] = 5
        elif kind == "front":
            body.timed["range.front"] = (180, now + FAULT_TIME)
        elif kind == "under":
            # een hand tot ongeveer 15 cm onder de drone (hooguit 25 cm hoog)
            body.timed["under"] = (max(0.05, min(0.25, body.z - 0.15)), now + FAULT_TIME)
        elif kind == "crash":
            body.crashed = True
            body.armed = False
            body.active = False
        elif kind == "motor":
            body.dead_motor = 1
        elif kind == "reset":
            body.override.pop("motion.squal", None)
            body.timed.clear()
            body.dead_motor = None
            body.crashed = False
            body.vbat = 4.15
        else:
            raise ValueError(f"onbekende storing {kind}")
