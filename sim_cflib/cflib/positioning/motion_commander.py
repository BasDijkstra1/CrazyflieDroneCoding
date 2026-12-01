"""Nagebootste MotionCommander: zelfde functies als in cflib, maar de drone vliegt in de simulatie."""

import math
import threading
import time



class MotionCommander:
    VELOCITY = 0.2
    RATE = 360.0 / 5

    def __init__(self, crazyflie, default_height=0.3):
        self._cf = crazyflie.cf if hasattr(crazyflie, "cf") else crazyflie
        self.default_height = default_height
        self._is_flying = False
        self._thread = None
        self._vx = self._vy = self._vz = self._yaw_rate = 0.0
        self._z = 0.0
        self._lock = threading.Lock()

    # ---- opstijgen en landen

    def take_off(self, height=None, velocity=VELOCITY):
        if self._is_flying:
            raise Exception("Already flying")
        self._is_flying = True
        self._z = 0.0
        self._thread = _SetPointThread(self)
        self._thread.start()
        height = self.default_height if height is None else height
        self.up(height, velocity)

    def land(self, velocity=VELOCITY):
        if self._is_flying:
            self.down(self._z, velocity)
            self._thread.stop()
            self._thread = None
            self._cf.commander.send_stop_setpoint()
            self._is_flying = False

    def __enter__(self):
        self.take_off()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.land()

    # ---- afstand

    def left(self, distance_m, velocity=VELOCITY):
        self.move_distance(0.0, distance_m, 0.0, velocity)

    def right(self, distance_m, velocity=VELOCITY):
        self.move_distance(0.0, -distance_m, 0.0, velocity)

    def forward(self, distance_m, velocity=VELOCITY):
        self.move_distance(distance_m, 0.0, 0.0, velocity)

    def back(self, distance_m, velocity=VELOCITY):
        self.move_distance(-distance_m, 0.0, 0.0, velocity)

    def up(self, distance_m, velocity=VELOCITY):
        self.move_distance(0.0, 0.0, distance_m, velocity)

    def down(self, distance_m, velocity=VELOCITY):
        self.move_distance(0.0, 0.0, -distance_m, velocity)

    def turn_left(self, angle_degrees, rate=RATE):
        self.start_turn_left(rate)
        time.sleep(abs(angle_degrees) / rate)
        self.stop()

    def turn_right(self, angle_degrees, rate=RATE):
        self.start_turn_right(rate)
        time.sleep(abs(angle_degrees) / rate)
        self.stop()

    def circle_left(self, radius_m, velocity=VELOCITY, angle_degrees=360.0):
        distance = 2 * radius_m * math.pi * angle_degrees / 360.0
        self.start_circle_left(radius_m, velocity)
        time.sleep(distance / velocity)
        self.stop()

    def circle_right(self, radius_m, velocity=VELOCITY, angle_degrees=360.0):
        distance = 2 * radius_m * math.pi * angle_degrees / 360.0
        self.start_circle_right(radius_m, velocity)
        time.sleep(distance / velocity)
        self.stop()

    def move_distance(self, distance_x_m, distance_y_m, distance_z_m, velocity=VELOCITY):
        distance = math.sqrt(distance_x_m ** 2 + distance_y_m ** 2 + distance_z_m ** 2)
        if distance == 0:
            return
        duration = distance / velocity
        self.start_linear_motion(distance_x_m / duration, distance_y_m / duration, distance_z_m / duration)
        time.sleep(duration)
        self.stop()

    # ---- snelheid (blijft doorgaan tot stop())

    def start_left(self, velocity=VELOCITY):
        self.start_linear_motion(0.0, velocity, 0.0)

    def start_right(self, velocity=VELOCITY):
        self.start_linear_motion(0.0, -velocity, 0.0)

    def start_forward(self, velocity=VELOCITY):
        self.start_linear_motion(velocity, 0.0, 0.0)

    def start_back(self, velocity=VELOCITY):
        self.start_linear_motion(-velocity, 0.0, 0.0)

    def start_up(self, velocity=VELOCITY):
        self.start_linear_motion(0.0, 0.0, velocity)

    def start_down(self, velocity=VELOCITY):
        self.start_linear_motion(0.0, 0.0, -velocity)

    def stop(self):
        self._set_vel_setpoint(0.0, 0.0, 0.0, 0.0)

    def start_turn_left(self, rate=RATE):
        self._set_vel_setpoint(0.0, 0.0, 0.0, -rate)

    def start_turn_right(self, rate=RATE):
        self._set_vel_setpoint(0.0, 0.0, 0.0, rate)

    def start_circle_left(self, radius_m, velocity=VELOCITY):
        rate = 360.0 * velocity / (2 * radius_m * math.pi)
        self._set_vel_setpoint(velocity, 0.0, 0.0, -rate)

    def start_circle_right(self, radius_m, velocity=VELOCITY):
        rate = 360.0 * velocity / (2 * radius_m * math.pi)
        self._set_vel_setpoint(velocity, 0.0, 0.0, rate)

    def start_linear_motion(self, velocity_x_m, velocity_y_m, velocity_z_m, rate_yaw=0.0):
        self._set_vel_setpoint(velocity_x_m, velocity_y_m, velocity_z_m, rate_yaw)

    def _set_vel_setpoint(self, vx, vy, vz, rate_yaw):
        if not self._is_flying:
            raise Exception("Can not move on the ground. Take off first!")
        with self._lock:
            self._vx, self._vy, self._vz, self._yaw_rate = vx, vy, vz, rate_yaw


class _SetPointThread(threading.Thread):
    """Stuurt net als cflib 10 keer per seconde een hover-setpoint; de hoogte loopt mee met vz."""

    def __init__(self, mc):
        super().__init__(daemon=True)
        self.mc = mc
        self._halt = threading.Event()

    def stop(self):
        self._halt.set()
        self.join(1.0)

    def run(self):
        last = time.time()
        while not self._halt.is_set():
            now = time.time()
            with self.mc._lock:
                self.mc._z = max(0.0, self.mc._z + self.mc._vz * (now - last))
                vx, vy, yr, z = self.mc._vx, self.mc._vy, self.mc._yaw_rate, self.mc._z
            last = now
            self.mc._cf.commander.send_hover_setpoint(vx, vy, yr, z)
            time.sleep(0.1)
