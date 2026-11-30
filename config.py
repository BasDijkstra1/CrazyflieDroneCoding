"""
Instellingen.

Je hoeft dit bestand niet aan te passen. Instellingen verander je in de
interface (knop Instellingen) of in settings.json. Dit bestand leest
settings.json in en vult aan wat ontbreekt met de standaardwaarden hieronder.

Assenstelsel van de kamer: de hoek linksonder is (0, 0).
x loopt langs de lengte van de kamer, y langs de breedte.
Startposities meet je vanaf die hoek.
"""

import copy
import json
import os
import re

ROOT = os.path.dirname(os.path.abspath(__file__))
SETTINGS_FILE = os.environ.get("CF_SETTINGS_FILE") or os.path.join(ROOT, "settings.json")

# ---------------------------------------------------------------------------
# Standaardwaarden voor wat je kunt instellen
# ---------------------------------------------------------------------------
DEFAULTS = {
    "drones": [
        {"name": "A", "uri": "radio://0/80/2M/E7E7E7E701", "height": 0.40,
         "start": [0.5, 1.0], "start_yaw": 0.0},
        {"name": "B", "uri": "radio://0/80/2M/E7E7E7E702", "height": 0.60,
         "start": [0.5, 2.0], "start_yaw": 0.0},
    ],
    "ROOM_LENGTH": 4.5,          # m, langs x
    "ROOM_WIDTH": 3.5,           # m, langs y
    "FLIGHT_TIME": 90.0,         # s, daarna landen alle drones
    "PATTERN": "wall",           # wall, grid of bounce
    "FORWARD_SPEED": 0.20,       # m/s
    "COVERAGE_TARGET": 90.0,     # %, missie stopt als dit deel van de kamer gezien is (0 = uit)
    "DRONE_MIN_DIST": 0.50,      # m, minimale afstand tussen drones
    "ROOM_MARGIN": 0.30,         # m, zo ver blijven drones van de rand van de kamer
    "BATTERY_MIN": 3.40,         # V, onder deze spanning landen
    "BATTERY_TAKEOFF_MIN": 3.70, # V, minimaal nodig om op te stijgen
    "MAX_HEIGHT": 0.80,          # m, hoger mag niet (Admin-plafond en vaste grens: zie LIMITS)
    "MAX_SPEED": 0.30,           # m/s, hoogste snelheid bij handbesturing en missie
    "BORDER_RANGE": 2.00,          # m, border: de drone blijft binnen dit bereik rond zijn startplek
    "OBSTACLE_MIN": 0.30,        # m, handbesturing stuurt niet verder naar een obstakel toe
}

# ---------------------------------------------------------------------------
# Grenzen met een plafond. Een student stelt de waarde zelf in, maar niet verder dan het plafond.
# Het plafond zet Admin (admin-pagina), en nooit voorbij de vaste grens (HARD, staat in de code).
#   "max": de waarde mag hoogstens het plafond zijn      "min": de waarde moet minstens de ondergrens zijn
# ---------------------------------------------------------------------------
LIMITS = {
    #                kind   standaard plafond, vaste grens, label, eenheid
    "MAX_HEIGHT":          ("max", 1.0, 1.2, "Maximale hoogte", "m"),
    "MAX_SPEED":           ("max", 0.5, 1.0, "Maximale snelheid", "m/s"),
    "BORDER_RANGE":          ("max", 3.0, 10.0, "Bereik van de border", "m"),
    "BATTERY_MIN":         ("min", 3.40, 3.0, "Landen onder", "V"),
    "BATTERY_TAKEOFF_MIN": ("min", 3.70, 3.3, "Opstijgen vanaf", "V"),
    "OBSTACLE_MIN":        ("min", 0.30, 0.15, "Afstand tot obstakel", "m"),
}
HARD_MAX_HEIGHT = LIMITS["MAX_HEIGHT"][2]   # de hoogte kan nergens hoger, ook niet via Admin
# Plafonds/ondergrenzen nu. Zonder Admin (bijv. main.py) zijn dat de vaste grenzen; het panel zet bij het
# opstarten de waarden van Admin (standaard de eerste kolom hierboven) via set_limits().
_limits = {k: v[2] for k, v in LIMITS.items()}

# Beschrijving voor het instellingenscherm: sleutel, label, eenheid, min, max, stap
# "mapping": de groep is alleen te zien als Admin het tabblad Mapping heeft aangezet.
SCHEMA = [
    {"group": "Veiligheid en border", "fields": [
        ["MAX_HEIGHT", "Maximale hoogte", "m", 0.3, 1.2, 0.05],
        ["BORDER_RANGE", "Bereik van de border rond de startplek", "m", 0.5, 10.0, 0.1],
        ["MAX_SPEED", "Maximale snelheid", "m/s", 0.05, 1.0, 0.05],
        ["OBSTACLE_MIN", "Niet dichter bij een obstakel dan", "m", 0.15, 1.0, 0.05],
        ["BATTERY_MIN", "Automatisch landen onder", "V", 3.0, 3.8, 0.05],
        ["BATTERY_TAKEOFF_MIN", "Opstijgen vanaf", "V", 3.3, 4.2, 0.05],
    ]},
    {"group": "Kamer", "mapping": True, "fields": [
        ["ROOM_LENGTH", "Lengte (x)", "m", 1.0, 30.0, 0.1],
        ["ROOM_WIDTH", "Breedte (y)", "m", 1.0, 30.0, 0.1],
        ["ROOM_MARGIN", "Afstand tot rand", "m", 0.1, 1.0, 0.05],
    ]},
    {"group": "Missie", "mapping": True, "fields": [
        ["FLIGHT_TIME", "Maximale duur van de missie", "s", 10, 600, 5],
        ["PATTERN", "Zoekpatroon", "", None, None, None],
        ["FORWARD_SPEED", "Snelheid", "m/s", 0.05, 0.5, 0.05],
        ["COVERAGE_TARGET", "Stoppen bij dekking", "%", 0, 100, 5],
        ["DRONE_MIN_DIST", "Afstand tussen drones", "m", 0.3, 3.0, 0.05],
    ]},
]
PATTERNS = {
    "wall": "Muur volgen",
    "grid": "Raster (heen en weer)",
    "bounce": "Willekeurig stuiteren",
}

# ---------------------------------------------------------------------------
# Vaste instellingen (alleen aanpassen als je weet wat je doet)
# ---------------------------------------------------------------------------
TAKEOFF_TIME = 2.0        # s, rustig opstijgen
LAND_TIME = 2.0           # s, rustig landen
LOOP_HZ = 20              # stuurcommando's per seconde

SIDE_SPEED = 0.10         # m/s, wegduwen van een zijmuur
TURN_RATE = 60.0          # graden/s
TURN_MIN_DEG = 70.0       # bounce: draaihoek tussen min en max
TURN_MAX_DEG = 135.0
TURN_TIMEOUT = 4.0        # s, stop met draaien als het niet lukt
WALL_DIST = 0.40          # m, muur volgen: afstand tot de muur rechts
LANE_SPACING = 0.50       # m, raster: afstand tussen de banen
WAYPOINT_TIMEOUT = 25.0   # s, raster: punt overslaan als het niet lukt

FRONT_STOP = 0.40         # m, draaien als er iets dichterbij is aan de voorkant
SIDE_MIN = 0.25           # m, wegschuiven van een zijmuur
FENCE_LOOKAHEAD = 0.15    # m, zo ver vooruit kijken naar de grens
UP_MIN = 0.35             # m, bovensensor van de lage drone ziet de hoge drone
STALE_TIME = 1.0          # s zonder positie = drone uitgevallen, de rest vliegt door
BATTERY_LOW_TIME = 1.0    # s, zo lang moet de accu te laag zijn voor een landing
RECONNECT_TRIES = 3       # zo vaak opnieuw verbinden na verlies van de radio
RECONNECT_WAIT = 2.0      # s tussen de pogingen

LOG_PERIOD_MS = 50        # 20 metingen per seconde
MAX_RANGE = 2.0           # m, verder dan dit telt een meting als "niets gezien"

CELL_SIZE = 0.05                  # m per kaartcel
MAP_PADDING = 0.5                 # m, kaart is zoveel groter dan de kamer
OTHER_DRONE_RADIUS = 0.25         # m, metingen die op een andere drone vallen tellen niet

DATA_DIR = os.environ.get("CF_DATA_DIR") or os.path.join(ROOT, "data")
CACHE_DIR = os.path.join(ROOT, "cache")

# ---------------------------------------------------------------------------
# Hieronder: inlezen, controleren en opslaan
# ---------------------------------------------------------------------------
_settings = {}


_drone_max = 99     # hoeveel drones in gebruik zijn (Admin: 1, of 2 met "Tweede drone"); de rest blijft bewaard maar uit


def set_drone_max(n):
    """Admin bepaalt hoeveel drones meedoen. De overige drones blijven in settings.json staan."""
    global _drone_max
    _drone_max = max(1, int(n))
    if _settings:
        _apply(_settings)


def drone_max():
    return _drone_max


def all_drones():
    """Alle drones uit de instellingen, ook de drones die nu niet meedoen."""
    return copy.deepcopy(_settings["drones"])


def current_settings():
    s = copy.deepcopy(_settings)
    s["drones"] = s["drones"][:_drone_max]
    return s


def resolve_drones(drone_list, room_width):
    """
    Maakt van de lijst uit de instellingen de dict die de rest gebruikt.
    Zones: de kamer wordt in stroken langs y verdeeld, de grens ligt midden
    tussen de startplekken. Voorrang: de hoogst vliegende drone mag door.
    """
    order = sorted(drone_list, key=lambda d: (d["start"][1], d["name"]))
    by_height = sorted(drone_list, key=lambda d: (d["height"], d["name"]))
    priority = {d["name"]: i for i, d in enumerate(by_height)}
    result = {}
    for i, d in enumerate(order):
        low = 0.0 if i == 0 else (order[i - 1]["start"][1] + d["start"][1]) / 2
        high = room_width if i == len(order) - 1 else (d["start"][1] + order[i + 1]["start"][1]) / 2
        result[d["name"]] = {
            "uri": d["uri"],
            "height": min(float(d["height"]), float(_settings.get("MAX_HEIGHT", HARD_MAX_HEIGHT))),
            "start": (float(d["start"][0]), float(d["start"][1])),
            "start_yaw": float(d.get("start_yaw", 0.0)),
            "zone": (low, high),
            "priority": priority[d["name"]],
        }
    # Terug in de volgorde van de instellingen, dat leest prettiger in de interface.
    return {d["name"]: result[d["name"]] for d in drone_list}


def drones_for(names):
    """Zones en voorrang opnieuw verdelen over alleen deze drones (bijv. als er één ontbreekt)."""
    subset = [d for d in _settings["drones"] if d["name"] in names]
    return resolve_drones(subset, _settings["ROOM_WIDTH"])


def validate(s):
    """Geeft een lijst met fouten in gewone taal. Leeg = alles goed."""
    errors = []
    limits = _limits
    for key, default in DEFAULTS.items():
        if key == "drones":
            continue
        if key not in s:
            errors.append(f"{key} ontbreekt")
        elif isinstance(default, float) and not isinstance(s[key], (int, float)):
            errors.append(f"{key} moet een getal zijn")
    if errors:
        return errors
    if s["PATTERN"] not in PATTERNS:
        errors.append(f"Zoekpatroon moet een van deze zijn: {', '.join(PATTERNS)}")
    for group in SCHEMA:
        for key, label, unit, lo, hi, _ in group["fields"]:
            if lo is not None and not lo <= s[key] <= hi:
                errors.append(f"{label} moet tussen {lo} en {hi} {unit} liggen")
    if s["BATTERY_TAKEOFF_MIN"] <= s["BATTERY_MIN"]:
        errors.append("Opstijgen-vanaf moet hoger zijn dan landen-onder")
    for key, (kind, _, _, label, unit) in LIMITS.items():
        limit = limits[key]
        if kind == "max" and s[key] > limit + 1e-9:
            errors.append(f"{label} mag hoogstens {limit:g} {unit} zijn. Admin kan dit plafond verhogen")
        if kind == "min" and s[key] < limit - 1e-9:
            errors.append(f"{label} moet minstens {limit:g} {unit} zijn. Admin kan deze ondergrens verlagen")
    if s["FORWARD_SPEED"] > s["MAX_SPEED"] + 1e-9:
        errors.append(f"Snelheid van de missie ({s['FORWARD_SPEED']:g} m/s) is hoger dan de maximale snelheid "
                      f"({s['MAX_SPEED']:g} m/s)")

    drones = s.get("drones") or []
    if not drones:
        errors.append("Voeg minstens één drone toe")
    names = [d.get("name", "") for d in drones]
    for d in drones:
        n = d.get("name", "")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,12}", n or ""):
            errors.append(f"Naam '{n}' mag alleen letters, cijfers, - en _ bevatten (max 12)")
            continue
        if names.count(n) > 1:
            errors.append(f"Naam {n} komt twee keer voor")
        if not str(d.get("uri", "")).startswith(("radio://", "usb://")):
            errors.append(f"Drone {n}: adres moet beginnen met radio:// (bijv. radio://0/80/2M/E7E7E7E701)")
        try:
            h = float(d["height"])
            x, y = float(d["start"][0]), float(d["start"][1])
            float(d.get("start_yaw", 0.0))
        except (KeyError, TypeError, ValueError, IndexError):
            errors.append(f"Drone {n}: hoogte en startpositie moeten getallen zijn")
            continue
        if not 0.2 <= h <= s["MAX_HEIGHT"]:
            errors.append(f"Drone {n}: hoogte moet tussen 0.2 en {s['MAX_HEIGHT']} m liggen")
        m = s["ROOM_MARGIN"]
        if not (m <= x <= s["ROOM_LENGTH"] - m and m <= y <= s["ROOM_WIDTH"] - m):
            errors.append(f"Drone {n}: startplek ({x}, {y}) ligt niet binnen de kamer "
                          f"(minstens {m} m van de rand)")
    if errors:
        return errors
    for i, a in enumerate(drones):
        for b in drones[i + 1:]:
            dist = ((a["start"][0] - b["start"][0]) ** 2 + (a["start"][1] - b["start"][1]) ** 2) ** 0.5
            if dist < s["DRONE_MIN_DIST"]:
                errors.append(f"Startplekken van {a['name']} en {b['name']} liggen te dicht "
                              f"bij elkaar ({dist:.2f} m, minimaal {s['DRONE_MIN_DIST']} m)")
            if abs(a["start"][1] - b["start"][1]) < 0.3:
                errors.append(f"Zet {a['name']} en {b['name']} naast elkaar (verschil in y), "
                              f"elke drone krijgt een eigen strook van de kamer")
    return errors


def _apply(s):
    global _settings, DRONES, ROOM, MAP_MIN, MAP_MAX
    _settings = copy.deepcopy(s)
    for key, value in s.items():
        if key != "drones":
            default = DEFAULTS[key]
            globals()[key] = value if isinstance(default, bool) else (
                float(value) if isinstance(default, float) else value)
    ROOM = (0.0, 0.0, float(s["ROOM_LENGTH"]), float(s["ROOM_WIDTH"]))
    MAP_MIN = (ROOM[0] - MAP_PADDING, ROOM[1] - MAP_PADDING)
    MAP_MAX = (ROOM[2] + MAP_PADDING, ROOM[3] + MAP_PADDING)
    DRONES = resolve_drones(s["drones"][:_drone_max], ROOM[3])


def _normalize(raw):
    s = copy.deepcopy(DEFAULTS)
    for key in DEFAULTS:
        if key in raw:
            s[key] = raw[key]
    for d in s["drones"]:
        d.setdefault("start_yaw", 0.0)
        if isinstance(d.get("start"), tuple):
            d["start"] = list(d["start"])
    return s


def limits_info():
    """Voor het instellingenscherm en Admin: per grens het soort, het plafond en de vaste grens."""
    return {k: {"kind": v[0], "limit": _limits[k], "hard": v[2], "default": v[1], "label": v[3], "unit": v[4]}
            for k, v in LIMITS.items()}


def clamp_to_limits(s, limits=None):
    """
    Brengt waarden binnen de plafonds (of ondergrenzen). Gebruikt bij het inlezen, zodat een oud of
    handmatig aangepast bestand nooit boven het plafond uitkomt. Geeft een lijst met meldingen terug.
    """
    limits = _limits if limits is None else limits
    notes = []
    for key, (kind, _, _, label, unit) in LIMITS.items():
        try:
            value = float(s[key])
        except (TypeError, ValueError):
            continue
        new = min(value, limits[key]) if kind == "max" else max(value, limits[key])
        if abs(new - value) > 1e-9:
            notes.append(f"{label} was {value:g} {unit}, teruggezet naar {new:g} {unit} (grens)")
            s[key] = new
    if float(s["FORWARD_SPEED"]) > float(s["MAX_SPEED"]):
        s["FORWARD_SPEED"] = float(s["MAX_SPEED"])
    if float(s["BATTERY_TAKEOFF_MIN"]) <= float(s["BATTERY_MIN"]):
        s["BATTERY_TAKEOFF_MIN"] = round(float(s["BATTERY_MIN"]) + 0.05, 2)
    for d in s.get("drones", []):
        try:
            if float(d["height"]) > float(s["MAX_HEIGHT"]):
                d["height"] = float(s["MAX_HEIGHT"])
        except (KeyError, TypeError, ValueError):
            pass
    return notes


def set_limits(new):
    """
    Zet de plafonds die Admin heeft ingesteld (nooit voorbij de vaste grens) en brengt de huidige
    instellingen er meteen binnen. Wat daarbij verandert, staat in het logboek van de hub (via LOAD_PROBLEMS).
    """
    global _limits
    limits = dict(_limits)
    for key, (kind, default, hard, _, _) in LIMITS.items():
        if key not in new:
            continue
        try:
            value = float(new[key])
        except (TypeError, ValueError):
            continue
        limits[key] = min(value, hard) if kind == "max" else max(value, hard)
    _limits = limits
    if _settings:
        s = copy.deepcopy(_settings)
        notes = clamp_to_limits(s)
        if notes:
            _apply(s)
            LOAD_PROBLEMS.extend(f"Grens van Admin: {n}" for n in notes)
        return notes
    return []


def load():
    """settings.json inlezen. Klopt er iets niet, dan de standaardwaarden + een melding."""
    problems = []
    raw = {}
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, encoding="utf-8") as f:
                raw = json.load(f)
        except (OSError, ValueError) as e:
            problems.append(f"settings.json is niet te lezen ({e}), standaardwaarden gebruikt")
    s = _normalize(raw)
    # Bij het opstarten gelden eerst de vaste grenzen; de plafonds van Admin komen even later (set_limits).
    problems += [f"settings.json: {n}" for n in clamp_to_limits(s)]
    errors = validate(s)
    if errors:
        problems += [f"settings.json: {e}" for e in errors] + ["Standaardwaarden gebruikt"]
        s = copy.deepcopy(DEFAULTS)
    _apply(s)
    return problems


def save(new):
    """Controleren, opslaan en meteen gebruiken. Geeft de lijst met fouten terug."""
    s = _normalize(new)
    errors = validate(s)
    if errors:
        return errors
    if _settings:
        # Drones die nu niet meedoen blijven bewaard
        names = {d["name"] for d in s["drones"]}
        s["drones"] += [d for d in _settings["drones"][_drone_max:] if d["name"] not in names]
    with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
        json.dump(s, f, indent=2, ensure_ascii=False)
    _apply(s)
    return []


def set_value(key, value):
    """Eén waarde wijzigen (snelle schuifjes in het paneel). Geeft de lijst met fouten terug."""
    if key not in ("MAX_HEIGHT", "BORDER_RANGE", "MAX_SPEED"):
        return [f"{key} kan hier niet worden aangepast"]
    try:
        value = float(value)
    except (TypeError, ValueError):
        return ["Vul een getal in"]
    s = current_settings()
    s[key] = round(value, 2)
    return save(s)


LOAD_PROBLEMS = load()
for _p in LOAD_PROBLEMS:
    print(f"[instellingen] {_p}")
