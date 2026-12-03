"""Drone A vliegt rechtdoor tot hij een muur ziet, stopt, draait om en vliegt terug.
Bedoeld als begin van zelf obstakels ontwijken. Multi-ranger deck nodig.
Niveau: normaal."""
import time

import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.positioning.motion_commander import MotionCommander

from cflib.utils.multiranger import Multiranger

import cf_script

# ---- Pas dit aan ----
HOOGTE = 0.4      # m
SNELHEID = 0.2    # m/s vooruit
STOP_BIJ = 0.5    # m, zo ver voor de muur stopt hij
MAX_TIJD = 10     # s, ziet hij binnen deze tijd geen muur, dan stopt hij toch
# ---------------------

cf_script.stop_if_sim()
cflib.crtp.init_drivers()
URI = cf_script.uri("A")

with SyncCrazyflie(URI, cf=Crazyflie(rw_cache=cf_script.cache())) as scf:
    print("Armen...")
    scf.cf.platform.send_arming_request(True)
    time.sleep(1.0)
    with MotionCommander(scf, default_height=HOOGTE) as mc, Multiranger(scf) as ranger:
        time.sleep(1)
        print("Vooruit...")
        start = time.time()
        mc.start_forward(SNELHEID)
        while time.time() - start < MAX_TIJD:
            if ranger.front is not None and ranger.front < STOP_BIJ:
                print(f"Muur op {ranger.front:.2f} m")
                break
            time.sleep(0.05)
        gevlogen = time.time() - start
        mc.stop()
        time.sleep(1)
        print("Omdraaien en terug...")
        mc.turn_left(180)
        mc.forward(gevlogen * SNELHEID, velocity=SNELHEID)
        time.sleep(1)
        print("Landen...")
print("Klaar")
