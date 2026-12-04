"""Drone A vliegt vooruit en weer terug naar de startplek.
Zorg voor minstens 1,5 meter vrije ruimte voor de drone. Noodstop staat onder de console.
Niveau: makkelijk."""
import time

import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.positioning.motion_commander import MotionCommander

import cf_script

# ---- Pas dit aan ----
HOOGTE = 0.4      # m
AFSTAND = 0.6     # m, hoe ver hij vooruit gaat
SNELHEID = 0.2    # m/s, rustig houden: 0.1 tot 0.3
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
        print("Vooruit"); mc.forward(AFSTAND, velocity=SNELHEID)
        time.sleep(1)
        print("Terug"); mc.back(AFSTAND, velocity=SNELHEID)
        time.sleep(1)
        print("Landen...")
print("Klaar")
