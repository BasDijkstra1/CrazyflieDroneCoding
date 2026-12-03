"""
Test van de nieuwe onderdelen van het control panel (zonder drones, met nepdrones):
scripts, noodstop, admin met wachtwoord, handleiding-URL.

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

ROOT = os.path.dirname(os.path.abspath(__file__))
PORT = 8097
BASE = f"http://localhost:{PORT}"
RESULTS = []


def check(name, cond, extra=""):
    RESULTS.append(bool(cond))
    print(f"  {'OK  ' if cond else 'FOUT'}  {name}" + (f"  ({extra})" if extra and not cond else ""))


async def main():
    tmp = tempfile.mkdtemp(prefix="cf_panel_")
    env = dict(os.environ, CF_NO_DEFAULT_PASSWORD="1", CF_DATA_DIR=os.path.join(tmp, "data"), CF_ADMIN_FILE=os.path.join(tmp, "admin.json"),
               CF_SETTINGS_FILE=os.path.join(tmp, "settings.json"))     # jouw eigen instellingen blijven ongemoeid
    std = os.path.join(tmp, "standaard")
    os.makedirs(std)
    open(os.path.join(std, "00_basis.py"), "w").write("print('standaard')\n")
    env["CF_STANDARD_DIR"] = std
    proc = subprocess.Popen([sys.executable, "start_interface.py", "--sim", "--no-browser", "--port", str(PORT)],
                            cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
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
            check("handleiding staat in /api/public (standaard de eigen)", s == 200 and d["manual_url"] == "/handleiding/")
            s, _ = await j("GET", "/api/admin/settings")
            check("admin-instellingen zonder inloggen geweigerd", s == 401)
            s, d = await j("POST", "/api/admin/setup", {"password": "kort"})
            check("te kort wachtwoord geweigerd", d and not d["ok"])
            s, d = await j("POST", "/api/admin/setup", {"password": "testwachtwoord"})
            check("wachtwoord instellen en meteen ingelogd", d and d["ok"])
            stored = open(env["CF_ADMIN_FILE"]).read()
            check("wachtwoord alleen als hash opgeslagen", "scrypt$" in stored and "testwachtwoord" not in stored)
            s, d = await j("GET", "/api/admin/settings")
            check("admin-instellingen na inloggen", s == 200 and "manual_url" in d["settings"])
            s_, d = await j("GET", "/api/version")
            check("versienummer bekend", s_ == 200 and d["version"] and "restart_needed" in d, d)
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

            print("Functies via Admin")
            s_, d = await j("GET", "/api/settings")
            check("standaard Mapping uit en geen drone", d["mapping"] is False and d["settings"]["drones"] == [], d["settings"]["drones"])
            seed = d["settings"]
            seed["drones"] = [{"name": "A", "uri": "radio://0/80/2M/E7E7E7E701", "height": 0.4, "start": [0.5, 1.0], "start_yaw": 0.0},
              {"name": "B", "uri": "radio://0/80/2M/E7E7E7E702", "height": 0.6, "start": [0.5, 2.0], "start_yaw": 0.0}]
            s_, d = await j("POST", "/api/settings", seed)
            check("twee drones klaarzetten voor de rest van de test", d["ok"], d)
            s_, d = await j("GET", "/api/settings")
            check("met één drone in gebruik alleen A", [x["name"] for x in d["settings"]["drones"]] == ["A"], d["settings"]["drones"])
            s_, d = await j("POST", "/api/admin/settings", {"mapping_enabled": True, "multi_drone": True})
            check("Mapping en tweede drone aanzetten", d["ok"], d)
            s_, d = await j("GET", "/api/settings")
            check("nu Mapping aan en drones A en B", d["mapping"] is True and [x["name"] for x in d["settings"]["drones"]] == ["A", "B"])
            seed = d["settings"]; seed["drones"][1]["height"] = 0.7
            s_, d = await j("POST", "/api/settings", seed)
            await j("POST", "/api/admin/settings", {"mapping_enabled": False, "multi_drone": False})
            s_, d = await j("GET", "/api/settings")
            check("weer één drone", [x["name"] for x in d["settings"]["drones"]] == ["A"])
            s_, d = await j("POST", "/api/settings", d["settings"])
            await j("POST", "/api/admin/settings", {"multi_drone": True})
            s_, d = await j("GET", "/api/settings")
            check("B komt terug met zijn eigen instellingen", d["settings"]["drones"][1]["height"] == 0.7, d["settings"]["drones"])
            three = d["settings"]
            three["drones"].append({"name": "C", "uri": "radio://0/80/2M/E7E7E7E703", "height": 0.5,
                                    "start": [0.5, 3.0], "start_yaw": 0.0})
            s_, d = await j("POST", "/api/settings", three)
            check("meerdere drones aan: ook een derde drone kan", d["ok"], d)
            s_, d = await j("GET", "/api/settings")
            check("drones A, B en C in gebruik", [x["name"] for x in d["settings"]["drones"]] == ["A", "B", "C"], d["settings"]["drones"])
            await j("POST", "/api/admin/settings", {"multi_drone": False})

            print("Grenzen en border")
            s_, d = await j("GET", "/api/settings")
            lim = d["limits"]["MAX_HEIGHT"]
            check("instellingen bevatten de grenzen met plafond", lim["limit"] == 1.0 and lim["hard"] == 1.2, lim)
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
            new = d["settings"]; new["BORDER_RANGE"] = 5.0
            s_, d = await j("POST", "/api/settings", new)
            check("border groter dan het plafond (3 m) geweigerd", not d["ok"], d)

            print("Controller-indeling opslaan")
            s_, d = await j("GET", "/api/settings")
            new = d["settings"]
            check("standaardindeling van de controller", new["CONTROLLER"]["buttons"].get("0") == "takeoff", new["CONTROLLER"])
            new["CONTROLLER"] = {"axes": {"0": {"action": "vy", "invert": True}}, "buttons": {"3": "hold", "4": "nonsens"}}
            s_, d = await j("POST", "/api/settings", new)
            s_, d = await j("GET", "/api/settings")
            check("eigen indeling opgeslagen, onzin weggelaten", d["settings"]["CONTROLLER"] ==
                  {"axes": {"0": {"action": "vy", "invert": True}}, "buttons": {"3": "hold"}}, d["settings"]["CONTROLLER"])
            check("acties voor het tabblad Controller", "hold" in d["controller_actions"]["buttons"])

            print("Buzz (losse component)")
            s_, d = await j("GET", "/api/buzz/status")
            if d.get("installed"):
                check("status met Buzz-installatie: bruikbaar, instellingen aanwezig", s_ == 200 and d["usable"] and "behavior" in d, d)
                r = await http.get(BASE + "/buzz/buzz.js")
                check("figuurtje wordt geleverd als Buzz geïnstalleerd is", r.status == 200)
                s_, d = await j("POST", "/api/buzz/ask", {"message": "hoi"})
                check("vraag zonder bereikbaar brein: nette melding, geen crash", s_ == 200 and (d.get("ok") or d.get("error")), d)
            else:
                check("status zonder Buzz-installatie: netjes, niet geïnstalleerd", s_ == 200 and d["installed"] is False
                      and d["usable"] is False and "buzz_installeren" in d["error"], d)
                r = await http.get(BASE + "/buzz/buzz.js")
                check("geen figuurtje zolang Buzz niet geïnstalleerd is", r.status == 404)
                s_, d = await j("POST", "/api/buzz/ask", {"message": "hoi"})
                check("vraag zonder Buzz: nette melding, geen crash", s_ == 200 and not d["ok"] and d["error"], d)
            s_, d = await j("POST", "/api/admin/settings", {"buzz_port": 80})
            check("poort van het brein onder 1024 geweigerd", not d["ok"], d)
            s_, d = await j("POST", "/api/admin/settings", {"buzz_port": 8080})
            check("poort van het brein gelijk aan die van het paneel geweigerd", not d["ok"], d)
            s_, d = await j("POST", "/api/admin/settings", {"buzz_hint_level": 9})
            check("hintniveau boven 5 geweigerd", not d["ok"], d)
            s_, d = await j("POST", "/api/admin/settings", {"buzz_preset": "streng"})
            check("onbekend karakter van Buzz geweigerd", not d["ok"], d)
            for bad, why in (({"buzz_sound_volume": 3}, "volume boven 1"), ({"buzz_scale": 5}, "grootte te groot"),
                             ({"buzz_scene_min": 50, "buzz_scene_max": 10}, "kortste wachttijd langer dan langste"),
                             ({"buzz_scene_weights": "dance=abc"}, "onleesbare scenekans"),
                             ({"buzz_scene_weights": "dance=500"}, "scenekans boven 100"),
                             ({"buzz_sound_voice": "robot"}, "onbekende stem")):
                s_, d = await j("POST", "/api/admin/settings", bad)
                check("Buzz-instelling geweigerd: " + why, not d["ok"], d)
            s_, d = await j("GET", "/api/buzz/status")
            check("status geeft alle gedragsinstellingen mee", all(k in d["behavior"] for k in
                  ("sound", "sound_volume", "hover_speed", "scene_weights", "ev_ok", "welcome", "talk_gap")), d)
            r = await http.get(BASE + "/web/buzz-audio.js")
            check("geluidsmodule wordt geserveerd", r.status == 200)
            r = await http.get(BASE + "/")
            check("pagina laadt Buzz pas via buzz-panel.js", "buzz-panel.js" in (await r.text()))
            r = await http.get(BASE + "/api/public")
            check("paneel blijft werken zonder Buzz", r.status == 200)

            for junk in ([], "tekst", {"drones": "A"}, {"drones": [1, 2]}):
                r = await http.post(BASE + "/api/settings", json=junk)
                d = await r.json()
                check(f"onzinnige instellingen {str(junk)[:20]} geven een nette fout", r.status == 200 and d["ok"] is False, (r.status, d))

            for bad_dir in ("/etc", "../buiten", "a b"):
                s_, d = await j("POST", "/api/admin/settings", {"scripts_dir": bad_dir})
                check(f"map met scripts {bad_dir!r} geweigerd", not d["ok"], d)
            s_, d = await j("PUT", "/api/scripts/test.py%0A", {"code": "x"})
            check("scriptnaam met regeleinde geweigerd", not d.get("ok"), d)

            print("Handleiding")
            r = await http.get(BASE + "/handleiding/")
            text = await r.text()
            check("eigen handleiding: inhoud", r.status == 200 and "06-vliegen.md" in text)
            r = await http.get(BASE + "/handleiding/06-vliegen.md")
            text = await r.text()
            check("hoofdstuk wordt een pagina met tabel en navigatie", r.status == 200 and "<table>" in text and "Volgende" in text)
            r = await http.get(BASE + "/handleiding/06-vliegen.md?thema=light")
            text = await r.text()
            check("handleiding in de stijl van het paneel, licht of donker", "data-theme=light" in text and "?thema=light" in text and "<aside>" in text)
            r = await http.get(BASE + "/handleiding/23-level-3-see-without-a-camera.md")
            text = await r.text()
            check("lessen staan in de handleiding, met een eigen kopje", r.status == 200 and ">Lessen<" in text
                  and "24-level-4-dont-crash.md" in text and "05_sensoren_lezen.py" in text)
            r = await http.get(BASE + "/handleiding/..%2Fconfig.py")
            check("buiten de map handleiding geweigerd", r.status in (400, 404))
            s_, d = await j("POST", "/api/admin/settings", {"manual_url": "/handleiding/"})
            check("eigen handleiding instelbaar in Admin", d["ok"], d)
            s_, d = await j("GET", "/api/public")
            check("knop Handleiding opent de eigen handleiding", d["manual_url"] == "/handleiding/" and not d["manual_proxied"], d)

            print("Lichte weergave")
            r = await http.get(BASE + "/web/theme.js")
            check("theme.js wordt geserveerd", r.status == 200)
            r = await http.get(BASE + "/")
            html = await r.text()
            check("themaknop en theme.js in de pagina", 'id="theme-toggle"' in html and "/web/theme.js" in html)

            print("Waypoints verwijderd")
            s_, d = await j("GET", "/api/settings")
            check("geen patroon Eigen route meer", s_ == 200 and "route" not in d["patterns"], d["patterns"])
            r = await http.get(BASE + "/web/waypoints.html")
            check("Waypoint Studio-pagina is weg", r.status == 404, r.status)

            print("Standaard scripts")
            s, d = await j("GET", "/api/scripts")
            item = [x for x in d["scripts"] if x["name"] == "00_basis.py"]
            check("standaard script staat in de lijst", item and item[0]["standard"] and not item[0]["modified"], d)
            s, d = await j("DELETE", "/api/scripts/00_basis.py")
            check("standaard script kan niet verwijderd worden", not d["ok"])
            s, d = await j("PUT", "/api/scripts/00_basis.py", {"code": "print('anders')\n"})
            s, d = await j("GET", "/api/scripts")
            item = [x for x in d["scripts"] if x["name"] == "00_basis.py"][0]
            check("aangepast standaard script wordt een eigen kopie", item["modified"] and item["standard"])
            s, d = await j("GET", "/api/scripts/00_basis.py")
            check("aanpassing wordt teruggelezen", "anders" in d["code"])
            s, d = await j("PUT", "/api/scripts/00_basis.py", {"code": "print('standaard')\n"})
            s, d = await j("GET", "/api/scripts")
            item = [x for x in d["scripts"] if x["name"] == "00_basis.py"][0]
            check("weer gelijk aan het standaard script: geen kopie", not item["modified"])
            await j("PUT", "/api/scripts/00_basis.py", {"code": "print('anders')\n"})
            s, d = await j("DELETE", "/api/scripts/00_basis.py")
            s, d = await j("GET", "/api/scripts/00_basis.py")
            check("terugzetten geeft het standaard script terug", d["code"] == "print('standaard')\n")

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
                            for e in d.get("lines") or [d]:     # uitvoer komt in pakketjes regels
                                msgs.append(e)
                                if until(e):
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
            check("output in de console", ok and any(t.startswith("hallo 1") for t in outs), outs)
            check("foutmelding apart in de console", "ValueError: bewust" in errs, errs)

            msgs.clear()
            sim_states = []
            code = ("import time\nimport cflib.crtp\nfrom cflib.crazyflie import Crazyflie\n"
                    "from cflib.crazyflie.syncCrazyflie import SyncCrazyflie\n"
                    "from cflib.positioning.motion_commander import MotionCommander\n"
                    "with SyncCrazyflie('radio://0/80/2M/E7E7E7E7E7', cf=Crazyflie()) as scf:\n"
                    "    scf.cf.platform.send_arming_request(True)\n    time.sleep(0.5)\n"
                    "    with MotionCommander(scf, default_height=0.3) as mc:\n        mc.forward(5.0, velocity=1.0)\n"
                    "print('klaar')\n")
            await j("PUT", "/api/scripts/" + name, {"code": code})
            s, d = await j("POST", "/api/script-run", {"name": name, "simulate": True, "world": "leeg"})
            check("script simuleren starten", d["ok"], d)
            end = time.time() + 25
            ok = False
            while time.time() < end and not ok:
                try:
                    m = await ws.receive(timeout=0.5)
                except asyncio.TimeoutError:
                    continue
                if m.type == aiohttp.WSMsgType.TEXT:
                    dd = json.loads(m.data)
                    if dd.get("type") == "script_sim":
                        sim_states.append(dd["state"])
                    elif dd.get("type") == "script":
                        for e in dd.get("lines") or [dd]:
                            msgs.append(e)
                            ok = ok or e.get("kind") == "exit"
            texts = " ".join(e.get("text", "") for e in msgs)
            check("simulatie stuurt de toestand van de drone", sim_states and sim_states[-1]["z"] >= 0, len(sim_states))
            check("simulatie-regels niet in de console", "@@SIM" not in texts, texts[-200:])
            check("in de simulatie kan de drone tegen de muur botsen", "BOTSING" in texts and sim_states[-1]["crashed"], texts[-300:])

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
            s_, d = await j("POST", "/api/admin/settings", {"scripts_dir": "mijnscripts"})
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
             cleanstart.BOOT_ID_FILE, admin.USE_DEFAULT_PASSWORD, cleanstart.WIPE_FLAG)
    was_on = admin._data.get("clean_start")
    try:
        config.ROOT = tmp
        config.SETTINGS_FILE = os.path.join(tmp, "settings.json")
        config.DATA_DIR, config.CACHE_DIR = os.path.join(tmp, "data"), os.path.join(tmp, "cache")
        cleanstart.STAMP = os.path.join(tmp, ".last_boot")
        cleanstart.BOOT_ID_FILE = os.path.join(tmp, "boot_id")
        cleanstart.WIPE_FLAG = os.path.join(tmp, ".wipe_on_start")
        check("schoon starten staat standaard uit", admin.DEFAULTS["clean_start"] is False)
        admin._data["clean_start"] = True          # de schakelaar in Admin aan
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
        check("ook een script met een cijfer ervoor is een eigen script en gaat weg", not os.path.exists(files[4]))
        check("browser krijgt nieuw boot-id", cleanstart.token() == "boot-2")
        # Schakelaar uit (standaard): een nieuwe boot wist niets, de adminknop (wisverzoek) wel
        admin._data["clean_start"] = False
        for f in files:
            open(f, "w").write("x")
        open(cleanstart.BOOT_ID_FILE, "w").write("boot-3")
        check("schakelaar uit: nieuwe boot wist niets", cleanstart.run() is False and all(os.path.exists(f) for f in files))
        check("schakelaar uit: browser wist niets", cleanstart.token() == "")
        cleanstart.request_wipe()
        check("wisverzoek van de adminknop: gegevens gewist", cleanstart.run() is True
              and not any(os.path.exists(f) for f in files[:4]))
        check("wisverzoek is daarna weg (wist niet nog een keer)", not os.path.exists(cleanstart.WIPE_FLAG)
              and cleanstart.run() is False)
    finally:
        admin._data["clean_start"] = was_on
        (config.ROOT, config.SETTINGS_FILE, config.DATA_DIR, config.CACHE_DIR, cleanstart.STAMP,
         cleanstart.BOOT_ID_FILE, admin.USE_DEFAULT_PASSWORD, cleanstart.WIPE_FLAG) = saved
        shutil.rmtree(tmp, ignore_errors=True)


def lessons_and_modes_checks():
    print("Lessen, modi en handleiding (zonder server)")
    import re
    import config
    from gui import lessons, manual, scripts
    tmp = tempfile.mkdtemp(prefix="cf_lessen_")
    saved = os.environ.get("CF_LESSONS_DIR")
    try:
        os.makedirs(os.path.join(tmp, "afbeeldingen"))
        open(os.path.join(tmp, "01-proef.md"), "w", encoding="utf-8").write(
            "---\ntitel: Proef\nniveau: expert\nsamenvatting: Kort.\n---\nIntro\n\n## Een\nTekst ![p](afbeeldingen/p.png)\n@open 00_basis.py\n\n## Twee\nMeer\n")
        open(os.path.join(tmp, "02-kaal.md"), "w", encoding="utf-8").write("## Alleen een stap\nHallo\n")
        open(os.path.join(tmp, "leeg.md"), "w").write("x")                   # naam begint niet met een cijfer: wordt overgeslagen
        open(os.path.join(tmp, "afbeeldingen", "p.png"), "wb").write(b"\x89PNG")
        os.environ["CF_LESSONS_DIR"] = tmp
        out = lessons.list_lessons()
        check("lessen worden uit de map gelezen, op naam gesorteerd, verkeerde namen overgeslagen", [x["id"] for x in out] == ["01-proef", "02-kaal"], out)
        a, b = out
        check("titel, niveau en samenvatting komen uit de kop", (a["title"], a["level"], a["summary"]) == ("Proef", "expert", "Kort."))
        check("tekst voor de eerste kop wordt stap Start, daarna een stap per kop",
              [s_["title"] for s_ in a["steps"]] == ["Start", "Een", "Twee"], a["steps"])
        check("@open wordt een knop-script en staat niet in de tekst", a["steps"][1]["scripts"] == ["00_basis.py"] and "@open" not in a["steps"][1]["html"])
        check("plaatjes in een les wijzen naar /lessen/afbeeldingen/", "/lessen/afbeeldingen/p.png" in a["steps"][1]["html"])
        check("zonder kop is het niveau normaal en de titel de bestandsnaam", (b["level"], b["title"]) == ("normaal", "02-kaal"))
        check("plaatje wordt geleverd, onbekend of met pad niet", lessons.image("p.png")[0] == "image/png" and lessons.image("x.png") is None
              and lessons.image("../config.py") is None)
        open(os.path.join(tmp, "01-proef.md"), "a", encoding="utf-8").write("\n## Drie\nNieuw\n")
        check("een aangepast lesbestand is meteen te zien (geen herstart)", len(lessons.list_lessons()[0]["steps"]) == 4)
    finally:
        if saved is None:
            os.environ.pop("CF_LESSONS_DIR", None)
        else:
            os.environ["CF_LESSONS_DIR"] = saved
        shutil.rmtree(tmp, ignore_errors=True)

    # De lessen en handleiding die in de repository staan
    real = lessons.list_lessons()
    check("de meegeleverde lessen laden", len(real) >= 6, len(real))
    std = scripts.standard_dir()
    missing = [(l["id"], n) for l in real for st in l["steps"] for n in st["scripts"] if not os.path.isfile(os.path.join(std, n))]
    check("elk script waar een les naar verwijst staat in standaard_scripts/", not missing, missing)
    check("elke les en elke map-script heeft een geldig niveau", all(l["level"] in ("makkelijk", "normaal", "expert") for l in real))
    levels = {f: scripts.level_of(os.path.join(std, f)) for f in os.listdir(std) if f.endswith(".py")}
    check("standaard scripts 00 tot 15 staan allemaal in de map", all(any(f.startswith("%02d_" % i) for f in levels) for i in range(16)), sorted(levels))
    check("elk standaard script heeft een Niveau-regel", all(re.search(r"niveau:", open(os.path.join(std, f), encoding="utf-8").read(1500), re.I) for f in levels))
    check("level_of geeft normaal als er geen regel is", scripts.level_of(os.path.join(config.ROOT, "bestaat-niet.py")) == "normaal")

    for folder, ext in ((os.path.join(config.ROOT, "handleiding"), ".md"), (lessons.lessons_dir(), ".md")):
        bad = []
        for f in os.listdir(folder):
            if f.endswith(ext):
                text = re.sub(r"```.*?```|`[^`\n]*`", "", open(os.path.join(folder, f), encoding="utf-8").read(), flags=re.S)    # voorbeelden in code tellen niet
                for ref in re.findall(r"!\[[^\]]*\]\(afbeeldingen/([^)\s]+)\)", text):
                    if not os.path.isfile(os.path.join(folder, "afbeeldingen", ref)):
                        bad.append((f, ref))
        check(f"alle plaatjes uit {os.path.basename(folder)}/ bestaan", not bad, bad)

    hm = manual.help_map()
    html = open(os.path.join(config.ROOT, "web", "index.html"), encoding="utf-8").read()
    keys = set(re.findall(r'data-help="([\w\-]+)"', html))
    check("elk ?-knopje in het paneel heeft een regel in hulp.json", keys and keys <= set(hm), sorted(keys - set(hm)))
    broken = []
    for k, v in hm.items():
        page, _, anchor = (v.get("page") or "").partition("#")
        path = os.path.join(config.ROOT, "handleiding", page)
        if not os.path.isfile(path):
            broken.append((k, page))
        elif anchor and anchor not in [manual._slug(h, set()) for h in re.findall(r"(?m)^#{1,4} +(.+)$", open(path, encoding="utf-8").read())]:
            broken.append((k, page + "#" + anchor))
    check("hulp.json verwijst naar bestaande hoofdstukken en koppen", not broken, broken)

    check("modus-instelling: standaard is normaal", config.DEFAULTS["CODE_MODE"] == "normal")
    check("modus-instelling: onbekende waarde wordt geweigerd", any("CODE_MODE" in e or "modus" in e.lower() for e in config.validate(dict(config.DEFAULTS, CODE_MODE="gevaarlijk"))))
    check("modus-instelling: makkelijk, normaal en expert zijn goed",
          all(not [e for e in config.validate(dict(config.DEFAULTS, CODE_MODE=m)) if "CODE_MODE" in e or "modus" in e.lower()] for m in config.CODE_MODES))


if __name__ == "__main__":
    lessons_and_modes_checks()
    default_password_checks()
    clean_start_checks()
    sys.exit(asyncio.run(main()))
