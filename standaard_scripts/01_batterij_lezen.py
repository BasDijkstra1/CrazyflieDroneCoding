"""Verbindt met drone A, leest de accuspanning en de aangesloten decks."""
import time

import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.crazyflie.log import LogConfig
from cflib.crazyflie.syncLogger import SyncLogger

import cf_script

cf_script.stop_if_sim()
cflib.crtp.init_drivers()
URI = cf_script.uri("A")
print("Verbinden met", URI)

with SyncCrazyflie(URI, cf=Crazyflie(rw_cache="./cache")) as scf:
    cfg = LogConfig(name="Batterij", period_in_ms=200)
    cfg.add_variable("pm.vbat", "float")
    with SyncLogger(scf, cfg) as logger:
        for i, entry in enumerate(logger):
            print(f"Accu: {entry[1]['pm.vbat']:.2f} V")
            if i >= 4:
                break
print("Klaar")
