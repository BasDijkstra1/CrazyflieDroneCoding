"""Drone A draait op de plek: eerst een kwartslag naar links, dan twee naar rechts en weer terug.
Hij blijft op dezelfde plek hangen. Noodstop staat onder de console.
Niveau: makkelijk."""
import time

import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.positioning.motion_commander import MotionCommander

import cf_script

# ---- Pas dit aan ----
HOOGTE = 0.4      # m
HOEK = 90         # graden per draai
# ---------------------

cf_script.stop_if_sim()
cflib.crtp.init_drivers()
URI = cf_script.uri("A")

with SyncCrazyflie(URI, cf=Crazyflie(rw_cache=cf_script.cache())) as scf:
    print("Armen...")
    scf.cf.platform.send_arming_request(True)
    time.sleep(1.0)
    with MotionCommander(scf, default_height=HOOGTE) as mc:
        time.sleep(1)
        print("Links"); mc.turn_left(HOEK)
        time.sleep(1)
        print("Rechts"); mc.turn_right(2 * HOEK)
        time.sleep(1)
        print("Weer recht"); mc.turn_left(HOEK)
        time.sleep(1)
        print("Landen...")
print("Klaar")
