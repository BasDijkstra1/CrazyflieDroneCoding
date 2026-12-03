"""
Admin: wachtwoord (alleen als hash opgeslagen), inlog-sessies en de systeeminstellingen
die niet bij de drones zelf horen (handleiding-URL, poort, scriptmap).

Opgeslagen in admin.json naast de app (alleen leesbaar voor de eigenaar).
De drone-instellingen (radio-adres e.d.) blijven in settings.json staan.
"""

import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time

import config

ADMIN_FILE = os.environ.get("CF_ADMIN_FILE") or os.path.join(config.ROOT, "admin.json")
# Gedeeld wachtwoord voor alle laptops: deploy/admin_preset.json (gemaakt met set_admin_password.py).
# Staat daar een wachtwoordhash in, dan gebruikt elke laptop dat wachtwoord. Wijzigen op de
# admin-pagina schrijft de nieuwe hash in dat bestand; kopieer het dan naar de andere laptops.
# Andere sleutels in dat bestand (bijv. manual_url) zijn de standaardwaarden.
PRESET_FILE = os.environ.get("CF_ADMIN_PRESET") or os.path.join(config.ROOT, "deploy", "admin_preset.json")
# Standaard admin-wachtwoord (alleen de hash). Geldt zolang er geen eigen wachtwoord is ingesteld.
# Wijzigen kan op de admin-pagina. Voor de tests staat het uit met CF_NO_DEFAULT_PASSWORD=1.
DEFAULT_PASSWORD_HASH = "scrypt$16384$8$1$b3a4dc15e5dd6ef93310d33acd45e913$f5fcc7d2be60c957c50582b04c69c855f834deedd6a8eae8561169bf6e4328df"
USE_DEFAULT_PASSWORD = not os.environ.get("CF_NO_DEFAULT_PASSWORD")
SESSION_SECONDS = 8 * 3600
MIN_PASSWORD = 8
LOCK_AFTER = 5            # fout wachtwoord zo vaak achter elkaar...
LOCK_SECONDS = 60         # ...dan zo lang geen nieuwe pogingen

DEFAULTS = {
    "manual_url": "/handleiding/",          # eigen handleiding (werkt zonder internet); mag ook een webadres zijn
    "mapping_enabled": False,     # missie en live kaart (kamer in kaart brengen) tonen
    "multi_drone": False,         # meerdere drones gebruiken (uit: één drone per laptop, aan: tot MULTI_MAX)
    "takeoff_imu": False,         # opstijgen zonder Flow deck tot 15 cm (voor vloeren waar het Flow deck op de grond te weinig ziet)
    "buzz_enabled": True,         # Buzz, de AI-assistent
    "buzz_provider": "ollama",    # ollama (taalmodel op deze laptop) of mock (vaste antwoorden, om te testen)
    "buzz_model": "qwen3.5:2b",
    "buzz_ollama_url": "http://127.0.0.1:11434",
    "buzz_preset": "balanced",    # karakter van Buzz: balanced (gebalanceerd), calm (rustig) of playful (speels)
    "buzz_hint_level": 1,         # hoe ver Buzz mag helpen: 0 alleen vragen stellen ... 5 bijna het antwoord
    "buzz_reactions": True,       # Buzz reageert op de muis (hover, dichtbij, wiebelen) en kan versleept worden
    "buzz_surprises": True,       # zeldzame verrassingen (easter eggs) en "Welkom terug"
    "buzz_activity": 1.0,         # hoe vaak hij zelf iets doet: 0 (nooit) tot 2 (vaak)
    "buzz_motion": 1.0,           # hoe groot zijn bewegingen zijn: 0 tot 1,5
    "buzz_sound_volume": 0.5,
    "buzz_sound_pitch": 1.0,
    "buzz_hover_speed": 1.0,
    "buzz_hover_amplitude": 4.0,
    "buzz_rotor_speed": 1.15,
    "buzz_scale": 1.0,
    "buzz_tilt": 0.0,
    "buzz_scene_min": 0.0,
    "buzz_scene_max": 0.0,
    "buzz_talk_gap": 90.0,
    "buzz_sound": False,
    "buzz_sound_cues": True,
    "buzz_follow_cursor": True,
    "buzz_blink": True,
    "buzz_autonomous": True,
    "buzz_welcome": True,
    "buzz_ev_start": True,
    "buzz_ev_ok": True,
    "buzz_ev_error": True,
    "buzz_ev_stop": True,
    "buzz_ev_drone": True,
    "buzz_ev_landed": True,
    "buzz_ev_dizzy": True,
    "buzz_ev_talk": True,
    "buzz_sound_voice": "blips",    # stem: blips (blipjes) of speech (voorleesstem van de browser)
    "buzz_scene_weights": "",       # kans per scene, bijvoorbeeld dance=3,coffee=0 (0 = nooit)
    "buzz_port": 8765,            # poort van het brein van Buzz (alleen op deze laptop, 127.0.0.1)
    "bind_host": "127.0.0.1",
    "port": 8080,
    "scripts_dir": "scripts",
    "script_max_seconds": 0,       # 0 = geen limiet
    "auto_open_browser": True,
    "fullscreen": True,
    "clean_start": False,         # na elke herstart van de laptop alles wissen (uit: alleen wissen via de knop in Admin)
    # Plafonds voor wat studenten zelf mogen instellen (nooit voorbij de vaste grens in config.LIMITS)
    "limit_max_height": 1.0,
    "limit_max_speed": 0.5,
    "limit_border_range": 3.0,
    "limit_battery_min": 3.4,
    "limit_battery_takeoff_min": 3.7,
    "limit_obstacle_min": 0.3,
}

# admin-sleutel -> sleutel in config.LIMITS
LIMIT_KEYS = {
    "limit_max_height": "MAX_HEIGHT",
    "limit_max_speed": "MAX_SPEED",
    "limit_border_range": "BORDER_RANGE",
    "limit_battery_min": "BATTERY_MIN",
    "limit_battery_takeoff_min": "BATTERY_TAKEOFF_MIN",
    "limit_obstacle_min": "OBSTACLE_MIN",
}

LABELS = {
    "manual_url": "Handleiding (webadres)",
    "mapping_enabled": "Mapping (missie en live kaart)",
    "multi_drone": "Meerdere drones gebruiken",
    "takeoff_imu": "Opstijgen op IMU (Flow deck pas vanaf 15 cm)",
    "buzz_enabled": "Buzz aan",
    "buzz_provider": "Buzz: bron van de antwoorden",
    "buzz_model": "Buzz: model in Ollama",
    "buzz_ollama_url": "Buzz: adres van Ollama",
    "buzz_preset": "Buzz: karakter",
    "buzz_hint_level": "Buzz: hoever hij mag helpen (0 tot 5)",
    "buzz_reactions": "Buzz: reageert op de muis en is te verslepen",
    "buzz_surprises": "Buzz: zeldzame verrassingen",
    "buzz_activity": "Buzz: hoe vaak hij zelf iets doet (0 tot 2)",
    "buzz_motion": "Buzz: hoe groot zijn bewegingen zijn (0 tot 1,5)",
    "buzz_sound_volume": 'Geluid: volume (0 tot 1)',
    "buzz_sound_pitch": 'Geluid: toonhoogte van de stem (0,5 tot 2)',
    "buzz_hover_speed": 'Beweging: zweefsnelheid (0 tot 3)',
    "buzz_hover_amplitude": 'Beweging: zweefhoogte in pixels (0 tot 12)',
    "buzz_rotor_speed": 'Beweging: rotorsnelheid (0 tot 5)',
    "buzz_scale": 'Uiterlijk: grootte (0,4 tot 1,25)',
    "buzz_tilt": 'Uiterlijk: kanteling in graden (-14 tot 14)',
    "buzz_scene_min": 'Scenes: kortste wachttijd in seconden (0 = volgens karakter)',
    "buzz_scene_max": 'Scenes: langste wachttijd in seconden (0 = volgens karakter)',
    "buzz_talk_gap": 'Praten uit zichzelf: minimaal aantal seconden tussen twee keer',
    "buzz_sound": 'Geluid aan',
    "buzz_sound_cues": 'Geluid: geluidjes bij scenes en gebeurtenissen',
    "buzz_follow_cursor": 'Uiterlijk: kijkt naar de muis',
    "buzz_blink": 'Uiterlijk: knippert met zijn ogen',
    "buzz_autonomous": 'Doet zelf scenes',
    "buzz_welcome": 'Zwaait bij het openen van het paneel',
    "buzz_ev_start": 'Bij script start: gedachtewolkje',
    "buzz_ev_ok": 'Bij script klaar: confetti en feestje',
    "buzz_ev_error": 'Bij fout: uitroeptekens en hulp aanbieden',
    "buzz_ev_stop": 'Bij stoppen: rookwolkjes',
    "buzz_ev_drone": 'Drone verbonden: vonken',
    "buzz_ev_landed": 'Drone geland: wakker en sterretjes',
    "buzz_ev_dizzy": 'Duizelig bij te veel slepen',
    "buzz_ev_talk": 'Mag uit zichzelf iets zeggen',
    "buzz_sound_voice": "Geluid: stem",
    "buzz_scene_weights": "Scenes: kans per scene",
    "buzz_port": "Buzz: poort van het brein (herstart nodig)",
    "bind_host": "Luister op adres (herstart nodig)",
    "port": "Poort (herstart nodig)",
    "scripts_dir": "Map met scripts",
    "script_max_seconds": "Maximale scripttijd in seconden (0 = onbeperkt)",
    "auto_open_browser": "Browser automatisch openen",
    "fullscreen": "Browser in volledig scherm openen",
    "clean_start": "Schoon starten na opstarten laptop",
    "limit_max_height": "Plafond maximale hoogte (m)",
    "limit_max_speed": "Plafond maximale snelheid (m/s)",
    "limit_border_range": "Plafond bereik van de border (m)",
    "limit_battery_min": "Laagste waarde voor 'automatisch landen onder' (V)",
    "limit_battery_takeoff_min": "Laagste waarde voor 'opstijgen vanaf' (V)",
    "limit_obstacle_min": "Kleinste afstand tot een obstakel (m)",
}

_lock = threading.Lock()
_sessions = {}            # token -> verloopt op
_fails = {"count": 0, "until": 0.0}
_data = {}
_managed = False
OLD_MANUAL_URL = "https://www.bitcraze.io/documentation/tutorials/"
MULTI_MAX = 9             # zoveel drones met "Meerdere drones gebruiken" (toetsen 1 t/m 9 kiezen een drone)
limit_notes = []          # wat er door nieuwe plafonds is teruggezet (voor het logboek)


# ------------------------------------------------------------ wachtwoord

def hash_password(password):
    salt = secrets.token_bytes(16)
    n, r, p = 2 ** 14, 8, 1
    h = hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p, dklen=32)
    return f"scrypt${n}${r}${p}${salt.hex()}${h.hex()}"


def check_password_hash(stored, password):
    try:
        kind, n, r, p, salt, h = stored.split("$")
        if kind != "scrypt":
            return False
        calc = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r),
                              p=int(p), dklen=32)
        return hmac.compare_digest(calc.hex(), h)
    except (ValueError, TypeError):
        return False


# ------------------------------------------------------------ opslaan en lezen

def _write():
    if _managed:
        _data_to_save = {k: v for k, v in _data.items() if k != "password_hash"}
    else:
        _data_to_save = _data
    tmp = ADMIN_FILE + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(_data_to_save, f, indent=2, ensure_ascii=False)
    os.replace(tmp, ADMIN_FILE)
    try:
        os.chmod(ADMIN_FILE, 0o600)
    except OSError:
        pass


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def load():
    global _data, _managed
    raw = _read_json(ADMIN_FILE)
    preset = _read_json(PRESET_FILE)
    if "multi_drone" not in raw and "second_drone" in raw:      # oude naam van deze schakelaar
        raw["multi_drone"] = raw["second_drone"]
    _data = {k: raw.get(k, preset.get(k, v)) for k, v in DEFAULTS.items()}
    if _data["manual_url"] == OLD_MANUAL_URL:          # oude standaard: nu de eigen handleiding
        _data["manual_url"] = DEFAULTS["manual_url"]
    _managed = bool(preset.get("password_hash"))
    _data["password_hash"] = preset["password_hash"] if _managed else raw.get("password_hash", "")
    if not _data["password_hash"] and USE_DEFAULT_PASSWORD:
        _data["password_hash"] = DEFAULT_PASSWORD_HASH
    _push()
    return _data


def _push():
    """Instellingen van Admin die de rest van het programma moet weten."""
    config.set_drone_max(MULTI_MAX if _data.get("multi_drone") else 1)
    limit_notes[:] = config.set_limits({LIMIT_KEYS[k]: _data[k] for k in LIMIT_KEYS})


def managed():
    """True als het wachtwoord centraal is vastgelegd (deploy/admin_preset.json)."""
    return _managed


def get(key):
    return _data.get(key, DEFAULTS.get(key))


def public_settings():
    """Alle instellingen zonder de hash."""
    return {k: _data[k] for k in DEFAULTS}


def has_password():
    return bool(_data.get("password_hash"))


BUZZ_RANGES = {
    "buzz_sound_volume": (0, 1),
    "buzz_sound_pitch": (0.5, 2),
    "buzz_hover_speed": (0, 3),
    "buzz_hover_amplitude": (0, 12),
    "buzz_rotor_speed": (0, 5),
    "buzz_scale": (0.4, 1.25),
    "buzz_tilt": (-14, 14),
    "buzz_scene_min": (0, 3600),
    "buzz_scene_max": (0, 3600),
    "buzz_talk_gap": (10, 3600),
}


def validate(new):
    errors = []
    s = {}
    for key, default in DEFAULTS.items():
        value = new.get(key, _data[key])
        if isinstance(default, bool):
            value = bool(value)
        elif isinstance(default, float):
            try:
                value = float(value)
            except (TypeError, ValueError):
                errors.append(f"{LABELS[key]}: vul een getal in")
                continue
        elif isinstance(default, int):
            try:
                value = int(value)
            except (TypeError, ValueError):
                errors.append(f"{LABELS[key]}: vul een getal in")
                continue
        else:
            value = str(value).strip()
        s[key] = value
    if errors:
        return None, errors
    if not (re.match(r"^https?://\S+$", s["manual_url"]) or re.match(r"^/[\w./\-]*$", s["manual_url"])):
        errors.append("Handleiding: gebruik /handleiding/ (eigen handleiding) of een adres dat begint met http:// of https://")
    if not 1 <= s["port"] <= 65535:
        errors.append("Poort: kies een getal tussen 1 en 65535")
    if s["script_max_seconds"] < 0:
        errors.append("Maximale scripttijd: 0 of hoger")
    if not s["bind_host"]:
        errors.append("Luister op adres: vul bijvoorbeeld 127.0.0.1 in")
    for akey, ckey in LIMIT_KEYS.items():
        kind, _, hard, _, unit = config.LIMITS[ckey]
        ok_range = s[akey] <= hard if kind == "max" else s[akey] >= hard
        if not ok_range:
            errors.append(f"{LABELS[akey]}: dit mag niet {'hoger dan' if kind == 'max' else 'lager dan'} "
                          f"{hard:g} {unit} zijn (vaste grens)")
    if s["buzz_provider"] not in ("ollama", "mock"):
        errors.append("Buzz: kies ollama of mock")
    if not re.match(r"^https?://[\w.\-]+(:\d+)?/?$", s["buzz_ollama_url"]):
        errors.append("Buzz: het adres van Ollama moet er uitzien als http://127.0.0.1:11434")
    if not isinstance(s["buzz_port"], int) or isinstance(s["buzz_port"], bool) or not 1024 <= s["buzz_port"] <= 65535 \
            or s["buzz_port"] == s["port"]:
        errors.append("Buzz: kies een poort tussen 1024 en 65535 die niet gelijk is aan die van het paneel")
    for key, (lo, hi) in BUZZ_RANGES.items():
        if not lo <= s[key] <= hi:
            errors.append(f"{LABELS[key]}: kies een getal tussen {lo} en {hi}".replace(".", ","))
    if s["buzz_scene_min"] or s["buzz_scene_max"]:
        if not 1 <= s["buzz_scene_min"] <= s["buzz_scene_max"]:
            errors.append("Scenes: vul beide wachttijden in en de kortste mag niet langer zijn dan de langste (of laat beide op 0)")
    if s["buzz_sound_voice"] not in ("blips", "speech"):
        errors.append("Geluid: kies blipjes of voorleesstem")
    if s["buzz_scene_weights"] and not re.fullmatch(r"[a-z0-9\-]+=\d{1,3}(\.\d+)?(,[a-z0-9\-]+=\d{1,3}(\.\d+)?)*$", s["buzz_scene_weights"]):
        errors.append("Scenes: kans per scene is niet leesbaar (voorbeeld: dance=3,coffee=0)")
    elif s["buzz_scene_weights"] and any(float(p.split("=")[1]) > 100 for p in s["buzz_scene_weights"].split(",")):
        errors.append("Scenes: een kans is een getal van 0 tot 100")
    if not 0 <= s["buzz_activity"] <= 2:
        errors.append("Buzz: activiteit is een getal van 0 tot 2")
    if not 0 <= s["buzz_motion"] <= 1.5:
        errors.append("Buzz: beweging is een getal van 0 tot 1,5")
    if s["buzz_preset"] not in ("balanced", "calm", "playful"):
        errors.append("Buzz: kies gebalanceerd, rustig of speels")
    if not isinstance(s["buzz_hint_level"], int) or isinstance(s["buzz_hint_level"], bool) or not 0 <= s["buzz_hint_level"] <= 5:
        errors.append("Buzz: het hintniveau is een getal van 0 tot 5")
    if s["buzz_provider"] == "ollama" and not s["buzz_model"]:
        errors.append("Buzz: vul de naam van het model in")
    if s["limit_battery_takeoff_min"] <= s["limit_battery_min"]:
        errors.append("Opstijgen-vanaf moet hoger zijn dan landen-onder")
    if not re.fullmatch(r"[\w.\-/]+", s["scripts_dir"]) or ".." in s["scripts_dir"] or s["scripts_dir"].startswith("/"):
        errors.append("Map met scripts: gebruik een gewone mapnaam zonder '..'")
    return (s, errors) if errors else (s, [])


def save(new):
    s, errors = validate(new)
    if errors:
        return errors
    with _lock:
        _data.update(s)
        _write()
    _push()
    return []


def _write_preset(new_hash):
    preset = _read_json(PRESET_FILE)
    preset["password_hash"] = new_hash
    tmp = PRESET_FILE + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(preset, f, indent=2, ensure_ascii=False)
    os.replace(tmp, PRESET_FILE)


def set_password(password):
    if len(password) < MIN_PASSWORD:
        return f"Het wachtwoord moet minstens {MIN_PASSWORD} tekens hebben"
    new_hash = hash_password(password)
    with _lock:
        if _managed:
            try:
                _write_preset(new_hash)
            except OSError as e:
                return f"Opslaan mislukt: {e}"
            _data["password_hash"] = new_hash
        else:
            _data["password_hash"] = new_hash
            _write()
    _sessions.clear()
    return None


# ------------------------------------------------------------ sessies

def login(password):
    """Geeft (token, fout). Na meerdere foute pogingen is inloggen even geblokkeerd."""
    now = time.time()
    if now < _fails["until"]:
        return None, f"Te veel pogingen. Wacht {int(_fails['until'] - now) + 1} seconden."
    if has_password() and check_password_hash(_data["password_hash"], password):
        _fails.update(count=0, until=0.0)
        return new_session(), None
    _fails["count"] += 1
    if _fails["count"] >= LOCK_AFTER:
        _fails.update(count=0, until=now + LOCK_SECONDS)
    return None, "Wachtwoord klopt niet"


def new_session():
    token = secrets.token_urlsafe(32)
    _sessions[token] = time.time() + SESSION_SECONDS
    return token


def valid_session(token):
    exp = _sessions.get(token or "")
    if exp is None:
        return False
    if exp < time.time():
        _sessions.pop(token, None)
        return False
    return True


def end_session(token):
    _sessions.pop(token or "", None)


load()
