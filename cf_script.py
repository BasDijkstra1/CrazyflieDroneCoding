"""
Hulpje voor scripts in het control panel.

    import cf_script
    uri = cf_script.uri("A")            # radio-adres van drone A uit de instellingen
    cf_script.cache()                   # map voor de cache van cflib (dezelfde als het paneel)
    cf_script.stop_if_sim()             # scripts met een echte drone stoppen netjes in simulatie

Buiten het panel (gewoon `python script.py`) staat er een standaardadres in.
"""

import json
import os
import sys

DEFAULT_URI = "radio://0/80/2M/E7E7E7E7E7"


def drones():
    """{'A': 'radio://...', 'B': ...} uit de instellingen van het panel."""
    try:
        return json.loads(os.environ.get("CF_DRONES", "{}"))
    except ValueError:
        return {}


def uri(name=None):
    d = drones()
    if os.environ.get("CF_SCRIPT_SIM") == "1":
        print("Simulatie: het script vliegt met een nagebootste drone op het scherm")
        return d.get(name, DEFAULT_URI) if name else DEFAULT_URI
    if not d:
        print(f"Geen drone in het paneel, standaardadres {DEFAULT_URI}")
        return DEFAULT_URI
    if name is None:
        name = next(iter(d))
    if name not in d:
        raise SystemExit(f"Onbekende drone '{name}'. Kies uit: {', '.join(d)}")
    # Verbinden kan de eerste keer een paar seconden duren; zo zie je dat het script bezig is
    print(f"Verbinden met drone {name} ({d[name]})…")
    return d[name]


def cache():
    """Map voor de cache van cflib. In het paneel dezelfde als die van het paneel: dan hoeft de drone
    zijn lijst met parameters en logwaarden niet elke keer opnieuw te sturen (dat duurt seconden)."""
    return os.environ.get("CF_CACHE") or "./cache"


def simulated():
    return os.environ.get("CF_SIM") == "1"


def stop_if_sim():
    if simulated():
        print("Het panel draait in simulatie (--sim): dit script heeft een echte drone nodig.")
        sys.exit(0)
