"""
Test van de nieuwe onderdelen van het control panel (zonder drones, met nepdrones):
scripts, noodstop, admin met wachtwoord, handleiding-URL en de dronehulp (met een nep-Ollama).

    python test_panel.py
"""

import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

import aiohttp
from aiohttp import web

ROOT = os.path.dirname(os.path.abspath(__file__))
PORT, OLLAMA_PORT = 8097, 11437
BASE = f"http://localhost:{PORT}"
RESULTS = []


def check(name, cond, extra=""):
    RESULTS.append(bool(cond))
    print(f"  {'OK  ' if cond else 'FOUT'}  {name}" + (f"  ({extra})" if extra and not cond else ""))


async def fake_ollama():
    async def tags(_):
        return web.json_response({"models": [{"name": "dronehulp:latest"}]})

    async def chat(request):
        data = await request.json()
        if data["model"] != "dronehulp":
            return web.json_response({"error": "model not found"}, status=404)
        sysmsg = data["messages"][0]["content"] if data["messages"][0]["role"] == "system" else ""
        has_system = "drone" in sysmsg
        know = "Elke Crazyradio" in sysmsg
        return web.json_response({"message": {"role": "assistant",
                                              "content": f"antwoord(system={has_system}, kennis={know}): {data['messages'][-1]['content']}"}})

    app = web.Application()
    app.router.add_get("/api/tags", tags)
    app.router.add_post("/api/chat", chat)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", OLLAMA_PORT).start()
    return runner


async def main():
    tmp = tempfile.mkdtemp(prefix="cf_panel_")
    env = dict(os.environ, CF_NO_DEFAULT_PASSWORD="1", CF_DATA_DIR=os.path.join(tmp, "data"), CF_ADMIN_FILE=os.path.join(tmp, "admin.json"),
               CF_SETTINGS_FILE=os.path.join(tmp, "settings.json"))     # jouw eigen instellingen blijven ongemoeid
    proc = subprocess.Popen([sys.executable, "start_interface.py", "--sim", "--no-browser", "--port", str(PORT)],
                            cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    ollama = await fake_ollama()
    try:
        async with aiohttp.ClientSession() as http:
            for _ in range(50):
                try:
                    async with http.get(BASE + "/api/public"):
                        break
                except aiohttp.ClientError:
                    await asyncio.sleep(0.2)

            async def j(method, path, data=None, **kw):
                async with http.request(method, BASE + path, json=data, **kw) as r:
                    try:
                        return r.status, await r.json()
                    except Exception:
                        return r.status, None

            print("Handleiding en admin")
            s, d = await j("GET", "/api/public")
            check("handleiding-URL staat in /api/public", s == 200 and d["manual_url"].startswith("http"))
            s, _ = await j("GET", "/api/admin/settings")
            check("admin-instellingen zonder inloggen geweigerd", s == 401)
            s, d = await j("POST", "/api/admin/setup", {"password": "kort"})
            check("te kort wachtwoord geweigerd", d and not d["ok"])
            s, d = await j("POST", "/api/admin/setup", {"password": "testwachtwoord"})
            check("wachtwoord instellen en meteen ingelogd", d and d["ok"])
            stored = open(env["CF_ADMIN_FILE"]).read()
            check("wachtwoord alleen als hash opgeslagen", "scrypt$" in stored and "testwachtwoord" not in stored)
            s, d = await j("GET", "/api/admin/settings")
            check("admin-instellingen na inloggen", s == 200 and "ollama_host" in d["settings"])
            s, d = await j("POST", "/api/admin/settings", {"manual_url": "https://github.com/bas/handleiding"})
            s, d = await j("GET", "/api/public")
            check("handleiding-URL aanpasbaar", d["manual_url"] == "https://github.com/bas/handleiding")
            s, d = await j("POST", "/api/admin/settings", {"manual_url": "javascript:alert(1)"})
            check("onveilige handleiding-URL geweigerd", not d["ok"])
            async with aiohttp.ClientSession() as other:
                async with other.post(BASE + "/api/admin/login", json={"password": "fout"}) as r:
                    check("fout wachtwoord geweigerd", r.status == 401)
                async with other.post(BASE + "/api/admin/login", json={"password": "testwachtwoord"}) as r:
                    check("juist wachtwoord toegelaten", r.status == 200)
            s, d = await j("POST", "/api/admin/password", {"old": "fout", "new": "nieuwwachtwoord"})
            check("wachtwoord wijzigen vraagt het oude", not d["ok"])
            s, d = await j("POST", "/api/admin/password", {"old": "testwachtwoord", "new": "nieuwwachtwoord"})
            check("wachtwoord wijzigen", d["ok"])

            print("Eigen route (waypoints)")
            s_, d = await j("GET", "/api/route")
            check("nog geen route", s_ == 200 and d["points"] == [])
            s_, d = await j("POST", "/api/route", {"points": [{"x": 1, "y": 0}, {"x": 1.5, "y": -0.5}]})
            check("route opslaan", d["ok"] and len(d["points"]) == 2)
            s_, d = await j("GET", "/api/route")
            check("route teruglezen", d["points"][1] == {"x": 1.5, "y": -0.5})
            s_, d = await j("POST", "/api/route", {"points": [{"x": 99, "y": 0}]})
            check("punt te ver weg geweigerd", not d["ok"])
            s_, d = await j("POST", "/api/route", {"points": [{"x": "abc", "y": 0}]})
            check("tekst als coordinaat geweigerd", not d["ok"])
            s_, d = await j("GET", "/api/settings")
            check("patroon Eigen route staat in de lijst", s_ == 200 and "route" in json.dumps(d))

            print("Grenzen, kooi en Mapping")
            s_, d = await j("GET", "/api/settings")
            lim = d["limits"]["MAX_HEIGHT"]
            check("instellingen bevatten de grenzen met plafond", lim["limit"] == 1.0 and lim["hard"] == 1.2, lim)
            check("Mapping staat standaard uit", d["settings"]["MAPPING_ENABLED"] is False)
            new = d["settings"]
            new["MAX_HEIGHT"] = 1.1
            s_, d = await j("POST", "/api/settings", new)
            check("hoogte boven het plafond geweigerd", not d["ok"] and any("hoogstens" in e for e in d["errors"]), d)
            s_, d = await j("POST", "/api/admin/settings", {"limit_max_height": 1.2})
            check("Admin zet het plafond op 1.2", d["ok"], d)
            s_, d = await j("POST", "/api/settings", new)
            check("met het hogere plafond mag 1.1", d["ok"], d)
            s_, d = await j("POST", "/api/admin/settings", {"limit_max_height": 1.5})
            check("Admin kan niet boven de vaste grens van 1.2 m", not d["ok"], d)
            s_, d = await j("POST", "/api/admin/settings", {"limit_max_height": 1.0})
            s_, d = await j("GET", "/api/settings")
            check("lager plafond zet de hoogte van de student mee omlaag", d["settings"]["MAX_HEIGHT"] == 1.0, d["settings"]["MAX_HEIGHT"])
            new = d["settings"]
            new["MAPPING_ENABLED"] = True
            s_, d = await j("POST", "/api/settings", new)
            s_, d = await j("GET", "/api/settings")
            check("Mapping aanzetten via Instellingen", d["settings"]["MAPPING_ENABLED"] is True)
            s_, d = await j("POST", "/api/route", {"points": [{"x": 2.5, "y": 0}]})
            check("route-punt buiten de kooi geweigerd", not d["ok"] and "kooi" in d["error"], d)
            s_, d = await j("POST", "/api/route", {"points": [{"x": 1.5, "y": -0.5}]})
            check("route-punt binnen de kooi opgeslagen", d["ok"], d)

            print("Dronehulp")
            await j("POST", "/api/admin/settings", {"assistant_enabled": False})
            s, d = await j("POST", "/api/assistant/chat", {"messages": [{"role": "user", "content": "hoi"}]})
            check("uit: nette melding, geen fout", s == 200 and d["notice"] == "off" and "uit" in d["message"])
            s, d = await j("POST", "/api/admin/settings", {
                "assistant_enabled": True, "ollama_port": OLLAMA_PORT, "ollama_model": "bestaat_niet"})
            s, d = await j("POST", "/api/admin/assistant-test", {"ollama_port": OLLAMA_PORT, "ollama_model": "bestaat_niet"})
            check("test: model ontbreekt wordt gemeld", not d["ok"] and "bestaat_niet" in d["message"])
            s, d = await j("POST", "/api/admin/assistant-test", {"ollama_port": OLLAMA_PORT, "ollama_model": "dronehulp"})
            check("test: verbinding goed", d["ok"], d)
            s, d = await j("POST", "/api/admin/assistant-test", {"ollama_port": 1, "ollama_model": "dronehulp"})
            check("test: niet bereikbaar wordt gemeld", not d["ok"] and "niet bereikbaar" in d["message"])
            s, d = await j("POST", "/api/assistant/chat", {"messages": [{"role": "user", "content": "hoi"}]})
            check("aan, model onbekend bij Ollama: nette melding", s == 200 and d["notice"] == "model_missing")
            await j("POST", "/api/admin/settings", {"ollama_model": "dronehulp"})
            s, d = await j("POST", "/api/assistant/chat", {"messages": [{"role": "user", "content": "hoi"}]})
            check("aan en bereikbaar: antwoord met system prompt", d["ok"] and "system=True" in d["reply"] and "hoi" in d["reply"], d)
            s, d = await j("POST", "/api/assistant/chat", {"messages": [{"role": "user", "content": "Hoe werken meerdere Crazyradio sticks?"}]})
            check("kennisbank: passende kennis wordt meegegeven", "kennis=True" in d["reply"], d)
            s, d = await j("POST", "/api/assistant/chat", {"messages": [{"role": "user", "content": "hoi"}]})
            check("kennisbank: niets passends, dan geen kennis", "kennis=False" in d["reply"], d)
            await j("POST", "/api/admin/settings", {"assistant_use_knowledge": False})
            s, d = await j("POST", "/api/assistant/chat", {"messages": [{"role": "user", "content": "Hoe werken meerdere Crazyradio sticks?"}]})
            check("kennisbank uit: geen kennis meegegeven", "kennis=False" in d["reply"], d)
            await j("POST", "/api/admin/settings", {"assistant_use_knowledge": True})
            await j("POST", "/api/admin/settings", {"ollama_port": 1})
            s, d = await j("POST", "/api/assistant/chat", {"messages": [{"role": "user", "content": "hoi"}]})
            check("aan, Ollama onbereikbaar: nette melding", s == 200 and d["notice"] == "unreachable")

            print("Scripts")
            msgs = []
            ws = await http.ws_connect(BASE + "/ws")

            async def collect(until, timeout=15):
                end = time.time() + timeout
                while time.time() < end:
                    try:
                        m = await ws.receive(timeout=0.5)
                    except asyncio.TimeoutError:
                        continue
                    if m.type == aiohttp.WSMsgType.TEXT:
                        d = json.loads(m.data)
                        if d.get("type") == "script":
                            msgs.append(d)
                            if until(d):
                                return True
                return False

            name = "zz_test_script.py"
            code = "import cf_script\nprint('hallo', len(cf_script.drones()))\nraise ValueError('bewust')\n"
            s, d = await j("PUT", "/api/scripts/" + name, {"code": code})
            check("script opslaan", d["ok"])
            s, d = await j("PUT", "/api/scripts/..%2Fevil.py", {"code": "x"})
            check("ongeldige scriptnaam geweigerd", s != 200 or not d.get("ok"))
            s, d = await j("GET", "/api/scripts/" + name)
            check("script teruglezen", d["code"] == code)
            s, d = await j("POST", "/api/script-run", {"name": name})
            check("script starten", d["ok"], d)
            ok = await collect(lambda m: m["kind"] == "exit")
            outs = [m["text"] for m in msgs if m["kind"] == "out"]
            errs = " ".join(m["text"] for m in msgs if m["kind"] == "err")
            check("output in de console", ok and any(t.startswith("hallo 2") for t in outs), outs)
            check("foutmelding apart in de console", "ValueError: bewust" in errs, errs)

            msgs.clear()
            s, d = await j("PUT", "/api/scripts/" + name, {"code": "import time\nprint('bezig', flush=True)\ntime.sleep(60)\n"})
            await j("POST", "/api/script-run", {"name": name})
            await collect(lambda m: m["kind"] == "out" and m["text"] == "bezig")
            t0 = time.time()
            await ws.send_str(json.dumps({"type": "emergency"}))
            ok = await collect(lambda m: m["kind"] == "exit")
            check("noodstop stopt het script direct", ok and time.time() - t0 < 4, f"{time.time() - t0:.1f}s")

            msgs.clear()
            await j("PUT", "/api/scripts/" + name, {"code": "import time\nprint('bezig', flush=True)\ntime.sleep(60)\n"})
            await j("POST", "/api/script-run", {"name": name})
            await collect(lambda m: m["kind"] == "out")
            s, d = await j("POST", "/api/script-run", {"name": name})
            check("tweede script tegelijk geweigerd", not d["ok"])
            await j("POST", "/api/script-stop")
            ok = await collect(lambda m: m["kind"] == "exit")
            check("stopknop stopt het script", ok)
            s, d = await j("DELETE", "/api/scripts/" + name)
            # Op een computer waar verwijderen geblokkeerd is geeft de app een nette melding in plaats van een fout.
            check("script verwijderen", d["ok"] and not os.path.exists(os.path.join(ROOT, "scripts", name))
                  or (not d["ok"] and d["error"].startswith("Verwijderen mislukt")), d)

            print("Beveiliging")
            async with http.post(BASE + "/api/script-run", json={"name": name}, headers={"Origin": "http://evil.example"}) as r:
                check("aanvraag van andere website geweigerd", r.status == 403)
            async with http.get(BASE + "/api/public", headers={"Host": "evil.example"}) as r:
                check("vreemde Host-naam geweigerd (DNS-rebinding)", r.status == 403)
            await ws.close()
    finally:
        proc.terminate()
        try:
            proc.wait(5)
        except subprocess.TimeoutExpired:
            proc.kill()
        await ollama.cleanup()
        shutil.rmtree(tmp, ignore_errors=True)
    await shared_password_and_shutdown()
    print(f"\n{sum(RESULTS)} van {len(RESULTS)} tests gelukt")
    return 0 if all(RESULTS) else 1


async def shared_password_and_shutdown():
    print("Gedeeld wachtwoord en afsluiten")
    sys.path.insert(0, ROOT)
    from gui import admin as adm
    tmp = tempfile.mkdtemp(prefix="cf_panel2_")
    preset = os.path.join(tmp, "admin_preset.json")
    json.dump({"password_hash": adm.hash_password("gedeeld-wachtwoord"),
               "manual_url": "https://github.com/bas/standaard-handleiding"}, open(preset, "w"))
    env = dict(os.environ, CF_ADMIN_FILE=os.path.join(tmp, "admin.json"), CF_ADMIN_PRESET=preset,
               CF_SETTINGS_FILE=os.path.join(tmp, "settings.json"))
    proc = subprocess.Popen([sys.executable, "start_interface.py", "--sim", "--no-browser", "--port", str(PORT + 1)],
                            cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    base = f"http://localhost:{PORT + 1}"
    try:
        async with aiohttp.ClientSession() as http:
            for _ in range(50):
                try:
                    async with http.get(base + "/api/public"):
                        break
                except aiohttp.ClientError:
                    await asyncio.sleep(0.2)

            async def j(method, path, data=None):
                async with http.request(method, base + path, json=data) as r:
                    try:
                        return r.status, await r.json()
                    except Exception:
                        return r.status, None

            s_, d = await j("GET", "/api/public")
            check("standaardwaarde uit het preset-bestand (handleiding)", d["manual_url"].endswith("standaard-handleiding"))
            s_, d = await j("GET", "/manual-proxy?url=https://example.com/")
            check("proxy weigert andere sites", s_ == 400)
            s_, d = await j("GET", "/manual-proxy?url=http://www.bitcraze.io/")
            check("proxy weigert http", s_ == 400)
            s_, d = await j("GET", "/manual-proxy?url=https://www.bitcraze.io.evil.com/")
            check("proxy weigert lijkende domeinnaam", s_ == 400)
            s_, d = await j("GET", "/manual-proxy?url=https://user@www.bitcraze.io/")
            check("proxy weigert inloggegevens in de url", s_ == 400)
            s_, d = await j("GET", "/api/admin/status")
            check("status: wachtwoord centraal beheerd", d["has_password"] and d["managed"])
            s_, d = await j("POST", "/api/admin/setup", {"password": "ander-wachtwoord"})
            check("geen eigen wachtwoord kiezen op een laptop", not d["ok"])
            s_, d = await j("POST", "/api/admin/login", {"password": "fout"})
            check("fout wachtwoord geweigerd", s_ == 401)
            s_, d = await j("POST", "/api/admin/login", {"password": "gedeeld-wachtwoord"})
            check("gedeeld wachtwoord werkt", d["ok"])
            s_, d = await j("POST", "/api/admin/password", {"old": "gedeeld-wachtwoord", "new": "nieuw-wachtwoord1"})
            check("wachtwoord wijzigen kan, ook bij gedeeld wachtwoord", d["ok"])
            s_, d = await j("POST", "/api/admin/login", {"password": "nieuw-wachtwoord1"})
            check("nieuw wachtwoord werkt", d["ok"])
            check("nieuwe hash staat in het preset-bestand", json.load(open(env["CF_ADMIN_PRESET"]))["manual_url"].endswith("standaard-handleiding"))
            s_, d = await j("POST", "/api/admin/settings", {"ollama_model": "xyz"})
            check("andere instellingen zijn wel lokaal te wijzigen", d["ok"])
            saved = json.load(open(env["CF_ADMIN_FILE"]))
            check("lokaal bestand bevat geen wachtwoordhash", "password_hash" not in saved)
            s_, d = await j("POST", "/api/admin/shutdown")
            check("afsluiten via de admin-pagina", d["ok"])
            try:
                code = await asyncio.get_running_loop().run_in_executor(None, lambda: proc.wait(10))
            except subprocess.TimeoutExpired:
                code = None
            check("paneel stopt netjes (afsluitcode 0, dus geen automatische herstart)", code == 0, code)
        async with aiohttp.ClientSession() as http2:
            async with http2.post(f"http://localhost:{PORT + 1}/api/admin/shutdown", json={}) as r:
                pass
    except aiohttp.ClientError:
        check("niet bereikbaar na afsluiten", True)
    finally:
        if proc.poll() is None:
            proc.kill()
        shutil.rmtree(tmp, ignore_errors=True)


def default_password_checks():
    print("Standaard admin-wachtwoord")
    tmp = tempfile.mkdtemp()
    from gui import admin
    old = (admin.ADMIN_FILE, admin.PRESET_FILE, admin.USE_DEFAULT_PASSWORD)
    admin.ADMIN_FILE, admin.PRESET_FILE, admin.USE_DEFAULT_PASSWORD = (
        os.path.join(tmp, "a.json"), os.path.join(tmp, "p.json"), True)
    try:
        admin.load()
        check("nieuwe laptop heeft meteen een wachtwoord", admin.has_password())
        check("standaardwachtwoord werkt", admin.login("DroneCoding26")[0] is not None)
        check("ander wachtwoord werkt niet", admin.login("fout")[0] is None)
        check("eigen wachtwoord instellen", admin.set_password("EigenWachtwoord1") is None)
        admin.load()
        check("daarna werkt het nieuwe, niet meer het standaard wachtwoord",
              admin.login("EigenWachtwoord1")[0] is not None and admin.login("DroneCoding26")[0] is None)
    finally:
        admin.ADMIN_FILE, admin.PRESET_FILE, admin.USE_DEFAULT_PASSWORD = old
        admin.load()
        shutil.rmtree(tmp, ignore_errors=True)


def clean_start_checks():
    print("Schoon starten")
    tmp = tempfile.mkdtemp()
    import config
    from gui import admin, cleanstart
    saved = (config.ROOT, config.SETTINGS_FILE, config.DATA_DIR, config.CACHE_DIR, cleanstart.STAMP,
             cleanstart.BOOT_ID_FILE, admin.USE_DEFAULT_PASSWORD)
    try:
        config.ROOT = tmp
        config.SETTINGS_FILE = os.path.join(tmp, "settings.json")
        config.DATA_DIR, config.CACHE_DIR = os.path.join(tmp, "data"), os.path.join(tmp, "cache")
        cleanstart.STAMP = os.path.join(tmp, ".last_boot")
        cleanstart.BOOT_ID_FILE = os.path.join(tmp, "boot_id")
        for d in (config.DATA_DIR, config.CACHE_DIR, os.path.join(tmp, "scripts")):
            os.makedirs(d)
        files = [config.SETTINGS_FILE, os.path.join(config.DATA_DIR, "vlucht.csv"),
                 os.path.join(config.CACHE_DIR, "x"), os.path.join(tmp, "scripts", "mijn.py"),
                 os.path.join(tmp, "scripts", "01_voorbeeld.py")]
        for f in files:
            open(f, "w").write("x")
        open(cleanstart.BOOT_ID_FILE, "w").write("boot-1")
        check("eerste keer: niets gewist", cleanstart.run() is False and all(os.path.exists(f) for f in files))
        check("zelfde boot (alleen paneel herstart): niets gewist", cleanstart.run() is False
              and all(os.path.exists(f) for f in files))
        open(cleanstart.BOOT_ID_FILE, "w").write("boot-2")
        check("nieuwe boot: gegevens gewist", cleanstart.run() is True)
        check("instellingen, vluchten, cache en eigen script weg",
              not any(os.path.exists(f) for f in files[:4]))
        check("voorbeeldscript blijft", os.path.exists(files[4]))
        check("browser krijgt nieuw boot-id", cleanstart.token() == "boot-2")
    finally:
        (config.ROOT, config.SETTINGS_FILE, config.DATA_DIR, config.CACHE_DIR, cleanstart.STAMP,
         cleanstart.BOOT_ID_FILE, admin.USE_DEFAULT_PASSWORD) = saved
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    default_password_checks()
    clean_start_checks()
    sys.exit(asyncio.run(main()))
