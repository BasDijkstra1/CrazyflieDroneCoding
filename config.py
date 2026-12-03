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
    # Standaard geen drone: de student zoekt en verbindt ("Zoeken, verbinden en motortest").
    # Later kan een laptop een vaste drone krijgen.
    "drones": [],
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
    "MAX_HEIGHT": 0.80,          # m, hoger mag niet (plafond van Admin en vaste grens: zie LIMITS)
    "MAX_SPEED": 0.30,           # m/s, hoogste snelheid bij handbesturing
    "BORDER_RANGE": 2.00,        # m, border: de drone blijft binnen dit vierkant rond zijn startplek
    "OBSTACLE_MIN": 0.30,        # m, handbesturing stuurt niet verder naar een obstakel toe
    "OBSTACLE_PUSH": 0.30,       # m/s, zo snel schuift de drone weg van een obstakel dat te dichtbij komt
    "CLIMB_SPEED": 0.30,         # m/s, hoogste stijg- en daalsnelheid (ook als er iets onder de drone komt)
    "CODE_MODE": "normal",       # easy, normal of expert: wat het tabblad Scripts laat zien (zie CODE_MODES)
    # Controller: welke knop en welke stick wat doet (Instellingen, tabblad Controller).
    # Nummers zoals Linux ze geeft; bij een Xbox-controller: as 0/1 linker stick, 3/4 rechter stick.
    "CONTROLLER": {
        "axes": {"0": {"action": "yaw", "invert": True}, "1": {"action": "dz", "invert": False},
                 "3": {"action": "vy", "invert": False}, "4": {"action": "vx", "invert": False}},
        "buttons": {"0": "takeoff", "1": "land", "2": "hold", "3": "emergency", "4": "faster", "5": "slower",
                    "6": "emergency", "7": "script", "9": "kill", "10": "kill"},
    },
}

# Wat een knop of stick van de controller kan doen
CONTROLLER_AXIS_ACTIONS = {"none": "Niets", "vx": "Vooruit / achteruit", "vy": "Links / rechts",
                           "yaw": "Draaien", "dz": "Hoger / lager"}
CONTROLLER_BUTTON_ACTIONS = {"none": "Niets", "takeoff": "Opstijgen", "land": "Landen",
                             "emergency": "Noodstop (alle drones)", "kill": "Motoren uit (deze drone)",
                             "arm": "Armen", "disarm": "Ontarmen", "hold": "Hoogte vasthouden aan/uit",
                             "next_drone": "Volgende drone", "faster": "Sneller", "slower": "Langzamer",
                             "script": "Script starten / stoppen"}

# ---------------------------------------------------------------------------
# Grenzen met een plafond. De student stelt de waarde zelf in, maar niet verder dan het plafond.
# Het plafond zet Admin, en nooit voorbij de vaste grens (hieronder, in de code).
#   "max": de waarde mag hoogstens het plafond zijn      "min": de waarde moet minstens de ondergrens zijn
# ---------------------------------------------------------------------------
LIMITS = {
    #                      soort  plafond (standaard), vaste grens, label, eenheid
    "MAX_HEIGHT":          ("max", 1.0, 1.2, "Maximale hoogte", "m"),
    "MAX_SPEED":           ("max", 0.5, 1.0, "Maximale snelheid", "m/s"),
    "BORDER_RANGE":        ("max", 3.0, 10.0, "Bereik van de border", "m"),
    "BATTERY_MIN":         ("min", 3.40, 3.0, "Landen onder", "V"),
    "BATTERY_TAKEOFF_MIN": ("min", 3.70, 3.3, "Opstijgen vanaf", "V"),
    "OBSTACLE_MIN":        ("min", 0.30, 0.15, "Afstand tot obstakel", "m"),
}
HARD_MAX_HEIGHT = LIMITS["MAX_HEIGHT"][2]   # nergens hoger, ook niet via Admin
# Plafonds nu. Zonder Admin (bijv. main.py) zijn dat de vaste grenzen; het paneel zet bij het opstarten
# de plafonds van Admin via set_limits().
_limits = {k: v[2] for k, v in LIMITS.items()}

# Beschrijving voor het instellingenscherm: sleutel, label, eenheid, min, max, stap
SCHEMA = [
    {"group": "Kamer", "fields": [
        ["ROOM_LENGTH", "Lengte (x)", "m", 1.0, 30.0, 0.1],
        ["ROOM_WIDTH", "Breedte (y)", "m", 1.0, 30.0, 0.1],
        ["ROOM_MARGIN", "Afstand tot rand", "m", 0.1, 1.0, 0.05],
    ]},
    {"group": "Vlucht", "fields": [
        ["FLIGHT_TIME", "Maximale vliegtijd", "s", 10, 600, 5],
        ["PATTERN", "Zoekpatroon", "", None, None, None],
        ["FORWARD_SPEED", "Snelheid", "m/s", 0.05, 0.5, 0.05],
        ["COVERAGE_TARGET", "Stoppen bij dekking", "%", 0, 100, 5],
    ]},
    {"group": "Coderen", "fields": [
        ["CODE_MODE", "Modus voor het coderen", "", None, None, None],
    ]},
    {"group": "Veiligheid", "fields": [
        ["MAX_HEIGHT", "Maximale hoogte", "m", 0.3, 1.2, 0.05],
        ["MAX_SPEED", "Maximale snelheid", "m/s", 0.05, 1.0, 0.05],
        ["OBSTACLE_MIN", "Niet dichter bij een obstakel dan", "m", 0.15, 1.0, 0.05],
        ["OBSTACLE_PUSH", "Wegschuiven van een obstakel", "m/s", 0.05, 0.5, 0.05],
        ["CLIMB_SPEED", "Maximale stijgsnelheid", "m/s", 0.1, 1.0, 0.05],
        ["DRONE_MIN_DIST", "Afstand tussen drones", "m", 0.3, 3.0, 0.05],
        ["BATTERY_MIN", "Automatisch landen onder", "V", 3.0, 3.8, 0.05],
        ["BATTERY_TAKEOFF_MIN", "Opstijgen vanaf", "V", 3.3, 4.2, 0.05],
    ]},
]
CODE_MODES = {
    "easy": "Makkelijk",
    "normal": "Normaal",
    "expert": "Expert",
}
CODE_MODE_INFO = {
    "easy": "Alleen de eenvoudige scripts en lessen, bouwstenen om code in te voegen en uitleg bij foutmeldingen.",
    "normal": "Alle scripts en lessen voor beginners en gevorderden. De editor zoals je hem kent.",
    "expert": "Alles, plus een overzicht van de commando's, regel- en kolomnummer en geen extra vragen.",
}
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


_drone_max = 99     # hoeveel drones meedoen (Admin: 1, of 2 met "Tweede drone gebruiken"); de rest blijft bewaard


def set_drone_max(n):
    """Admin bepaalt hoeveel drones meedoen. De overige drones blijven in settings.json staan."""
    global _drone_max
    _drone_max = max(1, int(n))
    if _settings:
        _apply(_settings)


def drone_max():
    return _drone_max


def all_drones():
    """Alle drones uit de instellingen, ook die nu niet meedoen."""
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
    labels = {f[0]: f[1] for g in SCHEMA for f in g["fields"]}
    for key, default in DEFAULTS.items():
        if key in ("drones", "CONTROLLER"):
            continue
        label = labels.get(key, key)
        if key not in s:
            errors.append(f"{label} ontbreekt")
        elif isinstance(default, bool):
            if not isinstance(s[key], bool):
                errors.append(f"{label} moet ja of nee zijn")
        elif isinstance(default, float) and (not isinstance(s[key], (int, float)) or s[key] != s[key]):
            errors.append(f"{label}: vul een getal in")
    if errors:
        return errors
    if s["PATTERN"] not in PATTERNS:
        errors.append(f"Zoekpatroon moet een van deze zijn: {', '.join(PATTERNS)}")
    if s["CODE_MODE"] not in CODE_MODES:
        errors.append(f"Modus voor het coderen moet een van deze zijn: {', '.join(CODE_MODES)}")
    out_of_range = set()                   # per veld één melding: een veld buiten bereik krijgt geen tweede
    for group in SCHEMA:
        for key, label, unit, lo, hi, _ in group["fields"]:
            if lo is not None and not lo <= s[key] <= hi:
                errors.append(f"{label} moet tussen {lo:g} en {hi:g} {unit} liggen")
                out_of_range.add(key)
    if s["BATTERY_TAKEOFF_MIN"] <= s["BATTERY_MIN"] and not out_of_range & {"BATTERY_MIN", "BATTERY_TAKEOFF_MIN"}:
        errors.append("Opstijgen vanaf moet een hogere spanning zijn dan Automatisch landen onder")
    for key, (kind, _, _, label, unit) in LIMITS.items():
        if key in out_of_range:
            continue
        limit = _limits[key]
        if kind == "max" and s[key] > limit + 1e-9:
            errors.append(f"{label} mag hoogstens {limit:g} {unit} zijn. Admin kan dit plafond verhogen")
        if kind == "min" and s[key] < limit - 1e-9:
            errors.append(f"{label} moet minstens {limit:g} {unit} zijn. Admin kan deze ondergrens verlagen")
    if s["FORWARD_SPEED"] > s["MAX_SPEED"] + 1e-9:
        errors.append(f"Snelheid van de missie ({s['FORWARD_SPEED']:g} m/s) is hoger dan de maximale snelheid "
                      f"({s['MAX_SPEED']:g} m/s)")

    room_ok = not out_of_range & {"ROOM_LENGTH", "ROOM_WIDTH", "ROOM_MARGIN"}
    drones = s.get("drones") or []
    names = [d.get("name", "") for d in drones]
    for d in drones:
        n = d.get("name", "")
        if not n:
            errors.append("Geef elke drone een naam (bijvoorbeeld A)")
            continue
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
        if room_ok and not (m <= x <= s["ROOM_LENGTH"] - m and m <= y <= s["ROOM_WIDTH"] - m):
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
            globals()[key] = float(value) if isinstance(DEFAULTS[key], float) else value
    ROOM = (0.0, 0.0, float(s["ROOM_LENGTH"]), float(s["ROOM_WIDTH"]))
    MAP_MIN = (ROOM[0] - MAP_PADDING, ROOM[1] - MAP_PADDING)
    MAP_MAX = (ROOM[2] + MAP_PADDING, ROOM[3] + MAP_PADDING)
    DRONES = resolve_drones(s["drones"][:_drone_max], ROOM[3])


def clean_controller(c):
    """Alleen geldige nummers en acties; een kapotte of oude indeling wordt de standaard."""
    if not isinstance(c, dict):
        return copy.deepcopy(DEFAULTS["CONTROLLER"])
    axes, buttons = {}, {}
    for k, v in (c.get("axes") or {}).items():
        if str(k).isdigit() and isinstance(v, dict) and v.get("action") in CONTROLLER_AXIS_ACTIONS \
                and v.get("action") != "none":
            axes[str(int(k))] = {"action": v["action"], "invert": bool(v.get("invert"))}
    for k, v in (c.get("buttons") or {}).items():
        if str(k).isdigit() and v in CONTROLLER_BUTTON_ACTIONS and v != "none":
            buttons[str(int(k))] = v
    return {"axes": axes, "buttons": buttons}


def _normalize(raw):
    s = copy.deepcopy(DEFAULTS)
    for key in DEFAULTS:
        if key in raw:
            s[key] = raw[key]
    if s["PATTERN"] not in PATTERNS:
        s["PATTERN"] = DEFAULTS["PATTERN"]     # bijv. het oude patroon 'route' (Waypoints bestaat niet meer)
    if s["CODE_MODE"] not in CODE_MODES:
        s["CODE_MODE"] = DEFAULTS["CODE_MODE"]
    s["CONTROLLER"] = clean_controller(s.get("CONTROLLER"))
    for d in s["drones"]:
        d.setdefault("start_yaw", 0.0)
        if isinstance(d.get("start"), tuple):
            d["start"] = list(d["start"])
    return s


def limits_info():
    """Voor Instellingen en Admin: per grens het soort, het plafond en de vaste grens."""
    return {k: {"kind": v[0], "limit": _limits[k], "hard": v[2], "default": v[1], "label": v[3], "unit": v[4]}
            for k, v in LIMITS.items()}


def clamp_to_limits(s, limits=None):
    """
    Brengt waarden binnen de plafonds (of ondergrenzen), zodat een oud of met de hand aangepast
    bestand nooit boven het plafond uitkomt. Geeft een lijst met meldingen terug.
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
    try:
        if float(s["FORWARD_SPEED"]) > float(s["MAX_SPEED"]):
            s["FORWARD_SPEED"] = float(s["MAX_SPEED"])
        if float(s["BATTERY_TAKEOFF_MIN"]) <= float(s["BATTERY_MIN"]):
            s["BATTERY_TAKEOFF_MIN"] = round(float(s["BATTERY_MIN"]) + 0.05, 2)
    except (TypeError, ValueError):
        pass
    for d in s.get("drones", []):
        try:
            if float(d["height"]) > float(s["MAX_HEIGHT"]):
                d["height"] = float(s["MAX_HEIGHT"])
        except (KeyError, TypeError, ValueError):
            pass
    return notes


def set_limits(new):
    """
    Zet de plafonds van Admin (nooit voorbij de vaste grens) en brengt de huidige instellingen er
    meteen binnen. Geeft terug wat daarbij is teruggezet.
    """
    global _limits
    limits = dict(_limits)
    for key, (kind, _, hard, _, _) in LIMITS.items():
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
            _apply(s)          # het bestand blijft zoals het is; bij elke start wordt opnieuw begrensd
        return notes
    return []


def set_value(key, value):
    """Eén waarde wijzigen (schuifjes in het paneel). Geeft de lijst met fouten terug."""
    if key not in ("MAX_HEIGHT", "MAX_SPEED"):
        return [f"{key} kan hier niet worden aangepast"]
    try:
        value = float(value)
    except (TypeError, ValueError):
        return ["Vul een getal in"]
    s = current_settings()
    s[key] = round(value, 2)
    return save(s)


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
    # Eerst gelden de vaste grenzen; de plafonds van Admin komen bij het opstarten van het paneel (set_limits).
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


LOAD_PROBLEMS = load()
for _p in LOAD_PROBLEMS:
    print(f"[instellingen] {_p}")
