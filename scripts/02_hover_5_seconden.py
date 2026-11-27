"""Drone A stijgt op naar 0,4 m, hangt 5 seconden stil en landt weer.
Gebruik de noodstop onder de console als er iets misgaat."""
import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.positioning.motion_commander import MotionCommander

import cf_script

cf_script.stop_if_sim()
cflib.crtp.init_drivers()
URI = cf_script.uri("A")

with SyncCrazyflie(URI, cf=Crazyflie(rw_cache="./cache")) as scf:
    print("Opstijgen...")
    with MotionCommander(scf, default_height=0.4) as mc:
        import time
        time.sleep(5)
        print("Landen...")
print("Klaar")
