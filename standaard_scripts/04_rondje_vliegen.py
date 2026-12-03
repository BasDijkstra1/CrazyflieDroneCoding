"""Drone A vliegt een cirkel naar links en daarna een halve slag draaien op de plek.
Gebaseerd op het cflib-voorbeeld motion_commander_demo.py van Bitcraze.
Zorg voor genoeg vrije ruimte rond de drone. Noodstop staat onder de console.
Niveau: normaal."""
import time

import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.positioning.motion_commander import MotionCommander

import cf_script

# ---- Pas dit aan ----
HOOGTE = 0.4      # m
STRAAL = 0.4      # m, straal van de cirkel
SNELHEID = 0.2    # m/s langs de cirkel
DRAAIEN = 180     # graden draaien op de plek na het rondje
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
        print("Rondje...")
        mc.circle_left(STRAAL, velocity=SNELHEID)
        print(f"{DRAAIEN} graden draaien...")
        mc.turn_left(DRAAIEN)
        time.sleep(1)
        print("Landen...")
print("Klaar")
