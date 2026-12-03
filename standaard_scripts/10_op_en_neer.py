"""Drone A stijgt, zakt weer en stijgt nog een keer, zoals een lift.
Zorg voor minstens 1 x 1 meter vrije ruimte. Noodstop staat onder de console.
Niveau: makkelijk."""
import time

import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.positioning.motion_commander import MotionCommander

import cf_script

# ---- Pas dit aan ----
HOOGTE = 0.4      # m, starthoogte
STAP = 0.3        # m, hoeveel hij omhoog en omlaag gaat (hoogte plus stap blijft onder 1,2 m)
SNELHEID = 0.2    # m/s, rustig houden: 0.1 tot 0.3
HERHALINGEN = 2   # hoe vaak hij op en neer gaat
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
        for keer in range(HERHALINGEN):
            print(f"Omhoog ({keer + 1})"); mc.up(STAP, velocity=SNELHEID)
            print("Omlaag"); mc.down(STAP, velocity=SNELHEID)
        time.sleep(1)
        print("Landen...")
print("Klaar")
