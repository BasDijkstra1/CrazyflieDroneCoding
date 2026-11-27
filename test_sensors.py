"""
Stap 1: sensoren testen zonder te vliegen.

    python test_sensors.py A
    (of dubbelklik test_sensoren.bat)

Houd je hand voor, naast en boven de drone en kijk of de juiste waarde verandert.
Ctrl+C om te stoppen.
"""

import sys

import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.log import LogConfig
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.crazyflie.syncLogger import SyncLogger

import config
from core.errors import explain
from core import decks as deck_info
from core.sensors import RANGE_NAMES, mm_to_m
from drivers import param_names


def show(value):
    return "  ---  " if value is None else f"{value:5.2f} m"


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else next(iter(config.DRONES))
    if name not in config.DRONES:
        print(f"Onbekende drone {name}. Kies uit: {', '.join(config.DRONES)}")
        return
    uri = config.DRONES[name]["uri"]
    cflib.crtp.init_drivers()

    lc = LogConfig(name="test", period_in_ms=200)
    for r in RANGE_NAMES:
        lc.add_variable(f"range.{r}", "uint16_t")
    lc.add_variable("range.zrange", "uint16_t")
    lc.add_variable("pm.vbat", "float")

    with SyncCrazyflie(uri, cf=Crazyflie(rw_cache=config.CACHE_DIR)) as scf:
        present = [p.split(".", 1)[1] for p in param_names(scf)
                   if p.startswith("deck.bc") and int(float(scf.cf.param.get_value(p))) != 0]
        print(f"{name}: verbonden. Decks: {', '.join(deck_info.label(d) for d in present) or 'geen'}")
        if "bcMultiranger" not in present:
            print("Geen Multi-ranger: de afstanden hieronder betekenen niets. Test andere decks in de interface.")
        print("Ctrl+C om te stoppen.")
        with SyncLogger(scf, lc) as logger:
            for _, data, _ in logger:
                parts = [f"{r}: {show(mm_to_m(data[f'range.{r}']))}" for r in RANGE_NAMES]
                parts.append(f"hoogte: {data['range.zrange'] / 1000:.2f} m")
                parts.append(f"accu: {data['pm.vbat']:.2f} V")
                print(" | ".join(parts))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except Exception as e:
        print(explain(e))
        sys.exit(1)
