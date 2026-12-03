"""
Extra http-routes: scripts, admin, handleiding-knop.

  GET  /api/public                  wat de pagina nodig heeft (handleiding-URL)
  GET/PUT/DELETE /api/scripts...    scripts lezen, opslaan, verwijderen
  POST /api/scripts/run | stop      script starten of stoppen
  /api/admin/...                    inloggen en alle systeeminstellingen (alleen met wachtwoord)
"""

import asyncio
import json
import os
import re
import signal
import subprocess
from urllib.parse import urlparse

import aiohttp
from aiohttp import web

import config
from gui import admin, buzz, cleanstart, lessons, manual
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

# ------------------------------------------------------------ Buzz (AI-assistent)

async def buzz_status(request):
    loop = asyncio.get_running_loop()
    return web.json_response(await loop.run_in_executor(None, buzz.status))


async def buzz_ask(request):
    data = await body(request)
    loop = asyncio.get_running_loop()
    result = await loop.run_in_executor(None, buzz.ask, data.get("message"), data.get("context"), data.get("mode"),
                                        data.get("share_code") is True)
    return web.json_response(result)


async def buzz_file(request):
    """Het figuurtje van Buzz (src/ van dcc-buzz), alleen als het op deze laptop staat en aan is."""
    path = buzz.character_file(request.match_info["name"]) if buzz.usable() else None
    if path is None:
        raise web.HTTPNotFound()
    return web.FileResponse(path, headers={"Cache-Control": "no-cache"})


async def buzz_reset(request):
    buzz.reset()
    return web.json_response({"ok": True})


async def version_info(request):
    import version
    return web.json_response(version.info())


async def public(request):
    return web.json_response({
        "manual_url": admin.get("manual_url"),
        "manual_proxied": manual_allowed(admin.get("manual_url")),
        "fullscreen": bool(admin.get("fullscreen")),
        "boot": cleanstart.token(),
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


async def handleiding(request):
    """De eigen handleiding (map handleiding/), ook zonder internet."""
    status, ctype, body = manual.page(request.match_info.get("name") or "index.md", request.query.get("thema", "dark"))
    if isinstance(body, str):
        body = body.encode("utf-8")
    return web.Response(status=status, body=body, content_type=ctype, charset="utf-8" if ctype.startswith("text") else None,
                        headers={"Cache-Control": "no-cache"})


async def handleiding_image(request):
    status, ctype, body = manual.page("afbeeldingen/" + request.match_info["name"])
    return web.Response(status=status, body=body, content_type=ctype, headers={"Cache-Control": "no-cache"})


async def help_map(request):
    return web.json_response(manual.help_map(), headers={"Cache-Control": "no-cache"})


async def lessons_list(request):
    return web.json_response({"lessons": lessons.list_lessons()}, headers={"Cache-Control": "no-cache"})


async def lessons_image(request):
    found = lessons.image(request.match_info["name"])
    if found is None:
        return web.Response(status=404, text="geen plaatje")
    return web.Response(body=found[1], content_type=found[0], headers={"Cache-Control": "no-cache"})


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
        return web.json_response(await r.start(name, bool(data.get("free_radio")), bool(data.get("simulate")),
                                               str(data.get("world") or "doos")))
    except scripts_mod.ScriptError as e:
        return fail(str(e))


async def script_stop(request):
    await runner(request).stop()
    return ok()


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


_refreshing = False


async def _run(*cmd, timeout=10):
    """Commando uitvoeren; geeft (returncode, uitvoer) terug. (None, tekst) als het niet lukt."""
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd, cwd=config.ROOT, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    except OSError as e:
        return None, str(e)
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout)
    except asyncio.TimeoutError:
        proc.kill()
        return None, "duurde te lang"
    return proc.returncode, out.decode(errors="replace").strip()


async def _can_power_off():
    """Mag het paneel de laptop uitzetten zonder wachtwoord? (polkit-regel uit deploy/50-crazyflie-panel.rules)"""
    code, out = await _run("busctl", "call", "org.freedesktop.login1", "/org/freedesktop/login1",
                           "org.freedesktop.login1.Manager", "CanPowerOff")
    return code == 0 and '"yes"' in out


async def admin_refresh(request):
    """
    Einde van de les: nieuwste versie van GitHub ophalen, alles wissen (instellingen, vluchten, eigen
    scripts) en de laptop uitzetten. Eerst ophalen, dan pas wissen: lukt het ophalen niet (geen internet),
    dan blijft alles staan, tenzij de docent kiest voor "zonder bijwerken" (offline: true).
    Wissen gebeurt nu meteen en voor de zekerheid nog een keer bij de volgende start.
    Kan het paneel de laptop niet uitzetten, dan herstart het alleen zichzelf.
    """
    global _refreshing
    require_admin(request)
    data = await body(request)
    offline = bool(data.get("offline"))
    hub = request.app["hub"]
    if hub.busy():
        return fail("Er vliegt nog een drone. Laat eerst alle drones landen.")
    if request.app["scripts"].running():
        return fail("Er draait nog een script. Stop dat eerst.")
    script = os.path.join(config.ROOT, "update.sh")
    if os.name != "posix" or not os.path.exists(script):
        return fail("Dit kan alleen op de Ubuntu-laptops (update.sh ontbreekt of dit is geen Linux).")
    if _refreshing:
        return fail("Dit is al bezig.")
    _refreshing = True
    try:
        version = ""
        branch = "main"
        if not offline:
            hub.log("Wissen en bijwerken via de admin-pagina: nieuwste versie ophalen…", "warn", popup=False)
            code, name = await _run("git", "rev-parse", "--abbrev-ref", "HEAD")
            if code == 0 and name and name != "HEAD":
                branch = name
            code, out = await _run("bash", script, branch, "--from-panel", timeout=180)
            lines = out.splitlines()
            if code != 0:
                hub.log("Bijwerken mislukt, er is niets gewist", "error", popup=False)
                why = "Het ophalen duurde te lang." if code is None else "\n".join(lines[-8:])
                return fail("Bijwerken mislukt, er is niets gewist.\n" + why, can_offline=True)
            version = lines[-1] if lines else ""
        cleanstart.wipe()
        cleanstart.request_wipe()
        power_off = await _can_power_off()
        cleanstart.EXIT_CODE = 3          # niet 0: lukt uitzetten niet, dan start systemd het paneel opnieuw
        if power_off:
            hub.log("Alles gewist" + ("" if offline else " en bijgewerkt") + ", de laptop gaat uit", "warn", popup=False)
        else:
            hub.log("Alles gewist" + ("" if offline else " en bijgewerkt") +
                    ". Uitzetten mag het paneel niet, het herstart alleen", "warn", popup=False)
        under_service = bool(os.environ.get("INVOCATION_ID"))
        loop = asyncio.get_running_loop()

        def stop():
            if power_off:
                # systemd stopt eerst het paneel netjes (drones landen) en zet dan de laptop uit
                subprocess.Popen(["systemctl", "poweroff", "--no-ask-password", "--check-inhibitors=no"], cwd=config.ROOT,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                os.kill(os.getpid(), signal.SIGINT)
        loop.call_later(1.5, stop)
        return ok(version=version, service=under_service, branch=branch, power_off=power_off, offline=offline)
    finally:
        _refreshing = False


async def admin_get(request):
    require_admin(request)
    return web.json_response({"settings": admin.public_settings(), "labels": admin.LABELS})


async def admin_post(request):
    require_admin(request)
    data = await body(request)
    hub = request.app["hub"]
    if "multi_drone" in data and bool(data["multi_drone"]) != (config.drone_max() >= 2):
        problem = hub.check_drone_max(admin.MULTI_MAX if data["multi_drone"] else 1)
        if problem:
            return web.json_response({"ok": False, "errors": [problem]})
    errors = admin.save(data)
    if not errors:
        hub.sync_drones()
        for note in admin.limit_notes:
            hub.log(f"Grens van Admin: {note}", "warn")
        from gui.server import broadcast       # Mapping, aantal drones of plafonds veranderd: pagina's bijwerken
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


def setup_routes(app):
    r = app.router
    r.add_get("/api/public", public)
    r.add_get("/api/version", version_info)
    r.add_get("/api/buzz/status", buzz_status)
    r.add_post("/api/buzz/ask", buzz_ask)
    r.add_post("/api/buzz/reset", buzz_reset)
    r.add_get("/buzz/{name:.+}", buzz_file)
    r.add_get("/manual-proxy", manual_proxy)
    r.add_get("/handleiding", lambda request: web.HTTPFound("/handleiding/"))
    r.add_get("/handleiding/", handleiding)
    r.add_get("/handleiding/afbeeldingen/{name}", handleiding_image)
    r.add_get("/handleiding/{name}", handleiding)
    r.add_get("/api/help-map", help_map)
    r.add_get("/api/lessons", lessons_list)
    r.add_get("/lessen/afbeeldingen/{name}", lessons_image)
    r.add_get("/api/scripts", scripts_list)
    r.add_get("/api/scripts/{name}", script_get)
    r.add_put("/api/scripts/{name}", script_put)
    r.add_delete("/api/scripts/{name}", script_delete)
    r.add_post("/api/script-run", script_run)
    r.add_post("/api/script-stop", script_stop)
    r.add_get("/api/admin/status", admin_status)
    r.add_post("/api/admin/setup", admin_setup)
    r.add_post("/api/admin/login", admin_login)
    r.add_post("/api/admin/logout", admin_logout)
    r.add_post("/api/admin/password", admin_password)
    r.add_post("/api/admin/shutdown", admin_shutdown)
    r.add_post("/api/admin/refresh", admin_refresh)
    r.add_get("/api/admin/settings", admin_get)
    r.add_post("/api/admin/settings", admin_post)
    r.add_get("/api/admin/drones", admin_drones_get)
    r.add_post("/api/admin/drones", admin_drones_post)
    r.add_get("/admin", admin_page)


async def admin_page(request):
    return web.FileResponse(os.path.join(config.ROOT, "web", "admin.html"),
                            headers={"Cache-Control": "no-cache"})
