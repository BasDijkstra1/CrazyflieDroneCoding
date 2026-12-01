"""Nagebootste PositionHlCommander: vliegen naar posities (in meter vanaf de startplek)."""

import math
import time



class PositionHlCommander:
    CONTROLLER_PID = 1
    CONTROLLER_MELLINGER = 2
    DEFAULT = None

    def __init__(self, crazyflie, x=0.0, y=0.0, z=0.0, default_velocity=0.5, default_height=0.5,
                 controller=None, default_landing_height=0.0):
        self._cf = crazyflie.cf if hasattr(crazyflie, "cf") else crazyflie
        self._x, self._y, self._z = x, y, z
        self._velocity = default_velocity
        self._height = default_height
        self._landing = default_landing_height
        self._is_flying = False

    def take_off(self, height=None, velocity=None):
        if self._is_flying:
            raise Exception("Already flying")
        self._is_flying = True
        self.go_to(self._x, self._y, self._height if height is None else height, velocity)

    def land(self, velocity=None):
        if self._is_flying:
            self.go_to(self._x, self._y, self._landing, velocity)
            self._cf.commander.send_stop_setpoint()
            self._is_flying = False

    def __enter__(self):
        self.take_off()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.land()

    def go_to(self, x, y, z=None, velocity=None):
        z = self._z if z is None else z
        v = velocity or self._velocity
        d = math.sqrt((x - self._x) ** 2 + (y - self._y) ** 2 + (z - self._z) ** 2)
        steps = max(1, int(d / v * 20))
        for i in range(1, steps + 1):
            f = i / steps
            self._cf.commander.send_position_setpoint(self._x + (x - self._x) * f, self._y + (y - self._y) * f,
                                                      self._z + (z - self._z) * f, 0.0)
            time.sleep(d / v / steps if d else 0.05)
        self._x, self._y, self._z = x, y, z
        for _ in range(5):                      # even laten bijkomen op de plek
            self._cf.commander.send_position_setpoint(x, y, z, 0.0)
            time.sleep(0.1)

    def move_distance(self, dx, dy, dz, velocity=None):
        self.go_to(self._x + dx, self._y + dy, self._z + dz, velocity)

    def forward(self, d, velocity=None):
        self.move_distance(d, 0, 0, velocity)

    def back(self, d, velocity=None):
        self.move_distance(-d, 0, 0, velocity)

    def left(self, d, velocity=None):
        self.move_distance(0, d, 0, velocity)

    def right(self, d, velocity=None):
        self.move_distance(0, -d, 0, velocity)

    def up(self, d, velocity=None):
        self.move_distance(0, 0, d, velocity)

    def down(self, d, velocity=None):
        self.move_distance(0, 0, -d, velocity)

    def get_position(self):
        return self._x, self._y, self._z
