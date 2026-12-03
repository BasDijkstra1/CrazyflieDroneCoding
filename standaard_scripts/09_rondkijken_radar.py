"""Level 6: rondkijken. Drone A draait langzaam één rondje op de plek en meet aan alle vier de kanten
hoe ver de muren zijn. De metingen komen in een CSV-bestand in de map met eigen scripts, zodat je er een kaart
van kunt maken (bijvoorbeeld in een spreadsheet of met matplotlib). Multi-ranger nodig.
Niveau: expert."""
import csv
import math
import os
import time

import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.positioning.motion_commander import MotionCommander
from cflib.utils.multiranger import Multiranger

import cf_script

# ---- Pas dit aan ----
HOOGTE = 0.4          # m
DRAAISNELHEID = 30    # graden per seconde (één rondje duurt dan 12 s)
BESTAND = "radar.csv"
# ---------------------

cf_script.stop_if_sim()
cflib.crtp.init_drivers()
URI = cf_script.uri("A")
HOEK = {"voor": 0, "links": 90, "achter": 180, "rechts": 270}

pad = os.path.abspath(BESTAND)     # in de map met eigen scripts
punten = []
with SyncCrazyflie(URI, cf=Crazyflie(rw_cache=cf_script.cache())) as scf:
    print("Armen...")
    scf.cf.platform.send_arming_request(True)
    time.sleep(1.0)
    with MotionCommander(scf, default_height=HOOGTE) as mc, Multiranger(scf) as ranger:
        time.sleep(1)
        print("Rondkijken...")
        duur = 360 / DRAAISNELHEID
        start = time.time()
        mc.start_turn_left(DRAAISNELHEID)
        while time.time() - start < duur:
            gedraaid = (time.time() - start) * DRAAISNELHEID
            for kant, afstand in (("voor", ranger.front), ("links", ranger.left),
                                  ("achter", ranger.back), ("rechts", ranger.right)):
                if afstand is not None:
                    hoek = (gedraaid + HOEK[kant]) % 360
                    x = afstand * math.cos(math.radians(hoek))
                    y = afstand * math.sin(math.radians(hoek))
                    punten.append((round(hoek, 1), kant, round(afstand, 3), round(x, 3), round(y, 3)))
            time.sleep(0.1)
        mc.stop()
        time.sleep(1)
        print("Landen...")

with open(pad, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["hoek_graden", "sensor", "afstand_m", "x_m", "y_m"])
    w.writerows(punten)
print(f"{len(punten)} metingen opgeslagen in {pad}")
print("Klaar")
