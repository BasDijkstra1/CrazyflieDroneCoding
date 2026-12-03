"""Drone A stijgt op naar 0,4 m, hangt 5 seconden stil en landt weer.
Gebruik de noodstop onder de console als er iets misgaat.
Niveau: makkelijk."""
import time

import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.positioning.motion_commander import MotionCommander

import cf_script

cf_script.stop_if_sim()
cflib.crtp.init_drivers()
URI = cf_script.uri("A")

with SyncCrazyflie(URI, cf=Crazyflie(rw_cache=cf_script.cache())) as scf:
    # De Crazyflie 2.1 Brushless vliegt pas als hij gearmd is
    print("Armen...")
    scf.cf.platform.send_arming_request(True)
    time.sleep(1.0)
    print("Opstijgen...")
    with MotionCommander(scf, default_height=0.4) as mc:
        time.sleep(5)
        print("Landen...")
print("Klaar")
