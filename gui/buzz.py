"""
Buzz: de AI-assistent van de Drone Coding Challenge, in het paneel.

Het figuurtje (web/vendor/buzz, uit github.com/dhrzwakenberg/dcc-buzz) praat via deze module met
Buzz Brain (vendor/buzz_brain, uit github.com/dhrzwakenberg/dcc-buzz-brain). Buzz Brain draait hier
in het paneel zelf, er is geen aparte server nodig. Het taalmodel komt van Ollama op deze laptop.

Routes (zie gui/api.py):
  GET  /api/buzz/status    staat Buzz aan, is Ollama er, welk model
  POST /api/buzz/ask       {"message", "context"} -> antwoord van Buzz
  POST /api/buzz/reset     nieuw gesprek
"""

import os
import sys
import threading
import uuid

import config
from gui import admin

VENDOR = os.path.join(config.ROOT, "vendor")
if VENDOR not in sys.path:
    sys.path.insert(0, VENDOR)

try:
    from buzz_brain import Brain, ConversationRequest
    from buzz_brain.providers import MockProvider, OllamaProvider
    IMPORT_ERROR = ""
except Exception as e:      # bijv. de map vendor/buzz_brain ontbreekt
    Brain = None
    IMPORT_ERROR = str(e)

MODES = ("casual", "educational", "coaching", "debugging", "reflection")
LIMITS = {"level": 60, "code": 7000, "console": 2000, "diagnostics": 1200, "drone_status": 500, "lesson": 120}

_lock = threading.Lock()
_brain = None
_brain_url = None
_session = None


def _get_brain():
    """Eén Brain voor het hele paneel. Opnieuw maken als het Ollama-adres is veranderd."""
    global _brain, _brain_url, _session
    url = admin.get("buzz_ollama_url")
    with _lock:
        if _brain is None or url != _brain_url:
            _brain = Brain(providers={"mock": MockProvider(), "ollama": OllamaProvider(url)})
            _brain_url = url
            _session = None
        if _session is None:
            _session = _brain.new_session()
        return _brain, _session


def status():
    """Of Buzz aan staat en of het model er is. Voor de pagina en de admin."""
    out = {"enabled": bool(admin.get("buzz_enabled")), "provider": admin.get("buzz_provider"),
           "model": admin.get("buzz_model"), "available": Brain is not None, "error": IMPORT_ERROR,
           "ollama": None, "models": []}
    if Brain is None or not out["enabled"] or out["provider"] != "ollama":
        return out
    try:
        brain, _ = _get_brain()
        # Ollama geeft per model een dict met o.a. "name", bijv. "qwen3.5:2b"
        out["models"] = [m["name"] if isinstance(m, dict) else str(m) for m in brain.providers["ollama"].models()]
        out["ollama"] = True
        if not has_model(out["model"], out["models"]):
            out["error"] = (f"Het model {out['model']} staat niet op deze laptop. "
                            f"Installeer het met: ollama pull {out['model']}")
    except Exception as e:
        out["ollama"] = False
        out["error"] = f"Ollama antwoordt niet ({e}). Staat Ollama aan op deze laptop?"
    return out


def has_model(wanted, names):
    """Staat het model erbij? "qwen3.5" zonder tag is hetzelfde als "qwen3.5:latest"."""
    def norm(n):
        n = (n or "").strip().lower()
        return n if ":" in n else n + ":latest"
    return norm(wanted) in {norm(n) for n in names}


def _clean_context(raw):
    ctx = {"course": "Drone Coding Challenge"}
    if isinstance(raw, dict):
        for key, limit in LIMITS.items():
            value = raw.get(key)
            if isinstance(value, str) and value.strip():
                ctx[key] = value[-limit:] if key in ("console", "diagnostics") else value[:limit]
    return ctx


def ask(message, context=None, mode=None):
    """Vraag aan Buzz. Geeft {"ok", "reply", "coaching", "fallback"} of {"ok": False, "error"}."""
    if Brain is None:
        return {"ok": False, "error": "Buzz Brain ontbreekt in deze versie van het paneel"}
    if not admin.get("buzz_enabled"):
        return {"ok": False, "error": "Buzz staat uit. Een beheerder zet hem aan op de admin-pagina."}
    message = (message or "").strip()
    if not message:
        return {"ok": False, "error": "Typ eerst een vraag"}
    ctx = _clean_context(context)
    if mode not in MODES:
        mode = "debugging" if ctx.get("diagnostics") else "casual"
    provider = admin.get("buzz_provider")
    settings = {"provider": provider, "model": admin.get("buzz_model") if provider == "ollama" else "buzz-mock"}
    try:
        request = ConversationRequest.parse({"message": message[:1000], "mode": mode, "language": "nl",
                                             "context": ctx, "settings": settings})
        brain, session = _get_brain()
        try:
            result = brain.respond(session, request, request_id=uuid.uuid4().hex)
        except KeyError:            # sessie verlopen: opnieuw beginnen
            reset()
            brain, session = _get_brain()
            result = brain.respond(session, request, request_id=uuid.uuid4().hex)
    except Exception as e:
        return {"ok": False, "error": f"Buzz kan nu niet antwoorden: {e}"}
    data = result.to_dict()
    return {"ok": True, "reply": data["reply"], "coaching": data.get("coaching"), "fallback": data.get("fallback")}


def reset():
    """Nieuw gesprek (bijv. bij een nieuwe student)."""
    global _session
    with _lock:
        if _brain is not None and _session is not None:
            try:
                _brain.reset_session(_session, close=True)
            except Exception:
                pass
        _session = None
