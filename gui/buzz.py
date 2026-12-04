"""
Buzz: de leerassistent van de Drone Coding Challenge, als losse component naast het paneel.

Het paneel is de gastheer en houdt de regie. Buzz is optioneel: ontbreekt hij, staat hij uit of antwoordt
hij niet, dan werken de editor, de telemetrie en de drones gewoon door.

  external/dcc-buzz         het figuurtje (github.com/dhrzwakenberg/dcc-buzz). Het paneel serveert src/ onder /buzz/.
  external/dcc-buzz-brain   het brein (github.com/dhrzwakenberg/dcc-buzz-brain). Draait als aparte lokale
                            service op 127.0.0.1; dit paneel start en stopt die en praat er via HTTP mee.

Beide mappen staan niet in deze repository. tools/buzz_installeren.sh haalt ze op, op de vastgezette versie
(external/BUZZ_VERSIES). Het taalmodel komt van Ollama op deze laptop.

Wat Buzz meekrijgt is beperkt en alleen-lezen: de vraag, de les en het onderdeel waar de student is, de status van
de drone, de console, de foutmeldingen en eerdere hints. Het script (en de geselecteerde regels) gaan alleen mee als de
student dat bij die vraag zelf aanvinkt. Buzz geeft tekst, een gevoel en een
gebaar terug en voert zelf niets uit: acties, scripts en vluchten blijven bij het paneel en de student.

Routes (zie gui/api.py):
  GET  /api/buzz/status    is Buzz geïnstalleerd en aan, antwoordt het brein, is het model er
  POST /api/buzz/ask       {"message", "context", "share_code"} -> antwoord van Buzz
  POST /api/buzz/reset     nieuw gesprek
  GET  /buzz/<bestand>     het figuurtje (alleen src/ van dcc-buzz)
"""

import json
import os
import shutil
import subprocess
import sys
import threading
import urllib.error
import urllib.request
import uuid

import config
from gui import admin

EXTERNAL = os.path.join(config.ROOT, "external")
CHARACTER_DIR = os.path.join(EXTERNAL, "dcc-buzz")
BRAIN_DIR = os.path.join(EXTERNAL, "dcc-buzz-brain")
LOG_FILE = os.path.join(config.DATA_DIR, "buzz_brain.log")

MODES = ("casual", "educational", "coaching", "debugging", "reflection")
# Hoeveel tekens van elk onderdeel Buzz hoogstens krijgt. Het script alleen met toestemming.
LIMITS = {"level": 60, "lesson": 120, "section": 160, "challenge": 500, "code": 7000, "selected_code": 1800,
          "console": 2000, "diagnostics": 1200, "drone_status": 500, "simulated_drone_status": 500}
CODE_KEYS = ("code", "selected_code")     # alleen met toestemming van de student
LIST_KEYS = {"previous_hints": (8, 220), "objectives": (8, 220)}
ASK_TIMEOUT = 130        # s: iets langer dan de 120 s die het brein zelf aan het model geeft
QUICK_TIMEOUT = 4        # s: voor status en sessies

_lock = threading.Lock()
_proc = None
_session = None
_started_with = None


# ------------------------------------------------------------ is het er?

def installed():
    """Staan het figuurtje en het brein op deze laptop?"""
    return (os.path.isfile(os.path.join(CHARACTER_DIR, "src", "buzz.js"))
            and os.path.isfile(os.path.join(BRAIN_DIR, "buzz_brain", "server.py")))


def python_for_brain():
    """Het brein heeft Python 3.12 of nieuwer nodig. Geeft het pad, of None."""
    if sys.version_info >= (3, 12):
        return sys.executable
    for name in ("python3.13", "python3.12"):
        path = shutil.which(name)
        if path:
            return path
    return None


def character_file(name):
    """Pad van een bestand uit dcc-buzz/src, of None. Blijft binnen die map."""
    root = os.path.realpath(os.path.join(CHARACTER_DIR, "src"))
    path = os.path.realpath(os.path.join(root, name))
    if os.path.commonpath([root, path]) != root or not os.path.isfile(path):
        return None
    return path


def usable():
    """Mag het paneel Buzz tonen? Aan in Admin en geïnstalleerd."""
    return bool(admin.get("buzz_enabled")) and installed()


# ------------------------------------------------------------ de service van het brein

def _base():
    return f"http://127.0.0.1:{int(admin.get('buzz_port'))}"


def start():
    """Start het brein als aparte lokale service. Mislukt het, dan gaat het paneel gewoon door."""
    global _proc, _started_with
    if not usable():
        return
    python = python_for_brain()
    if python is None:
        return
    key = (admin.get("buzz_port"), admin.get("buzz_ollama_url"))
    with _lock:
        if _proc is not None and _proc.poll() is None and _started_with == key:
            return
        _stop_locked()
        os.makedirs(config.DATA_DIR, exist_ok=True)
        try:
            log = open(LOG_FILE, "ab")
            _proc = subprocess.Popen(
                [python, "-m", "buzz_brain.server", "--port", str(int(admin.get("buzz_port"))),
                 "--character-dir", CHARACTER_DIR, "--ollama-url", admin.get("buzz_ollama_url")],
                cwd=BRAIN_DIR, stdin=subprocess.DEVNULL, stdout=log, stderr=log)
            _started_with = key
        except OSError:
            _proc = None


def _stop_locked():
    global _proc, _session
    _session = None
    if _proc is not None:
        if _proc.poll() is None:
            _proc.terminate()
            try:
                _proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                _proc.kill()
        _proc = None


def stop():
    with _lock:
        _stop_locked()


# ------------------------------------------------------------ praten met het brein

def _call(method, path, payload=None, timeout=QUICK_TIMEOUT):
    """JSON naar het brein. Geeft (statuscode, antwoord) of gooit OSError/ValueError."""
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(_base() + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"} if data is not None else {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except ValueError:
            return e.code, {}


def _new_session():
    global _session
    status, data = _call("POST", "/api/sessions", {})
    if status != 201 or "session_id" not in data:
        raise OSError("Het brein maakte geen sessie")
    _session = data["session_id"]
    return _session


def has_model(wanted, names):
    """Staat het model erbij? "qwen3.5" zonder tag is hetzelfde als "qwen3.5:latest"."""
    def norm(n):
        n = (n or "").strip().lower()
        return n if ":" in n else n + ":latest"
    return norm(wanted) in {norm(n) for n in names}


def _model_names(models):
    # Ollama geeft per model een dict met o.a. "name", bijv. "qwen3.5:2b"
    return [m.get("name", "") if isinstance(m, dict) else str(m) for m in models]


def behavior():
    """Alle gedragsinstellingen uit Admin, zonder het voorvoegsel buzz_ (voor de pagina)."""
    out = {}
    for key in admin.DEFAULTS:
        if key.startswith("buzz_") and key not in ("buzz_enabled", "buzz_provider", "buzz_model", "buzz_ollama_url",
                                                   "buzz_port", "buzz_hint_level"):
            out[key[5:]] = admin.get(key)
    return out


def status():
    """Voor de pagina en de admin: is Buzz geïnstalleerd, aan, en antwoordt het brein?"""
    out = {"enabled": bool(admin.get("buzz_enabled")), "installed": installed(), "provider": admin.get("buzz_provider"),
           "model": admin.get("buzz_model"), "preset": admin.get("buzz_preset"),
           "behavior": behavior(),
           "available": False, "error": "", "ollama": None, "models": []}
    out["usable"] = out["enabled"] and out["installed"]
    if not out["installed"]:
        out["error"] = "Buzz is niet geïnstalleerd op deze laptop. Draai: bash tools/buzz_installeren.sh"
        return out
    if python_for_brain() is None:
        out["error"] = "Buzz Brain heeft Python 3.12 of nieuwer nodig (Ubuntu 24.04)."
        return out
    if not out["enabled"]:
        return out
    try:
        code, health = _call("GET", "/api/health")
    except (OSError, ValueError):
        start()                                  # misschien nog niet gestart of net herstart
        out["error"] = "Het brein van Buzz start nog op of antwoordt niet. Probeer het zo opnieuw."
        return out
    if code != 200:
        out["error"] = "Het brein van Buzz gaf een fout terug."
        return out
    out["available"] = bool(health.get("character_ready", True))
    if out["provider"] == "ollama":
        ollama = health.get("ollama", {})
        out["ollama"] = bool(ollama.get("available"))
        out["models"] = _model_names(ollama.get("models", []))
        if not out["ollama"]:
            out["error"] = f"Ollama antwoordt niet ({ollama.get('error', 'onbekend')}). Staat Ollama aan op deze laptop?"
        elif not has_model(out["model"], out["models"]):
            out["error"] = (f"Het model {out['model']} staat niet op deze laptop. "
                            f"Installeer het met: ollama pull {out['model']}")
    return out


def clean_context(raw, share_code=False):
    """Alleen bekende velden, afgekapt. Het script alleen als de student het meegeeft."""
    ctx = {"course": "Drone Coding Challenge", "allowed_hint_level": int(admin.get("buzz_hint_level"))}
    if isinstance(raw, dict):
        for key, limit in LIMITS.items():
            if key in CODE_KEYS and not share_code:
                continue
            value = raw.get(key)
            if isinstance(value, str) and value.strip():
                ctx[key] = value[-limit:] if key in ("console", "diagnostics") else value[:limit]
        for key, (count, size) in LIST_KEYS.items():
            value = raw.get(key)
            if isinstance(value, list):
                items = [v.strip()[:size] for v in value if isinstance(v, str) and v.strip()]
                if items:
                    ctx[key] = items[-count:]
        line = raw.get("cursor_line")
        if share_code and isinstance(line, int) and not isinstance(line, bool) and 1 <= line <= 100000:
            ctx["cursor_line"] = line
    return ctx


def ask(message, context=None, mode=None, share_code=False):
    """Vraag aan Buzz. Geeft {"ok", "reply", "coaching", "fallback"} of {"ok": False, "error"}."""
    if not installed():
        return {"ok": False, "error": "Buzz is niet geïnstalleerd op deze laptop"}
    if not admin.get("buzz_enabled"):
        return {"ok": False, "error": "Buzz staat uit. Een beheerder zet hem aan op de admin-pagina."}
    message = (message or "").strip()
    if not message:
        return {"ok": False, "error": "Typ eerst een vraag"}
    ctx = clean_context(context, bool(share_code))
    if mode not in MODES:
        mode = "debugging" if ctx.get("diagnostics") else "casual"
    provider = admin.get("buzz_provider")
    request = {"message": message[:1000], "mode": mode, "language": "nl", "preset": admin.get("buzz_preset"), "context": ctx,
               "settings": {"provider": provider, "model": admin.get("buzz_model") if provider == "ollama" else "buzz-mock"}}
    for attempt in (1, 2):
        try:
            with _lock:
                session = _session or _new_session()
            code, data = _call("POST", f"/api/sessions/{session}/messages",
                               {"id": uuid.uuid4().hex, "request": request}, timeout=ASK_TIMEOUT)
        except (OSError, ValueError):
            if attempt == 1:
                start()
            return {"ok": False, "error": "Buzz kan nu niet antwoorden. Het brein draait niet of reageert niet. "
                                          "De rest van het paneel werkt gewoon."}
        if code == 404 and attempt == 1:             # sessie verlopen: opnieuw beginnen
            reset()
            continue
        break
    if code != 200:
        return {"ok": False, "error": f"Buzz kan nu niet antwoorden: {data.get('error', 'onbekende fout')}"}
    return {"ok": True, "reply": data["reply"], "coaching": data.get("coaching"), "fallback": data.get("fallback")}


def reset():
    """Nieuw gesprek (bijv. bij een nieuwe student)."""
    global _session
    with _lock:
        session, _session = _session, None
    if session:
        try:
            _call("POST", f"/api/sessions/{session}/reset", {"close": True})
        except (OSError, ValueError):
            pass
