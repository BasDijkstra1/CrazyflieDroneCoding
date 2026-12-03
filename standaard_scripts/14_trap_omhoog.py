"""Drone A klimt in stapjes omhoog, wacht na elke trede en komt in een keer weer naar beneden.
Blijf onder 1,2 m: dat is de grens van het paneel. Noodstop staat onder de console.
Niveau: normaal."""
import time

import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.positioning.motion_commander import MotionCommander

import cf_script

# ---- Pas dit aan ----
HOOGTE = 0.3      # m, begin
TREDEN = 3        # aantal treden
TREDE = 0.2       # m per trede (HOOGTE + TREDEN x TREDE moet onder 1,2 m blijven)
SNELHEID = 0.2    # m/s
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
        for t in range(1, TREDEN + 1):
            print(f"Trede {t}: {HOOGTE + t * TREDE:.1f} m")
            mc.up(TREDE, velocity=SNELHEID)
            time.sleep(1)
        time.sleep(1)
        print("Landen...")
print("Klaar")
