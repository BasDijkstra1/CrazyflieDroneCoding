"""Nagebootste Crazyflie: commando's gaan naar de simulatie in cflib/_wereld.py."""

import time

from cflib._wereld import world
from cflib.crazyflie.log import Log
from cflib.utils.callbacks import Caller

PARAMS = {
    "stabilizer.estimator": "2", "stabilizer.controller": "1", "kalman.resetEstimation": "0",
    "commander.enHighLevel": "1", "led.bitmask": "0", "sound.effect": "0", "motion.disable": "0",
    "posCtlPid.zVelMax": "1.0", "deck.bcFlow2": "1", "deck.bcMultiranger": "1",
    "health.startPropTest": "0",
}


class Param:
    def __init__(self, cf):
        self.cf = cf
        self.values = dict(PARAMS)
        self.is_updated = True
        self.all_updated = Caller()

    def set_value(self, name, value):
        if name not in self.values:
            raise KeyError(f"Parameter {name} bestaat niet in de simulatie")
        self.values[name] = str(value)

    def get_value(self, name, timeout=60):
        if name not in self.values:
            raise KeyError(f"Parameter {name} bestaat niet in de simulatie")
        return self.values[name]

    def add_update_callback(self, group=None, name=None, cb=None):
        pass

    def request_update_of_all_params(self):
        pass


class Platform:
    def __init__(self, cf):
        self.cf = cf

    def send_arming_request(self, do_arm):
        world().arm(do_arm)

    def send_crash_recovery_request(self):
        w = world()
        with w.lock:
            w.crashed = False

    def get_protocol_version(self):
        return 12


class Supervisor(Platform):
    pass


class Commander:
    def __init__(self, cf):
        self.cf = cf

    def send_setpoint(self, roll, pitch, yawrate, thrust):
        if thrust <= 0:
            world().setpoint("stop")
        else:
            world().note("rpyt", "send_setpoint (roll, pitch, thrust) wordt in de simulatie als stil hangen "
                                 "nagebootst")
            world().setpoint("hover", 0.0, 0.0, -yawrate, max(world().z, 0.3))

    def send_stop_setpoint(self):
        world().setpoint("stop")

    def send_notify_setpoint_stop(self, remain_valid_milliseconds=0):
        pass

    def send_velocity_world_setpoint(self, vx, vy, vz, yawrate):
        # yawrate in graden per seconde, met de klok mee positief (zoals cflib)
        world().setpoint("vel", vx, vy, vz, -yawrate)

    def send_hover_setpoint(self, vx, vy, yawrate, zdistance):
        world().setpoint("hover", vx, vy, -yawrate, zdistance)

    def send_zdistance_setpoint(self, roll, pitch, yawrate, zdistance):
        world().setpoint("hover", 0.0, 0.0, -yawrate, zdistance)

    def send_position_setpoint(self, x, y, z, yaw):
        world().setpoint("pos", x, y, z, yaw)


class HighLevelCommander:
    """Eenvoudige nabootsing: takeoff, land en go_to via positie-setpoints."""

    def __init__(self, cf):
        self.cf = cf
        self._target = None

    def _fly_to(self, x, y, z, yaw, duration):
        w = world()
        (x0, y0), z0 = w.estimate(), w.z
        steps = max(1, int(duration * 20))
        for i in range(1, steps + 1):
            f = i / steps
            w.setpoint("pos", x0 + (x - x0) * f, y0 + (y - y0) * f, z0 + (z - z0) * f, yaw)
            time.sleep(duration / steps)
        self._target = (x, y, z, yaw)

    def takeoff(self, absolute_height_m, duration_s, group_mask=0, yaw=None):
        ex, ey = world().estimate()
        self._fly_to(ex, ey, absolute_height_m, yaw or 0.0, duration_s)

    def land(self, absolute_height_m, duration_s, group_mask=0, yaw=None):
        ex, ey = world().estimate()
        self._fly_to(ex, ey, absolute_height_m, yaw or 0.0, duration_s)
        world().setpoint("stop")

    def go_to(self, x, y, z, yaw, duration_s, relative=False, linear=False, group_mask=0):
        w = world()
        if relative:
            ex, ey = w.estimate()
            x, y, z = ex + x, ey + y, w.z + z
        self._fly_to(x, y, z, yaw, duration_s)

    def stop(self, group_mask=0):
        world().setpoint("stop")


class Crazyflie:
    def __init__(self, link=None, ro_cache=None, rw_cache=None):
        self.link_uri = ""
        self.param = Param(self)
        self.platform = Platform(self)
        self.supervisor = Supervisor(self)
        self.commander = Commander(self)
        self.high_level_commander = HighLevelCommander(self)
        self.log = Log(self)
        self.connected = Caller()
        self.fully_connected = Caller()
        self.disconnected = Caller()
        self.connection_failed = Caller()
        self.connection_lost = Caller()
        self.link_established = Caller()
        self.connection_requested = Caller()
        self.param_updated = Caller()

    def open_link(self, link_uri):
        self.link_uri = link_uri
        world()                       # de simulatie start bij het verbinden
        self.connected.call(link_uri)
        self.fully_connected.call(link_uri)

    def close_link(self):
        self.log.reset()
        self.disconnected.call(self.link_uri)

    def is_connected(self):
        return bool(self.link_uri)
