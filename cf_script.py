"""
Hulpje voor scripts in het control panel.

    import cf_script
    uri = cf_script.uri("A")            # radio-adres van drone A uit de instellingen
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
    if not d:
        return DEFAULT_URI
    if name is None:
        name = next(iter(d))
    if name not in d:
        raise SystemExit(f"Onbekende drone '{name}'. Kies uit: {', '.join(d)}")
    return d[name]


def simulated():
    return os.environ.get("CF_SIM") == "1"


def stop_if_sim():
    if simulated():
        print("Het panel draait in simulatie (--sim): dit script heeft een echte drone nodig.")
        sys.exit(0)
