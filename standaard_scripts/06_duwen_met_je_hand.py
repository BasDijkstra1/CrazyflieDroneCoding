"""Drone A blijft hangen en schuift weg van alles wat te dichtbij komt, zoals je hand.
Houd je hand boven de drone om hem te laten landen.
Gebaseerd op het cflib-voorbeeld multiranger_push.py van Bitcraze. Multi-ranger deck nodig.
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
AFSTAND = 0.3     # m, dichterbij dan dit gaat hij wegschuiven
SNELHEID = 0.3    # m/s waarmee hij wegschuift
LAND_HAND = 0.2   # m, hand dichter dan dit boven de drone: landen
MAX_TIJD = 60     # s, daarna landt hij vanzelf
# ---------------------

cf_script.stop_if_sim()
cflib.crtp.init_drivers()
URI = cf_script.uri("A")


def dichtbij(afstand):
    return afstand is not None and afstand < AFSTAND


with SyncCrazyflie(URI, cf=Crazyflie(rw_cache=cf_script.cache())) as scf:
    print("Armen...")
    scf.cf.platform.send_arming_request(True)
    time.sleep(1.0)
    with MotionCommander(scf, default_height=HOOGTE) as mc, Multiranger(scf) as ranger:
        print("Duw maar. Hand boven de drone = landen.")
        eind = time.time() + MAX_TIJD
        while time.time() < eind:
            if ranger.up is not None and ranger.up < LAND_HAND:
                print("Hand boven de drone")
                break
            vx = vy = 0.0
            if dichtbij(ranger.front):
                vx -= SNELHEID
            if dichtbij(ranger.back):
                vx += SNELHEID
            if dichtbij(ranger.left):
                vy -= SNELHEID
            if dichtbij(ranger.right):
                vy += SNELHEID
            mc.start_linear_motion(vx, vy, 0)
            time.sleep(0.1)
        print("Landen...")
print("Klaar")
