"""
De dronehulp: een chat met een lokale LLM via Ollama.

Alles hier geeft een nette melding terug, nooit een foutpagina:
  staat de assistent uit      -> notice "off"
  Ollama niet bereikbaar      -> notice "unreachable"
  model niet geïnstalleerd    -> notice "no_model"
De browser toont dat als gewoon bericht in het chatvenster.
"""

import asyncio
import os
import re

import aiohttp

import config
from gui import admin

KNOWLEDGE_DIR = os.path.join(config.ROOT, "knowledge")
KNOWLEDGE_MAX = 4000       # tekens kennis die per vraag worden meegegeven
KNOWLEDGE_CHUNKS = 3

MAX_MESSAGES = 20
MAX_CHARS = 4000

NOTICES = {
    "off": "Ik slaap nog. De assistent staat uit. Een beheerder kan hem aanzetten op de admin-pagina.",
    "no_model": "Ik ben aangezet, maar er is nog geen model ingesteld. Vul de modelnaam in op de admin-pagina.",
    "unreachable": "Ik kan mijn brein (Ollama) nu niet bereiken. Controleer op de admin-pagina het adres en "
                   "of Ollama draait, en probeer het daarna nog eens.",
    "timeout": "Dit duurt te lang. Probeer een kortere vraag, of verhoog de time-out op de admin-pagina.",
    "model_missing": "Ollama draait, maar dit model is niet geïnstalleerd. Installeer het met "
                     "'ollama pull {model}' of kies een ander model op de admin-pagina.",
    "bad_reply": "Ik kreeg een antwoord waar ik niets mee kan. Probeer het nog eens.",
}


def base_url(cfg):
    host = cfg["ollama_host"]
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"             # IPv6
    return f"http://{host}:{cfg['ollama_port']}"


def _notice(code, **kw):
    return {"ok": False, "notice": code, "message": NOTICES[code].format(**kw)}


def _chunks():
    """Alle stukjes kennis (per kopje) uit knowledge/*.md."""
    out = []
    if not os.path.isdir(KNOWLEDGE_DIR):
        return out
    for name in sorted(os.listdir(KNOWLEDGE_DIR)):
        if not name.endswith(".md"):
            continue
        try:
            with open(os.path.join(KNOWLEDGE_DIR, name), encoding="utf-8") as f:
                text = f.read()
        except OSError:
            continue
        for part in re.split(r"(?m)^(?=## )", text):
            if part.strip() and not part.strip().startswith("# "):
                out.append(part.strip())
            elif part.strip().startswith("# ") and "\n## " not in part:
                out.append(part.strip())
    return out


def relevant_knowledge(question):
    """De stukjes kennis die het best bij de vraag passen (eenvoudig zoeken op woorden)."""
    words = {w for w in re.findall(r"\w+", question.lower()) if len(w) > 3}
    scored = []
    for chunk in _chunks():
        low = chunk.lower()
        score = sum(low.count(w) for w in words)
        if score:
            scored.append((score, chunk))
    scored.sort(key=lambda x: -x[0])
    text = ""
    for _, chunk in scored[:KNOWLEDGE_CHUNKS]:
        if len(text) + len(chunk) > KNOWLEDGE_MAX:
            break
        text += chunk + "\n\n"
    return text.strip()


def system_prompt(cfg, question):
    prompt = cfg["ollama_system_prompt"]
    if cfg.get("assistant_use_knowledge"):
        know = relevant_knowledge(question)
        if know:
            prompt += ("\n\nKennis over deze drone en dit paneel (gebruik alleen dit en je eigen kennis over "
                       "Crazyflie; verzin niets):\n" + know)
    return prompt


def clean_messages(messages):
    out = []
    for m in (messages or [])[-MAX_MESSAGES:]:
        if isinstance(m, dict) and m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str):
            text = m["content"].strip()[:MAX_CHARS]
            if text:
                out.append({"role": m["role"], "content": text})
    return out


async def installed_models(cfg):
    """Namen van de modellen die Ollama heeft, of [] als hij niet antwoordt."""
    try:
        timeout = aiohttp.ClientTimeout(total=4, connect=2)
        async with aiohttp.ClientSession(timeout=timeout) as s:
            async with s.get(base_url(cfg) + "/api/tags") as r:
                data = await r.json(content_type=None)
        return [m.get("name", "") for m in (data or {}).get("models", []) if m.get("name")]
    except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError):
        return []


async def warm_up():
    """Laadt het model alvast in het geheugen, zodat de eerste vraag niet lang duurt."""
    cfg = admin.public_settings()
    if not cfg["assistant_enabled"]:
        return
    models = await installed_models(cfg)
    wanted = (cfg["ollama_model"] or "").strip()
    if not models:
        return
    model = wanted if (wanted in models or f"{wanted}:latest" in models) else models[0]
    try:
        timeout = aiohttp.ClientTimeout(total=180, connect=3)
        async with aiohttp.ClientSession(timeout=timeout) as s:
            async with s.post(base_url(cfg) + "/api/generate",
                              json={"model": model, "keep_alive": "30m", "prompt": ""}) as r:
                await r.read()
    except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
        pass


async def chat(messages):
    cfg = admin.public_settings()
    if not cfg["assistant_enabled"]:
        return _notice("off")
    # Staat het ingestelde model er niet (of is er geen ingesteld), maar heeft Ollama wel een ander
    # model, dan gebruiken we dat. Zo werkt de hulp ook zonder dat iemand de naam hoeft in te vullen.
    models = await installed_models(cfg)
    wanted = (cfg["ollama_model"] or "").strip()
    if models and wanted not in models and f"{wanted}:latest" not in models:
        cfg["ollama_model"] = models[0]
    if not cfg["ollama_model"]:
        return _notice("no_model")
    msgs = clean_messages(messages)
    if not msgs or msgs[-1]["role"] != "user":
        return {"ok": False, "notice": "empty", "message": "Stel me een vraag over de drone."}
    body = {"model": cfg["ollama_model"], "stream": False, "keep_alive": "30m",
            "options": {"num_ctx": 3072, "num_predict": 350, "temperature": 0.3},
            "messages": [{"role": "system", "content": system_prompt(cfg, msgs[-1]["content"])}] + msgs}
    timeout = aiohttp.ClientTimeout(total=cfg["ollama_timeout"], connect=5)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as s:
            async with s.post(base_url(cfg) + "/api/chat", json=body) as r:
                if r.status == 404:
                    return _notice("model_missing", model=cfg["ollama_model"])
                if r.status >= 400:
                    return _notice("unreachable")
                data = await r.json(content_type=None)
    except asyncio.TimeoutError:
        return _notice("timeout")
    except (aiohttp.ClientError, OSError):
        return _notice("unreachable")
    reply = ((data or {}).get("message") or {}).get("content")
    if not isinstance(reply, str) or not reply.strip():
        return _notice("bad_reply")
    return {"ok": True, "reply": reply.strip()}


async def test(overrides=None):
    """Verbinding testen met de ingevulde (nog niet opgeslagen) waarden."""
    cfg = admin.public_settings()
    cfg.update({k: v for k, v in (overrides or {}).items() if k in ("ollama_host", "ollama_port", "ollama_model")})
    try:
        cfg["ollama_port"] = int(cfg["ollama_port"])
    except (TypeError, ValueError):
        return {"ok": False, "message": "De poort moet een getal zijn."}
    timeout = aiohttp.ClientTimeout(total=8, connect=4)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as s:
            async with s.get(base_url(cfg) + "/api/tags") as r:
                if r.status >= 400:
                    return {"ok": False, "message": f"Ollama antwoordde met fout {r.status}."}
                data = await r.json(content_type=None)
    except asyncio.TimeoutError:
        return {"ok": False, "message": f"Geen antwoord van {cfg['ollama_host']}:{cfg['ollama_port']} (time-out)."}
    except (aiohttp.ClientError, OSError):
        return {"ok": False, "message": f"Ollama niet bereikbaar op {cfg['ollama_host']}:{cfg['ollama_port']}. "
                                        "Draait Ollama? Probeer 'ollama serve'."}
    models = sorted(m.get("name", "") for m in (data or {}).get("models", []))
    wanted = (cfg.get("ollama_model") or "").strip()
    if not wanted:
        return {"ok": True, "models": models,
                "message": "Ollama bereikbaar. Kies een modelnaam" + (f" (beschikbaar: {', '.join(models)})." if models else ".")}
    found = wanted in models or f"{wanted}:latest" in models
    if not found:
        return {"ok": False, "models": models,
                "message": f"Ollama is bereikbaar, maar model '{wanted}' is niet geïnstalleerd."
                           + (f" Beschikbaar: {', '.join(models)}." if models else " Er zijn nog geen modellen.")}
    return {"ok": True, "models": models, "message": f"Verbinding goed. Model '{wanted}' is beschikbaar."}
