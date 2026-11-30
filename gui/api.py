"""
Extra http-routes: scripts, admin, handleiding-knop en de dronehulp.

  GET  /api/public                  wat de pagina nodig heeft (handleiding-URL, assistent aan/uit)
  GET/PUT/DELETE /api/scripts...    scripts lezen, opslaan, verwijderen
  POST /api/scripts/run | stop      script starten of stoppen
  POST /api/assistant/chat          vraag aan de dronehulp
  /api/admin/...                    inloggen en alle systeeminstellingen (alleen met wachtwoord)
"""

import asyncio
import json
import os
import re
import signal
from urllib.parse import urlparse

import aiohttp
from aiohttp import web

import config
from core import route_file
from core.errors import explain
from gui import admin, assistant, cleanstart
from gui import scripts as scripts_mod

COOKIE = "cf_admin"
LOOPBACK = {"localhost", "127.0.0.1", "[::1]", "::1"}


def ok(**kw):
    return web.json_response({"ok": True, **kw})


def fail(message, status=200, **kw):
    return web.json_response({"ok": False, "error": message, **kw}, status=status)


async def body(request):
    try:
        data = await request.json()
    except ValueError:
        raise web.HTTPBadRequest(text="Ongeldige gegevens")
    if not isinstance(data, dict):
        raise web.HTTPBadRequest(text="Ongeldige gegevens")
    return data


def hostname(value):
    value = (value or "").strip().lower()
    if value.startswith("["):
        return value.split("]")[0] + "]"
    return value.split(":")[0]


@web.middleware
async def security(request, handler):
    """Beschermt tegen andere websites die in jouw browser dit panel proberen te bedienen:
    - bij luisteren op localhost alleen aanvragen met een localhost-adres (tegen DNS-rebinding)
    - schrijvende aanvragen en de websocket alleen vanaf dezelfde pagina (Origin)."""
    if admin.get("bind_host") in ("127.0.0.1", "localhost", "::1"):
        if hostname(request.headers.get("Host")) not in LOOPBACK:
            return web.Response(status=403, text="Alleen bereikbaar via localhost")
    origin = request.headers.get("Origin")
    if origin and (request.method not in ("GET", "HEAD", "OPTIONS") or request.path == "/ws"):
        if origin.split("://", 1)[-1].lower() != request.headers.get("Host", "").lower():
            return web.Response(status=403, text="Verzoek van een andere website geweigerd")
    return await handler(request)


def is_admin(request):
    return admin.valid_session(request.cookies.get(COOKIE))


def require_admin(request):
    if not is_admin(request):
        raise web.HTTPUnauthorized(text=json.dumps({"ok": False, "error": "Log eerst in als admin"}),
                                   content_type="application/json")


# ------------------------------------------------------------ openbaar

async def public(request):
    return web.json_response({
        "manual_url": admin.get("manual_url"),
        "manual_proxied": manual_allowed(admin.get("manual_url")),
        "fullscreen": bool(admin.get("fullscreen")),
        "boot": cleanstart.token(),
        "assistant_enabled": admin.get("assistant_enabled"),
    })


# ------------------------------------------------------------ handleiding in het zijpaneel

MANUAL_HOSTS = ("www.bitcraze.io", "bitcraze.io")
MANUAL_MAX_BYTES = 6 * 1024 * 1024
# Wordt in de pagina gezet: klikken op een Bitcraze-link blijft in het zijpaneel.
MANUAL_SCRIPT = """<script>document.addEventListener('contextmenu',function(e){e.preventDefault()});document.addEventListener('click',function(e){var a=e.target.closest&&e.target.closest('a[href]');
if(!a||e.defaultPrevented)return;var u;try{u=new URL(a.href)}catch(x){return}
if(u.protocol!=='https:'||(u.hostname!=='www.bitcraze.io'&&u.hostname!=='bitcraze.io'))return;
if(u.hash&&u.href.split('#')[0]===document.baseURI.split('#')[0])return;
e.preventDefault();location.href=new URL('/manual-proxy',location.href).href+'?url='+encodeURIComponent(u.href)},true)</script>"""


def manual_allowed(url):
    p = urlparse(url)
    return p.scheme == "https" and p.hostname in MANUAL_HOSTS and not p.username


async def manual_proxy(request):
    """
    Haalt een pagina van bitcraze.io op en geeft hem terug zonder de headers die inbedden blokkeren.
    Alleen bitcraze.io. De pagina draait in het zijpaneel in een afgeschermd iframe (sandbox),
    dus de scripts van die site kunnen niets met dit paneel doen.
    """
    url = request.query.get("url", "")
    if not manual_allowed(url):
        return web.Response(status=400, text="Alleen pagina's van bitcraze.io", content_type="text/plain")
    headers = {"Content-Security-Policy": "sandbox allow-scripts allow-popups", "Cache-Control": "max-age=600"}
    try:
        timeout = aiohttp.ClientTimeout(total=15)
        async with aiohttp.ClientSession(timeout=timeout) as http:
            async with http.get(url, headers={"User-Agent": "Mozilla/5.0 CrazyfliePanel"}) as r:
                if not manual_allowed(str(r.url)):
                    return web.Response(status=400, text="Doorverwezen naar een andere site", content_type="text/plain")
                body = await r.content.read(MANUAL_MAX_BYTES + 1)
                ctype = r.headers.get("Content-Type", "text/html")
                final = str(r.url)
    except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
        page = ("<!doctype html><meta charset=utf-8><body style='font:15px sans-serif;padding:20px'>"
                "<p><b>De handleiding is niet bereikbaar.</b></p>"
                "<p>Heeft deze laptop internet? Probeer het later opnieuw.</p>")
        return web.Response(status=502, text=page, content_type="text/html", headers=headers)
    if len(body) > MANUAL_MAX_BYTES:
        return web.Response(status=502, text="Pagina te groot", content_type="text/plain")
    if "html" in ctype.lower():
        text = body.decode("utf-8", "replace")
        base = f'<base href="{final}">'
        if re.search(r"<head[^>]*>", text, re.I):
            text = re.sub(r"(<head[^>]*>)", lambda m: m.group(1) + base, text, count=1, flags=re.I)
        else:
            text = base + text
        text = text.replace("</body>", MANUAL_SCRIPT + "</body>", 1) if "</body>" in text else text + MANUAL_SCRIPT
        return web.Response(text=text, content_type="text/html", charset="utf-8", headers=headers)
    return web.Response(body=body, content_type=ctype.split(";")[0], headers=headers)


# ------------------------------------------------------------ eigen route (waypoints)

async def route_get(request):
    return web.json_response({"points": route_file.load(), "max": route_file.MAX_POINTS,
                              "cage": config.CAGE_RANGE})


async def route_post(request):
    data = await body(request)
    error = route_file.save(data.get("points"), config.CAGE_RANGE)
    if error:
        return fail(error)
    return web.json_response({"ok": True, "points": route_file.load()})


# ------------------------------------------------------------ scripts

def runner(request):
    return request.app["scripts"]


async def scripts_list(request):
    r = runner(request)
    return web.json_response({"scripts": r.list(), **r.status()})


async def script_get(request):
    try:
        return web.json_response({"name": request.match_info["name"],
                                  "code": runner(request).read(request.match_info["name"])})
    except scripts_mod.ScriptError as e:
        return fail(str(e), 404)


async def script_put(request):
    data = await body(request)
    try:
        runner(request).save(request.match_info["name"], data.get("code", ""))
    except scripts_mod.ScriptError as e:
        return fail(str(e))
    return ok()


async def script_delete(request):
    try:
        runner(request).delete(request.match_info["name"])
    except scripts_mod.ScriptError as e:
        return fail(str(e))
    return ok()


async def script_run(request):
    data = await body(request)
    r = runner(request)
    name = data.get("name", "")
    try:
        if isinstance(data.get("code"), str):
            r.save(name, data["code"])           # altijd het scherm uitvoeren, niet een oude versie
        return web.json_response(await r.start(name, bool(data.get("free_radio"))))
    except scripts_mod.ScriptError as e:
        return fail(str(e))


async def script_stop(request):
    await runner(request).stop()
    return ok()


# ------------------------------------------------------------ dronehulp

async def assistant_chat(request):
    data = await body(request)
    return web.json_response(await assistant.chat(data.get("messages")))


# ------------------------------------------------------------ admin

async def admin_status(request):
    return web.json_response({"has_password": admin.has_password(), "logged_in": is_admin(request),
                              "managed": admin.managed()})


def _login_response(token):
    resp = ok()
    resp.set_cookie(COOKIE, token, httponly=True, samesite="Strict", path="/",
                    max_age=admin.SESSION_SECONDS)
    return resp


async def admin_setup(request):
    """Eerste keer: wachtwoord kiezen. Kan alleen zolang er nog geen wachtwoord is."""
    if admin.has_password():
        return fail("Er is al een wachtwoord ingesteld", 403)
    data = await body(request)
    error = admin.set_password(str(data.get("password", "")))
    if error:
        return fail(error)
    return _login_response(admin.new_session())


async def admin_login(request):
    data = await body(request)
    token, error = admin.login(str(data.get("password", "")))
    if error:
        await asyncio.sleep(0.8)              # maakt gokken traag
        return fail(error, 401)
    return _login_response(token)


async def admin_logout(request):
    admin.end_session(request.cookies.get(COOKIE))
    resp = ok()
    resp.del_cookie(COOKIE, path="/")
    return resp


async def admin_password(request):
    require_admin(request)
    data = await body(request)
    token, error = admin.login(str(data.get("old", "")))
    if error:
        return fail("Het huidige wachtwoord klopt niet")
    error = admin.set_password(str(data.get("new", "")))
    if error:
        return fail(error)
    return _login_response(admin.new_session())


async def admin_shutdown(request):
    """Het hele paneel afsluiten. Dit kan alleen hier, met het admin-wachtwoord."""
    require_admin(request)
    hub = request.app["hub"]
    if hub.busy():
        return fail("Er vliegt nog een drone. Laat eerst alle drones landen.")
    if request.app["scripts"].running():
        return fail("Er draait nog een script. Stop dat eerst.")
    hub.log("Afsluiten via de admin-pagina", "warn")

    def stop():
        os.kill(os.getpid(), signal.SIGINT)      # netjes afsluiten: drones landen, verbindingen dicht
    asyncio.get_running_loop().call_later(0.5, stop)
    return ok()


async def admin_get(request):
    require_admin(request)
    return web.json_response({"settings": admin.public_settings(), "labels": admin.LABELS,
                              "defaults_prompt": admin.DEFAULT_PROMPT})


async def admin_post(request):
    require_admin(request)
    data = await body(request)
    errors = admin.save(data)
    if not errors:
        from gui.server import broadcast       # de plafonds zijn veranderd: pagina's krijgen de nieuwe waarden
        hub = request.app["hub"]
        for note in admin.limit_notes:
            hub.log(f"Grens van Admin: {note}", "warn")
        await broadcast(request.app, json.dumps(hub.config_message()))
    return web.json_response({"ok": not errors, "errors": errors})


async def admin_drones_get(request):
    require_admin(request)
    return web.json_response({"drones": config.current_settings()["drones"]})


async def admin_drones_post(request):
    """Alleen het radio-adres per drone wijzigen (de rest blijft zoals het is)."""
    require_admin(request)
    data = await body(request)
    hub = request.app["hub"]
    new = config.current_settings()
    uris = {d.get("name"): str(d.get("uri", "")).strip() for d in data.get("drones", [])}
    for d in new["drones"]:
        if d["name"] in uris and uris[d["name"]]:
            d["uri"] = uris[d["name"]]
    errors = hub.save_settings(new)
    return web.json_response({"ok": not errors, "errors": errors})


async def admin_assistant_test(request):
    require_admin(request)
    data = await body(request)
    return web.json_response(await assistant.test(data))


def setup_routes(app):
    r = app.router
    r.add_get("/api/public", public)
    r.add_get("/manual-proxy", manual_proxy)
    r.add_get("/api/route", route_get)
    r.add_post("/api/route", route_post)
    r.add_get("/api/scripts", scripts_list)
    r.add_get("/api/scripts/{name}", script_get)
    r.add_put("/api/scripts/{name}", script_put)
    r.add_delete("/api/scripts/{name}", script_delete)
    r.add_post("/api/script-run", script_run)
    r.add_post("/api/script-stop", script_stop)
    r.add_post("/api/assistant/chat", assistant_chat)
    r.add_get("/api/admin/status", admin_status)
    r.add_post("/api/admin/setup", admin_setup)
    r.add_post("/api/admin/login", admin_login)
    r.add_post("/api/admin/logout", admin_logout)
    r.add_post("/api/admin/password", admin_password)
    r.add_post("/api/admin/shutdown", admin_shutdown)
    r.add_get("/api/admin/settings", admin_get)
    r.add_post("/api/admin/settings", admin_post)
    r.add_get("/api/admin/drones", admin_drones_get)
    r.add_post("/api/admin/drones", admin_drones_post)
    r.add_post("/api/admin/assistant-test", admin_assistant_test)
    r.add_get("/admin", admin_page)


async def admin_page(request):
    return web.FileResponse(os.path.join(config.ROOT, "web", "admin.html"),
                            headers={"Cache-Control": "no-cache"})
