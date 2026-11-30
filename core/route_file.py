"""
Eigen route (waypoints) die je in het menu Waypoints maakt. De drone vliegt hem als je bij Missie
het patroon 'Eigen route' kiest. Punten zijn in meters vanaf de startplek: x = vooruit, y = links.
"""

import json
import math
import os

import config

MAX_POINTS = 60
LIMIT = 20.0      # meter, zo ver mag een punt van de start liggen


def path():
    return os.path.join(config.DATA_DIR, "route.json")


def clean(points, limit=LIMIT):
    """Controleert de punten. Geeft (lijst, foutmelding) terug.
    limit: zo ver mag een punt van de startplek liggen (bij opslaan: het bereik van de kooi)."""
    if not isinstance(points, list):
        return None, "De route moet een lijst met punten zijn"
    if len(points) > MAX_POINTS:
        return None, f"Maximaal {MAX_POINTS} punten"
    out = []
    for i, p in enumerate(points, 1):
        try:
            x, y = float(p["x"]), float(p["y"])
        except (KeyError, TypeError, ValueError):
            return None, f"Punt {i}: x en y moeten getallen zijn"
        if not (math.isfinite(x) and math.isfinite(y)) or abs(x) > limit or abs(y) > limit:
            return None, (f"Punt {i}: x en y moeten tussen -{limit:g} en {limit:g} meter liggen"
                          + (" (de kooi, in Instellingen aan te passen)" if limit != LIMIT else ""))
        out.append({"x": round(x, 2), "y": round(y, 2)})
    return out, None


def load():
    try:
        with open(path(), encoding="utf-8") as f:
            points, error = clean(json.load(f).get("points", []))
        return points if not error else []
    except (OSError, ValueError, AttributeError):
        return []


def save(points, limit=LIMIT):
    points, error = clean(points, limit)
    if error:
        return error
    os.makedirs(config.DATA_DIR, exist_ok=True)
    tmp = path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"points": points}, f, indent=2)
    os.replace(tmp, path())
    return None
