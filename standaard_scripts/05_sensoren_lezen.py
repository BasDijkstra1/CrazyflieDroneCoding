"""Leest 10 seconden lang de hoogte en de afstanden van de Multi-ranger, zonder te vliegen.
Gebaseerd op het cflib-voorbeeld basiclog_sync.py van Bitcraze.
Beweeg je hand rond de drone en kijk hoe de getallen veranderen.
Niveau: normaal."""
import time

import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.crazyflie.log import LogConfig
from cflib.crazyflie.syncLogger import SyncLogger

import cf_script

# ---- Pas dit aan ----
DUUR = 10          # s, hoe lang hij meet
INTERVAL = 500     # ms tussen twee metingen (minimaal 10)
# ---------------------

cf_script.stop_if_sim()
cflib.crtp.init_drivers()
URI = cf_script.uri("A")


def cm(mm):
    """Multi-ranger geeft millimeters; boven 4 m ziet hij niets."""
    return "  -  " if mm > 4000 else f"{mm / 10:5.1f}"


with SyncCrazyflie(URI, cf=Crazyflie(rw_cache=cf_script.cache())) as scf:
    cfg = LogConfig(name="Sensoren", period_in_ms=INTERVAL)
    for naam in ("front", "back", "left", "right", "up", "zrange"):
        cfg.add_variable(f"range.{naam}", "uint16_t")
    print("afstanden in cm:  voor  achter links rechts boven  hoogte")
    eind = time.time() + DUUR
    with SyncLogger(scf, cfg) as logger:
        for _, data, _ in logger:
            r = {k.split(".")[1]: v for k, v in data.items()}
            print("                ", cm(r["front"]), cm(r["back"]), cm(r["left"]),
                  cm(r["right"]), cm(r["up"]), cm(r["zrange"]))
            if time.time() > eind:
                break
print("Klaar")
