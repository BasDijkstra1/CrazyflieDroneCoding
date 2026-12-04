"""Drone A vliegt een vierkant en landt weer op de startplek.
Gebaseerd op het cflib-voorbeeld motion_commander_demo.py van Bitcraze.
Zorg voor minstens 2 x 2 meter vrije ruimte. Noodstop staat onder de console.
Niveau: normaal."""
import time

import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.positioning.motion_commander import MotionCommander

import cf_script

# ---- Pas dit aan ----
HOOGTE = 0.4      # m, hoe hoog hij vliegt (het paneel staat maximaal 1,2 m toe)
ZIJDE = 0.5       # m, lengte van één kant van het vierkant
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
        print("Vooruit"); mc.forward(ZIJDE, velocity=SNELHEID)
        print("Links"); mc.left(ZIJDE, velocity=SNELHEID)
        print("Achteruit"); mc.back(ZIJDE, velocity=SNELHEID)
        print("Rechts"); mc.right(ZIJDE, velocity=SNELHEID)
        time.sleep(1)
        print("Landen...")
print("Klaar")
