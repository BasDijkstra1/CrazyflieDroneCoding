"""
Webserver voor de interface.

  /                          de pagina (web/index.html)
  /web/...                   css, javascript en Three.js
  /data/...                  kaarten, exports en verslagen van eerdere vluchten
  /api/settings              instellingen lezen (GET) en opslaan (POST)
  /api/sessions              lijst met eerdere vluchten
  /api/sessions/<naam>       metingen van een vlucht om af te spelen
  /ws                        websocket: commando's van de browser, telemetrie terug
"""

import asyncio
import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor

from aiohttp import WSMsgType, web

import config
from core.errors import explain
from gui import admin, api, buzz
from gui import scripts as scripts_mod
from gui.hub import Hub

WEB_DIR = os.path.join(config.ROOT, "web")
UPDATE_HZ = 15


# Commando's die een drone nodig hebben. Zonder (bestaande) drone krijg je een duidelijke melding.
NEEDS_DRONE = {"connect", "disconnect", "preflight", "takeoff", "land", "arm", "disarm", "kill", "sim_fail", "sim_fault",
               "led", "motor_test", "deck_test", "ring_set", "ring_rainbow", "led_set", "led_rainbow", "ring_stop",
               "watch", "camera_start", "camera_stop", "toc", "prop_test", "reset_estimator", "calibrate", "param_set", "param_get"}


async def handle_command(hub, ws, msg):
    kind = msg.get("type")
    drone = hub.drones.get(msg.get("drone"))
    loop = asyncio.get_running_loop()
    if kind in NEEDS_DRONE and drone is None:
        hub.log("Kies eerst een drone.", "warn")
        return

    def background(func, *args):
        """
        Langzame acties in een eigen thread, zodat de server blijft reageren.
        Elke actie krijgt een eigen thread. Een gedeelde pool kan vollopen als een radioverbinding
        blijft hangen, en dan komen andere knoppen (zoals Opstijgen) nooit meer aan de beurt.
        """
        def run():
            try:
                func(*args)
            except Exception as e:
                hub.log(explain(e), "error")
        threading.Thread(target=run, daemon=True, name=getattr(func, "__name__", "actie")).start()

    if kind == "hold_height" and drone:
        drone.set_hold_height(bool(msg.get("on")))
    elif kind == "select":
        hub.selected = msg.get("drone")         # de controller stuurt de drone die in beeld is
    elif kind == "move" and drone:
        drone.move(float(msg.get("vx", 0)), float(msg.get("vy", 0)),
                   float(msg.get("yaw", 0)), float(msg.get("dz", 0)))
    elif kind == "emergency":
        hub.emergency()
        asyncio.create_task(hub.app["scripts"].emergency())
    elif kind == "land_all":
        hub.land_all()
    elif kind == "mission_start":
        background(hub.mission.start, float(msg.get("duration") or config.FLIGHT_TIME),
                   msg.get("pattern"))
    elif kind == "mission_stop":
        hub.mission.stop()
    elif kind == "connect_all":
        for d in hub.drones.values():
            background(d.connect)
    elif kind in ("scan", "check_all") and hub.app["scripts"].running():
        # Het script heeft de Crazyradio in gebruik; zoeken of verbinden zou mislukken of het script storen
        hub.log("Er draait een script dat de Crazyradio gebruikt. Stop het script eerst, dan kun je zoeken", "warn")
    elif kind == "scan":
        background(hub.scan, bool(msg.get("thorough")))
    elif kind == "check_all":
        background(hub.check_all, bool(msg.get("motor_test", True)))
    elif kind == "add_found":
        async def add():
            await loop.run_in_executor(None, hub.add_found, msg["uri"])
            await broadcast(hub.app, json.dumps(hub.config_message()))
        asyncio.create_task(add())
    elif kind == "limit":
        async def limit():
            await loop.run_in_executor(None, hub.set_limit, str(msg.get("key", "")), msg.get("value"))
            await broadcast(hub.app, json.dumps(hub.config_message()))
        asyncio.create_task(limit())
    elif drone is None:
        hub.log(f"Onbekend commando of drone: {msg}", "warn")
    elif kind == "connect":
        background(drone.connect)
    elif kind == "disconnect":
        background(drone.disconnect)
    elif kind == "preflight":
        background(drone.preflight)
    elif kind == "takeoff":
        background(drone.takeoff)
    elif kind == "land":
        drone.land()
    elif kind == "arm":
        background(drone.arm)
    elif kind == "disarm":
        background(drone.disarm)
    elif kind == "kill":
        drone.kill()
    elif kind == "sim_fail":
        drone.simulate_failure()
    elif kind == "sim_fault":
        drone.simulate_fault(str(msg.get("fault", "")))
    elif kind == "led":
        background(drone.set_led, bool(msg.get("on")))
    elif kind == "motor_test":
        background(drone.motor_test)
    elif kind == "deck_test":
        background(drone.deck_test, msg["deck"])
    elif kind == "ring_set":
        background(drone.ring_set, msg.get("effect", 7), msg.get("r", 0), msg.get("g", 0), msg.get("b", 0), msg.get("head"))
    elif kind == "ring_rainbow":
        background(drone.ring_rainbow)
    elif kind == "led_set":
        which = "Top" if msg.get("which") == "Top" else "Bot"
        background(drone.led_set, which, msg.get("r", 0), msg.get("g", 0), msg.get("b", 0))
    elif kind == "led_rainbow":
        background(drone.led_rainbow, "Top" if msg.get("which") == "Top" else "Bot")
    elif kind == "ring_stop":
        drone.ring_stop()
    elif kind == "watch":
        background(drone.watch, list(msg.get("names", [])))
    elif kind == "camera_start":
        drone.camera_start(msg.get("host"), msg.get("port"))
    elif kind == "camera_stop":
        drone.camera_stop()
    elif kind == "toc":
        await ws.send_str(json.dumps({"type": "toc", "drone": drone.name,
                                      "params": drone.params, "logs": drone.logs}))
    elif kind == "prop_test":
        background(drone.prop_test)
    elif kind == "calibrate":
        background(drone.calibrate_sensors)
    elif kind == "reset_estimator":
        background(drone.reset_estimator)
    elif kind == "param_set":
        # Tijdens het vliegen geen parameters: een verkeerde waarde (bijv. motorPowerSet) kan hem laten vallen
        if drone.mode != "idle":
            hub.log(f"{drone.name}: parameters schrijven kan alleen als de drone op de grond staat", "warn")
            return
        try:
            value = float(str(msg.get("value", "")).replace(",", "."))
        except ValueError:
            hub.log(f"{drone.name}: de waarde voor {msg.get('name')} moet een getal zijn", "warn")
            return
        background(drone.param_set, msg["name"], int(value) if value.is_integer() else value)
    elif kind == "param_get":
        async def read():
            reply = {"type": "param", "drone": drone.name, "name": msg["name"]}
            try:
                reply["value"] = await loop.run_in_executor(None, drone.param_get, msg["name"])
                reply["ok"] = True
            except Exception as e:
                reply.update(ok=False, error=explain(e))
            await ws.send_str(json.dumps(reply))
        asyncio.create_task(read())
    else:
        hub.log(f"Onbekend commando: {kind}", "warn")


async def websocket(request):
    hub = request.app["hub"]
    ws = web.WebSocketResponse(heartbeat=5)
    await ws.prepare(request)
    hub.clients.add(ws)
    await ws.send_str(json.dumps(hub.config_message()))
    await ws.send_str(json.dumps({"type": "script_status", **request.app["scripts"].status()}))
    await ws.send_str(json.dumps({"type": "logs", "logs": list(hub.log_history)}))   # logboek na verversen
    try:
        async for message in ws:
            if message.type == WSMsgType.TEXT:
                try:
                    await handle_command(hub, ws, json.loads(message.data))
                except Exception as e:
                    hub.log(f"Commando mislukt. {explain(e)}", "error")
    finally:
        hub.clients.discard(ws)
        if not hub.clients:
            # Geen browser meer open: drones die met de hand vliegen landen.
            for d in hub.drones.values():
                if d.mode == "manual":
                    d.land()
    return ws


async def broadcast(app, payload):
    hub = app["hub"]
    for ws in list(hub.clients):
        try:
            await ws.send_str(payload)
        except Exception:
            hub.clients.discard(ws)


async def broadcaster(app):
    hub = app["hub"]
    while True:
        if hub.clients:
            await broadcast(app, json.dumps(hub.state_message()))
        await asyncio.sleep(1 / UPDATE_HZ)


# ------------------------------------------------------------ http-api

async def get_settings(request):
    return web.json_response({
        "settings": config.current_settings(),
        "schema": config.SCHEMA,
        "patterns": config.PATTERNS,
        "code_modes": {k: {"label": v, "info": config.CODE_MODE_INFO[k]} for k, v in config.CODE_MODES.items()},
        "defaults": config.DEFAULTS,
        "limits": config.limits_info(),
        "mapping": bool(admin.get("mapping_enabled")),
        "drone_max": config.drone_max(),
        "controller_actions": {"axes": config.CONTROLLER_AXIS_ACTIONS, "buttons": config.CONTROLLER_BUTTON_ACTIONS},
    })


async def post_settings(request):
    hub = request.app["hub"]
    try:
        new = await request.json()
    except ValueError:
        return web.json_response({"ok": False, "errors": ["Ongeldige gegevens"]})
    if not isinstance(new, dict) or not isinstance(new.get("drones", []), list) \
            or not all(isinstance(d, dict) for d in new.get("drones", [])):
        return web.json_response({"ok": False, "errors": ["Ongeldige gegevens"]})
    errors = hub.save_settings(new)
    if not errors:
        await broadcast(request.app, json.dumps(hub.config_message()))
    return web.json_response({"ok": not errors, "errors": errors})


async def get_sessions(request):
    return web.json_response(request.app["hub"].sessions())


async def get_replay(request):
    try:
        data = request.app["hub"].replay(request.match_info["name"])
    except Exception as e:
        return web.json_response({"error": explain(e)}, status=404)
    return web.json_response(data)


async def camera_frame(request):
    drone = request.app["hub"].drones.get(request.match_info["drone"])
    if drone is None or drone.camera.jpeg is None:
        return web.Response(status=404, text="geen beeld")
    return web.Response(body=drone.camera.jpeg, content_type="image/jpeg",
                        headers={"Cache-Control": "no-store"})


async def index(request):
    return web.FileResponse(os.path.join(WEB_DIR, "index.html"),
                            headers={"Cache-Control": "no-cache"})


@web.middleware
async def no_cache(request, handler):
    """Na een update van de code altijd de nieuwe versie in de browser."""
    response = await handler(request)
    if request.path.startswith("/web/") and not request.path.startswith("/web/vendor/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


async def on_startup(app):
    # Ruime pool voor acties waar de server op wacht (bijv. parameter lezen), zodat die niet vastloopt
    asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor(max_workers=64))
    app["broadcaster"] = asyncio.create_task(broadcaster(app))
    # Meteen zoeken welke drones aan staan.
    asyncio.get_running_loop().run_in_executor(None, app["hub"].scan)
    # Xbox-controller via USB, gelezen door het paneel zelf (gui/gamepad.py)
    app["hub"].loop = asyncio.get_running_loop()
    loop = asyncio.get_running_loop()
    hub = app["hub"]
    # Nieuwe instellingen (bijv. een drone die vanzelf is toegevoegd) meteen naar alle browsers
    hub.on_config = lambda: asyncio.run_coroutine_threadsafe(broadcast(app, json.dumps(hub.config_message())), loop)
    app["hub"].gamepad.start()
    # Het brein van Buzz is een aparte lokale service; mislukt starten, dan werkt de rest gewoon
    loop.run_in_executor(None, buzz.start)


async def on_shutdown(app):
    hub = app["hub"]
    buzz.stop()
    hub.mission.stop()
    await app["scripts"].stop()
    hub.land_all()
    await asyncio.sleep(config.LAND_TIME + 0.5)
    for d in hub.drones.values():
        if d.scf is not None:
            d.mode = "idle"
            await asyncio.get_running_loop().run_in_executor(None, d.disconnect)
    app["broadcaster"].cancel()


def create_app(sim):
    os.makedirs(config.DATA_DIR, exist_ok=True)
    app = web.Application(middlewares=[api.security, no_cache])
    app["hub"] = Hub(sim)
    app["hub"].app = app
    app["scripts"] = scripts_mod.ScriptRunner(
        app["hub"], sim, lambda payload: broadcast(app, json.dumps(payload)))
    api.setup_routes(app)
    app.router.add_get("/", index)
    app.router.add_get("/ws", websocket)
    app.router.add_get("/api/settings", get_settings)
    app.router.add_post("/api/settings", post_settings)
    app.router.add_get("/api/sessions", get_sessions)
    app.router.add_get("/api/sessions/{name}", get_replay)
    app.router.add_get("/api/camera/{drone}", camera_frame)
    app.router.add_static("/web/", WEB_DIR)
    app.router.add_static("/data/", config.DATA_DIR)
    app.on_startup.append(on_startup)
    app.on_shutdown.append(on_shutdown)
    return app


def run(sim=False, port=None, host=None):
    port = port or admin.get("port")
    host = host or admin.get("bind_host")
    web.run_app(create_app(sim), host=host, port=port,
                print=lambda *_: print(f"Interface draait op http://localhost:{port}"))
