"""Drone A vliegt in een zigzag vooruit: steeds een stukje vooruit en dan schuin opzij.
Zorg voor een vrije strook van 2 meter lang en 1 meter breed. Noodstop staat onder de console.
Niveau: normaal."""
import time

import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.positioning.motion_commander import MotionCommander

import cf_script

# ---- Pas dit aan ----
HOOGTE = 0.4      # m
STAP = 0.3        # m, vooruit per hoek
OPZIJ = 0.3       # m, opzij per hoek
HOEKEN = 3        # aantal keer heen en weer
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
        for i in range(HOEKEN):
            print(f"Hoek {i + 1}: links")
            mc.forward(STAP, velocity=SNELHEID); mc.left(OPZIJ, velocity=SNELHEID)
            print(f"Hoek {i + 1}: rechts")
            mc.forward(STAP, velocity=SNELHEID); mc.right(OPZIJ, velocity=SNELHEID)
        time.sleep(1)
        print("Landen...")
print("Klaar")
