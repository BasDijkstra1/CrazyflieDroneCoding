"""
Test alles zonder drones. Draai dit na elke wijziging in de code:

    python test_alles.py

Duurt ongeveer een minuut. Aan het eind staat hoeveel tests gelukt zijn.
Er wordt niets in je eigen data/ map of settings.json geschreven.
"""

import math
import os
import shutil
import sys
import tempfile
import threading
import time
import traceback

import config

TMP = tempfile.mkdtemp(prefix="cf_test_")
config.DATA_DIR = TMP
config.SETTINGS_FILE = os.path.join(TMP, "settings.json")

from core.drone_state import DroneState  # noqa: E402
from core.errors import explain  # noqa: E402
from core.explorer import PATTERNS, make_explorer  # noqa: E402
from core.safety import Action, allowed_rect, check, remove_approach  # noqa: E402
from gui import admin  # noqa: E402,F401  (leest admin.json; in de tests doen alle drones mee)
config.set_drone_max(8)
TEST_DRONES = [{"name": "A", "uri": "radio://0/80/2M/E7E7E7E701", "height": 0.4, "start": [0.5, 1.0], "start_yaw": 0.0},
              {"name": "B", "uri": "radio://0/80/2M/E7E7E7E702", "height": 0.6, "start": [0.5, 2.0], "start_yaw": 0.0}]


def reseed():
    """Standaard is er geen drone; de tests gebruiken A en B."""
    config._apply(config._normalize({"drones": TEST_DRONES}))


reseed()

RESULTS = []


def test(func):
    RESULTS.append(func)
    return func


def state(name, x, y, yaw=0.0, **kw):
    s = DroneState(name, x=x, y=y, z=0.4, yaw=yaw, has_pose=True, updated=time.time(), vbat=4.0)
    for k, v in kw.items():
        setattr(s, k, v)
    return s


# ---------------------------------------------------------------- instellingen

@test
def standaard_instellingen_kloppen():
    assert config.validate(config.current_settings()) == []


@test
def foute_instellingen_geven_duidelijke_melding():
    s = config.current_settings()
    s["drones"][1]["start"] = [0.5, 1.1]
    s["ROOM_LENGTH"] = 0.2
    errors = config.validate(s)
    assert any("Lengte" in e for e in errors), errors
    s = config.current_settings()
    s["drones"][1]["start"] = [0.6, 1.1]
    assert any("te dicht" in e for e in config.validate(s))
    s = config.current_settings()
    s["drones"][0]["uri"] = "abc"
    assert any("radio://" in e for e in config.validate(s))


@test
def opslaan_en_inlezen():
    s = config.current_settings()
    s["FLIGHT_TIME"] = 42
    assert config.save(s) == []
    assert config.FLIGHT_TIME == 42.0
    assert config.load() == []
    assert config.FLIGHT_TIME == 42.0
    with open(config.SETTINGS_FILE, "w") as f:
        f.write("{kapot")
    problems = config.load()
    assert problems and config.FLIGHT_TIME == config.DEFAULTS["FLIGHT_TIME"]
    os.remove(config.SETTINGS_FILE)
    reseed()


@test
def zones_en_voorrang_voor_1_2_en_3_drones():
    one = config.resolve_drones([{"name": "A", "uri": "radio://x", "height": 0.4, "start": [1, 1]}], 3.5)
    assert one["A"]["zone"] == (0.0, 3.5)
    three = config.resolve_drones([
        {"name": "A", "uri": "radio://x", "height": 0.4, "start": [1, 0.5]},
        {"name": "B", "uri": "radio://y", "height": 0.8, "start": [1, 1.5]},
        {"name": "C", "uri": "radio://z", "height": 0.6, "start": [1, 2.5]}], 3.5)
    assert three["A"]["zone"] == (0.0, 1.0) and three["B"]["zone"] == (1.0, 2.0)
    assert three["C"]["zone"] == (2.0, 3.5)
    assert three["B"]["priority"] > three["C"]["priority"] > three["A"]["priority"]


# ---------------------------------------------------------------- veiligheid

@test
def noodstop_accu_en_tijd_laten_landen():
    cfgs = config.DRONES
    stop, done = threading.Event(), threading.Event()
    me = state("A", 1, 1)
    assert check(me, [], cfgs["A"], cfgs, 0, stop, done)[0] == Action.GO
    stop.set()
    assert check(me, [], cfgs["A"], cfgs, 0, stop, done)[0] == Action.LAND
    stop.clear()
    assert check(state("A", 1, 1, vbat=3.2), [], cfgs["A"], cfgs, 0, stop, done)[0] == Action.LAND
    assert check(me, [], cfgs["A"], cfgs, config.FLIGHT_TIME + 1, stop, done)[0] == Action.LAND
    done.set()
    assert check(me, [], cfgs["A"], cfgs, 0, stop, done)[0] == Action.LAND


@test
def lage_voorrang_wacht_bij_andere_drone():
    cfgs = config.DRONES
    low, high = sorted(cfgs, key=lambda n: cfgs[n]["priority"])
    a, b = state(low, 2.0, 1.5), state(high, 2.3, 1.5)
    ev = threading.Event()
    assert check(a, [b], cfgs[low], cfgs, 0, ev)[0] == Action.HOLD
    assert check(b, [a], cfgs[high], cfgs, 0, ev)[0] in (Action.TURN, Action.GO)


@test
def niet_de_kamer_uit_vliegen():
    cfgs = config.DRONES
    ev = threading.Event()
    x1 = config.ROOM[2] - config.ROOM_MARGIN
    me = state("A", x1 - 0.05, 1.0, yaw=0.0)
    action, reason, direction = check(me, [], cfgs["A"], cfgs, 0, ev)
    assert action == Action.TURN and direction in (1, -1), reason
    me = state("A", x1 - 0.05, 1.0, yaw=180.0)   # terug de kamer in: mag
    assert check(me, [], cfgs["A"], cfgs, 0, ev)[0] == Action.GO


@test
def gebied_wordt_groter_als_andere_drone_uitvalt():
    cfgs = config.DRONES
    other = state("B", 0.5, 2.0)
    with_b = allowed_rect(cfgs["A"], [other], cfgs)
    without_b = allowed_rect(cfgs["A"], [], cfgs)
    assert with_b[3] < without_b[3], (with_b, without_b)
    stale = state("B", 0.5, 2.0, updated=time.time() - 5)
    ev = threading.Event()
    me = state("A", 1.0, with_b[3] - 0.05, yaw=90.0)
    assert check(me, [other], cfgs["A"], cfgs, 0, ev)[0] == Action.TURN
    assert check(me, [stale], cfgs["A"], cfgs, 0, ev)[0] == Action.GO


@test
def niet_naar_andere_drone_toe_bewegen():
    me, other = state("A", 1.0, 1.0), state("B", 1.4, 1.0)
    vx, vy = remove_approach(me, 0.3, 0.1, [other])
    assert abs(vx) < 1e-9 and abs(vy - 0.1) < 1e-9
    vx, vy = remove_approach(me, -0.3, 0.0, [other])   # wegvliegen mag
    assert abs(vx + 0.3) < 1e-9


@test
def alle_patronen_geven_geldige_commandos():
    rect = allowed_rect(config.DRONES["A"], [], config.DRONES)
    for p in PATTERNS:
        ex = make_explorer(p, config.DRONES["A"])
        for i, front in enumerate((None, 0.3, 1.0, 0.2, None)):
            me = state("A", 1.0, 1.0, yaw=i * 30, front=front, right=0.5)
            out = ex.step(me, Action.GO, None, rect, time.time() + i)
            assert len(out) == 3 and all(math.isfinite(v) for v in out), (p, out)


@test
def foutmeldingen_in_gewone_taal():
    assert "Staat hij aan" in explain(Exception("Too many packets lost"))
    assert "Crazyradio" in explain(Exception("Cannot find a Crazyradio Dongle"))
    assert explain(ValueError("iets raars")).startswith("Er ging iets mis")


# ---------------------------------------------------------------- simulatie

@test
def simulatie_elk_patroon_zonder_botsing():
    import simulate
    for p in PATTERNS:
        summary, min_dist, _ = simulate.run(None, p, quiet=True, duration=90)
        assert summary["coverage"] >= 0.85, (p, summary["coverage"])
        assert min_dist is None or min_dist >= config.DRONE_MIN_DIST, (p, min_dist)


@test
def simulatie_drone_valt_uit_andere_gaat_door():
    import simulate
    old = config.COVERAGE_TARGET
    config.COVERAGE_TARGET = 0
    try:
        summary, _, _ = simulate.run(None, "wall", fail={"A": 15}, quiet=True, duration=90)
    finally:
        config.COVERAGE_TARGET = old
    assert summary["coverage"] >= 0.9, summary["coverage"]
    assert summary["drones"]["B"]["duur_s"] > 80


@test
def simulatie_met_drie_drones():
    import simulate
    s = config.current_settings()
    s["drones"].append({"name": "C", "uri": "radio://0/80/2M/E7E7E7E703", "height": 0.8,
                        "start": [0.5, 3.0], "start_yaw": 0.0})
    s["drones"][0]["start"] = [0.5, 0.5]
    s["drones"][1]["start"] = [0.5, 1.75]
    assert config.save(s) == []
    try:
        for p in PATTERNS:
            summary, min_dist, _ = simulate.run(None, p, quiet=True, duration=90)
            assert min_dist >= config.DRONE_MIN_DIST, (p, min_dist)
            assert summary["coverage"] >= 0.85, (p, summary["coverage"])
    finally:
        os.remove(config.SETTINGS_FILE)
        reseed()


@test
def export_en_verslag():
    import simulate
    summary, _, _ = simulate.run(["A"], "grid", quiet=True, duration=40)
    folder = summary["folder"]
    for f in ("kaart.png", "kaart_raster.csv", "punten.csv", "puntenwolk.ply", "verslag.md", "info.json"):
        assert os.path.getsize(os.path.join(folder, f)) > 0, f
    with open(os.path.join(folder, "puntenwolk.ply")) as fh:
        lines = fh.read().splitlines()
    count = int(next(l for l in lines if l.startswith("element vertex")).split()[-1])
    assert count == len(lines) - lines.index("end_header") - 1 and count > 50


# ---------------------------------------------------------------- echte tijd, zelfde code als de interface

@test
def missie_via_hub_met_nepdrones():
    from gui.hub import Hub
    hub = Hub(sim=True, echo=False)
    assert hub.mission.start(12, "bounce")
    time.sleep(4)
    hub.drones["A"].simulate_failure()
    while hub.mission.active or hub.mission.busy:
        time.sleep(0.3)
    result = hub.mission.result
    assert result and result["files"], result
    names = [f["name"] for f in result["files"]]
    assert "verslag.md" in names and "puntenwolk.ply" in names
    deadline = time.time() + 15
    while hub.drones["A"].status != "connected" and time.time() < deadline:
        time.sleep(0.3)
    assert hub.drones["A"].status == "connected", "A is niet opnieuw verbonden"
    assert hub.sessions() and hub.replay(result["session"])["drones"]
    for d in hub.drones.values():
        d.disconnect()


@test
def handbesturing_blijft_in_de_kamer():
    from gui.hub import Hub
    hub = Hub(sim=True, echo=False)
    a = hub.drones["A"]
    assert a.connect()
    time.sleep(1.0)
    a.takeoff()
    time.sleep(3.0)
    assert a.mode == "manual"
    end = time.time() + 5
    while time.time() < end:
        a.move(-0.5, 0, 0, 0)   # achteruit, tegen de muur
        time.sleep(0.1)
    assert a.t["x"] > config.ROOM[0] + config.ROOM_MARGIN - 0.15, a.t["x"]
    a.land()
    time.sleep(3.0)
    assert a.mode == "idle"
    a.disconnect()


@test
def zoeken_verbinden_en_motortest():
    from gui.hub import Hub
    hub = Hub(sim=True, echo=False)
    found = hub.scan()
    names = {f["name"] for f in found}
    assert {"A", "B"} <= names and None in names, found   # A, B en een nieuwe drone
    try:
        results = hub.check_all(motor_test=True)
        # precies één nieuwe drone gevonden: die is er meteen bij gekomen (C)
        assert results == {"A": True, "B": True, "C": True}, results
        assert all(len(hub.drones[n].motor_result["motors"]) == 4 for n in results)
        assert hub.drones["A"].status == "connected" and hub.drones["A"].mode == "idle"
        for d in hub.drones.values():
            d.disconnect()
    finally:
        if os.path.exists(config.SETTINGS_FILE):
            os.remove(config.SETTINGS_FILE)
        reseed()


@test
def zoeken_tegelijk_wacht_en_niet_tijdens_vliegen():
    from gui.hub import Hub
    hub = Hub(sim=True, echo=False)
    first = {}
    t = threading.Thread(target=lambda: first.setdefault("r", hub.scan()))
    t.start()
    time.sleep(0.2)
    assert hub.scan_state["busy"]
    second = hub.scan()                     # wacht op de lopende zoektocht in plaats van leeg terug te geven
    t.join()
    assert second and second == first["r"], (second, first)
    assert not hub.scan_state["busy"] and hub.scan_state["progress"] == 1.0
    a = hub.drones["A"]
    assert a.connect()
    time.sleep(1.0)
    a.takeoff()
    time.sleep(2.5)
    before = hub.scan_state["time"]
    hub.scan()
    assert hub.scan_state["time"] == before and not hub.scan_state["busy"], "zoeken tijdens vliegen"
    a.land()
    time.sleep(3.0)
    a.disconnect()


@test
def opstijgen_op_imu_flow_deck_komt_erbij():
    from gui.hub import Hub
    hub = Hub(sim=True, echo=False)
    a = hub.drones["A"]
    assert a.connect()
    time.sleep(1.0)
    hist = a.scf.body.param.history
    from gui import admin
    a.takeoff()
    assert ("motion.disable", "1") not in hist, hist  # standaard: Flow deck gewoon aan
    a.land()
    time.sleep(3.0)
    admin._data["takeoff_imu"] = True                 # Admin: opstijgen op IMU
    a.takeoff()
    admin._data["takeoff_imu"] = False
    assert ("motion.disable", "1") in hist, hist      # vlak boven de grond zonder Flow deck
    off = hist.index(("motion.disable", "1"))
    assert hist.index(("kalman.resetEstimation", "1"), off) > off   # eerst uit, dan positie op nul
    time.sleep(3.0)
    assert ("motion.disable", "0") in hist[off:] and a.t["zrange"] >= 0.15, (hist, a.t["zrange"])
    assert a.scf.body.param.values["motion.disable"] == "0"
    a.land()
    time.sleep(3.0)
    a.disconnect()


@test
def xbox_controller_via_usb_bestuurt_de_drone():
    import struct
    from gui.hub import Hub
    from gui.gamepad import Gamepad, EVENT, JS_AXIS, JS_BUTTON, JS_INIT
    hub = Hub(sim=True, echo=False)
    fifo = os.path.join(TMP, "js0")
    os.mkfifo(fifo)
    pad = Gamepad(hub, pattern=fifo)
    pad._find_loop = lambda: pad._read(fifo)        # meteen deze "controller" lezen
    pad.start()
    w = open(fifo, "wb", buffering=0)
    ev = lambda value, kind, num: w.write(EVENT.pack(0, value, kind, num))   # noqa: E731
    ev(0, JS_BUTTON | JS_INIT, 0)                   # beginstand: A niet ingedrukt, geen opstijgen
    time.sleep(0.3)
    assert pad.name is not None
    a = hub.drones["A"]
    hub.selected = "A"
    assert a.connect()
    time.sleep(1.0)
    ev(1, JS_BUTTON, 0); ev(0, JS_BUTTON, 0)        # A: opstijgen
    end = time.time() + 15
    while a.mode != "manual" and time.time() < end:
        time.sleep(0.2)
    assert a.mode == "manual", a.mode
    time.sleep(2.5)
    x0 = a.t["x"]
    ev(-32767, JS_AXIS, 4)                          # rechter stick omhoog: vooruit
    time.sleep(2.0)
    ev(0, JS_AXIS, 4)
    assert a.t["x"] > x0 + 0.1, (x0, a.t["x"])
    ev(1, JS_BUTTON, 1); ev(0, JS_BUTTON, 1)        # B: landen
    end = time.time() + 8
    while a.mode != "idle" and time.time() < end:
        time.sleep(0.2)
    assert a.mode == "idle"
    w.close()
    time.sleep(0.3)
    assert pad.name is None                          # losgekoppeld gemerkt
    pad.stop()
    a.disconnect()


@test
def controllerknop_start_en_stopt_het_open_script():
    import asyncio
    import threading
    from gui.hub import Hub
    from gui.gamepad import Gamepad
    from gui.scripts import ScriptRunner
    hub = Hub(sim=True, echo=False)
    loop = asyncio.new_event_loop()
    threading.Thread(target=loop.run_forever, daemon=True).start()

    async def nothing(payload):
        pass
    runner = ScriptRunner(hub, True, nothing)
    hub.app, hub.loop = {"scripts": runner}, loop
    pad = Gamepad(hub, pattern=os.path.join(TMP, "geen_controller"))
    assert config.CONTROLLER["buttons"].get("7") == "script"     # standaardindeling: knop 7
    name = "zz_controller_test.py"
    runner.save(name, "import time\nprint('hoi')\ntime.sleep(20)\n")
    try:
        pad.do("script")                                # nog niets open: melding, niets gestart
        time.sleep(0.5)
        assert not runner.running()
        runner.read(name)                               # openen in het tabblad Scripts
        pad.do("script")
        end = time.time() + 5
        while not runner.running() and time.time() < end:
            time.sleep(0.1)
        assert runner.running() and runner.name == name
        pad.do("script")                                # nog een keer: stoppen
        end = time.time() + 8
        while runner.running() and time.time() < end:
            time.sleep(0.1)
        assert not runner.running()
    finally:
        asyncio.run_coroutine_threadsafe(runner.stop(), loop).result(10)
        runner.delete(name)
        loop.call_soon_threadsafe(loop.stop)


@test
def na_het_landen_gaan_de_motoren_snel_uit():
    from gui.hub import Hub
    hub = Hub(sim=True, echo=False)
    a = hub.drones["A"]
    assert a.connect()
    time.sleep(1.0)
    threading.Thread(target=a.takeoff, daemon=True).start()
    end = time.time() + 15
    while a.mode != "manual" and time.time() < end:
        time.sleep(0.2)
    assert a.mode == "manual", a.mode
    time.sleep(3.0)
    body = a.scf.body
    t0 = time.time()
    a.land()
    while body.active and time.time() < t0 + 6:
        time.sleep(0.02)
    took = time.time() - t0
    # voorheen: hele daalcurve plus 0,3 s op 3 cm; nu uit zodra de hoogtemeter de grond ziet
    assert not body.active and took < config.LAND_TIME + 0.2, took
    time.sleep(0.3)
    assert not body.armed                            # ontarmd: de propellers draaien niet stationair door
    end = time.time() + 5
    while a.mode != "idle" and time.time() < end:
        time.sleep(0.1)
    assert a.mode == "idle"
    a.disconnect()


def _hand_onder_de_drone(hold):
    """Hand in 0,6 s onder de drone (0,4 m/s), 5 s houden en weer weg. Geeft (hoogste, laagste, eind) echte hoogte."""
    from gui.hub import Hub
    from drivers import sim as sim_driver
    hub = Hub(sim=True, echo=False)
    a = hub.drones["A"]
    assert a.connect()
    time.sleep(1.0)
    threading.Thread(target=a.takeoff, daemon=True).start()
    end = time.time() + 15
    while a.mode != "manual" and time.time() < end:
        time.sleep(0.2)
    assert a.mode == "manual", a.mode
    a.target_z = 0.5                                 # hoger hangen: dan past er een hand van 25 cm onder
    time.sleep(4.0)
    a.set_hold_height(hold)
    time.sleep(1.5)
    body = a.scf.body
    z0 = body.z
    sim_driver.apply_fault(body, "under")
    zs = []
    end = time.time() + sim_driver.FAULT_TIME + 2.0
    while time.time() < end:
        zs.append(body.z)
        time.sleep(0.05)
    a.land()
    end = time.time() + 8
    while a.mode != "idle" and time.time() < end:
        time.sleep(0.2)
    a.disconnect()
    return max(zs) - z0, min(zs) - z0, zs[-1] - z0


@test
def hoogte_vasthouden_negeert_een_hand_eronder():
    up, down, last = _hand_onder_de_drone(hold=True)
    assert up < 0.08 and down > -0.08 and abs(last) < 0.05, (up, down, last)   # zonder vasthouden: 0,25 m


@test
def zonder_hoogte_vasthouden_stijgt_hij_mee_met_de_hand():
    up, down, last = _hand_onder_de_drone(hold=False)
    assert up > 0.18 and abs(last) < 0.05, (up, down, last)


@test
def zonder_drone_zoeken_voegt_de_drone_toe():
    from gui.hub import Hub
    from drivers.crazyflie import merge_duplicates
    # één drone die op buurkanalen en een andere snelheid antwoordt, telt één keer
    r = merge_duplicates(["radio://0/79/2M/E7E7E7E7E7", "radio://0/80/2M/E7E7E7E7E7",
                          "radio://0/81/2M/E7E7E7E7E7", "radio://0/80/250K/E7E7E7E7E7"])
    assert r == ["radio://0/80/2M/E7E7E7E7E7"], r
    assert len(merge_duplicates(["radio://0/20/2M/E7E7E7E7E7", "radio://0/80/2M/E7E7E7E7E7"])) == 2
    config._apply(config._normalize({"drones": []}))
    old_max = config.drone_max()
    config.set_drone_max(1)
    try:
        hub = Hub(sim=True, echo=False)
        assert hub.drones == {}
        hub.check_all(motor_test=False)
        assert list(config.DRONES) == ["A"] and "A" in hub.drones, list(config.DRONES)
        assert hub.drones["A"].status == "connected"
        hub.drones["A"].disconnect()
    finally:
        config.set_drone_max(old_max)
        if os.path.exists(config.SETTINGS_FILE):
            os.remove(config.SETTINGS_FILE)
        reseed()


@test
def motortest_meldt_fout_als_firmware_het_niet_kan():
    from gui.hub import Hub
    hub = Hub(sim=True, echo=False)
    a = hub.drones["A"]
    assert a.connect()
    del a.scf.body.param.values["motorPowerSet.m3"]   # alsof motor 3 niet aan te sturen is
    assert a.motor_test() is False
    assert a.mode == "idle" and a.status == "connected"
    assert a.scf.body.param.values["motorPowerSet.enable"] == "0"   # na afloop weer uit
    a.disconnect()


@test
def gevonden_drone_toevoegen():
    from gui.hub import Hub
    hub = Hub(sim=True, echo=False)
    hub.scan()
    new = next(f["uri"] for f in hub.scan_state["found"] if not f["name"])
    try:
        name = hub.add_found(new)
        assert name == "C" and "C" in config.DRONES and "C" in hub.drones
        assert hub.name_for_uri(new) == "C"
    finally:
        if os.path.exists(config.SETTINGS_FILE):
            os.remove(config.SETTINGS_FILE)
        reseed()


@test
def opstijgen_armt_de_drone_eerst():
    from gui.hub import Hub
    hub = Hub(sim=True, echo=False)
    a = hub.drones["A"]
    assert a.connect()
    time.sleep(1.0)
    assert a.scf.body.armed is False          # zoals bij jouw drone: niet vanzelf gearmd
    a.takeoff()
    time.sleep(3.0)
    assert a.scf.body.armed and a.t["z"] > 0.25, a.t["z"]
    a.land()
    time.sleep(3.0)
    assert a.mode == "idle" and a.scf.body.armed is False   # na landen weer ontwapend
    a.takeoff()                                              # tweede keer moet ook lukken
    time.sleep(3.0)
    assert a.t["z"] > 0.25, a.t["z"]
    a.land()
    time.sleep(3.0)
    a.disconnect()


@test
def armen_apart_daarna_opstijgen():
    from core.sensors import decode_supervisor, supervisor_problem
    assert supervisor_problem(decode_supervisor(0b1010)) is None    # gearmd: kan-armen-bit uit is geen fout
    assert supervisor_problem(decode_supervisor(0)) is not None
    from gui.hub import Hub
    hub = Hub(sim=True, echo=False)
    a = hub.drones["A"]
    assert a.connect()
    time.sleep(1.0)
    assert a.arm() is True
    time.sleep(0.5)
    assert a.scf.body.armed and a.mode == "idle" and a.t["z"] < 0.05   # armen laat hem niet opstijgen
    ok, items = a.preflight(log=False)
    assert ok, [i["text"] for i in items if not i["ok"]]           # gearmd is geen firmwarefout
    assert a.disarm() is True and a.scf.body.armed is False
    assert a.arm() is True
    a.takeoff()
    time.sleep(3.5)
    assert a.t["z"] > 0.25, a.t["z"]
    a.land()
    time.sleep(3.0)
    assert a.mode == "idle"
    a.disconnect()


@test
def noodstop_zet_motoren_direct_uit_en_ontarmt():
    from gui.hub import Hub
    hub = Hub(sim=True, echo=False)
    a = hub.drones["A"]
    assert a.connect()
    time.sleep(1.0)
    a.takeoff()
    time.sleep(3.0)
    assert a.t["z"] > 0.25, a.t["z"]
    t0 = time.time()
    hub.emergency()
    assert time.time() - t0 < 0.2                        # de noodstop wacht nergens op
    time.sleep(0.3)
    assert a.scf.body.armed is False                     # direct ontarmd
    assert all(m == 0 for m in a.scf.body._motor_values()), a.scf.body._motor_values()
    time.sleep(2.5)
    assert a.mode == "idle"
    a.disconnect()


@test
def noodstop_tijdens_voorbereiden_stijgt_niet_alsnog_op():
    import threading
    from gui.hub import Hub
    hub = Hub(sim=True, echo=False)
    a = hub.drones["A"]
    assert a.connect()
    time.sleep(1.0)
    threading.Thread(target=a.takeoff, daemon=True).start()
    time.sleep(0.3)
    assert a._preparing
    hub.emergency()
    time.sleep(4.0)
    assert a.mode == "idle" and a.t["z"] < 0.05, (a.mode, a.t["z"])
    a.disconnect()


@test
def vergrendelde_drone_geeft_duidelijke_uitleg():
    from gui.hub import Hub
    hub = Hub(sim=True, echo=True)
    a = hub.drones["A"]
    assert a.connect()
    a.scf.body.locked = True                   # na een noodstop in de firmware
    time.sleep(1.0)
    ok, items = a.preflight(log=False)
    assert not ok and any("uit en weer aan" in i["text"] for i in items), items
    logs = []
    hub.log = lambda text, level="info": logs.append(text)
    ok, why = a.ensure_armed()
    assert not ok and "vergrendeld" in why
    a.scf.body.locked = False
    a.disconnect()


@test
def decks_herkennen_en_testen():
    from gui.hub import Hub
    hub = Hub(sim=True, echo=False)
    a, b = hub.drones["A"], hub.drones["B"]
    assert a.connect() and b.connect()
    time.sleep(1.0)
    assert set(a.decks_present) == {"bcFlow2", "bcMultiranger", "bcBuzzer"}, a.decks_present
    assert a.deck_test("bcBuzzer") is None                      # jij beoordeelt of je het hoort
    assert ("sound.effect", "6") in a.scf.body.param.history
    assert a.scf.body.param.values["sound.effect"] == "0"       # daarna weer stil
    b.deck_test("bcLedRing")
    assert ("ring.effect", "7") in b.scf.body.param.history
    assert b.scf.body.param.values["ring.effect"] == "6"        # oude effect terug
    assert a.deck_test("bcLedRing") is False                    # zit niet op A

    # Multi-ranger: hand voor elke sensor
    t = threading.Thread(target=lambda: setattr(a, "_r", a.deck_test("bcMultiranger")))
    t.start()
    for s in ("front", "back", "left", "right", "up"):
        a.scf.body.override = {f"range.{s}": 150}
        time.sleep(0.3)
    t.join()
    assert a._r is True, a.deck_results
    # Flow deck: optillen
    a.scf.body.override = {"range.zrange": 20}
    t = threading.Thread(target=lambda: setattr(a, "_r", a.deck_test("bcFlow2")))
    t.start()
    time.sleep(0.5)
    a.scf.body.override = {"range.zrange": 320}
    t.join()
    assert a._r is True, a.deck_results
    a.scf.body.override = {}
    # logwaarden volgen
    a.watch(["motion.squal", "pm.vbat", "bestaat.niet"])
    time.sleep(0.5)
    w = a.snapshot()["watch"]
    assert set(w) == {"motion.squal", "pm.vbat"} and w["pm.vbat"] > 3.5, w
    a.disconnect()
    b.disconnect()


@test
def andere_drone_zonder_flow_deck_verbinden_en_testen():
    from gui.hub import Hub
    hub = Hub(sim=True, echo=False)
    hub.scan()
    new = next(f["uri"] for f in hub.scan_state["found"] if not f["name"])
    try:
        name = hub.add_found(new)
        c = hub.drones[name]
        assert c.connect(), "verbinden moet lukken, ook zonder Flow deck"
        time.sleep(1.0)
        assert set(c.decks_present) == {"bcAI", "bcBuzzer", "bcLedRing", "bcUSD"}
        assert all(v is None for v in c.t["ranges"].values())    # geen Multi-ranger: geen nepafstanden
        ok, items = c.preflight(log=False)
        assert not ok and any("Geen Flow" in i["text"] for i in items)
        c.takeoff()
        assert c.mode == "idle"                                   # opstijgen geweigerd
        assert c.motor_test() is True                             # motortest kan wel
        assert c.deck_test("bcUSD") is True
        assert c.deck_test("bcAI") is True, c.deck_results        # camerabeeld via (nep)wifi
        assert c.camera.jpeg and c.camera.jpeg[:2] == bytes([0xFF, 0xD8])
        c.camera_stop()
        results = hub.check_all()                                 # zoeken, verbinden, testen
        assert results.get(name) is True and c.deck_results["bcBuzzer"]["ok"] is None
        # missie: C doet niet mee, A en B wel
        logs = []
        old_log = hub.log
        hub.log = lambda text, level="info": (logs.append(text), old_log(text, level))
        assert hub.mission.start(8, "bounce")
        assert set(hub.mission.names) == {"A", "B"}, hub.mission.names
        assert any(f"{name}: doet niet mee" in l for l in logs)
        while hub.mission.active or hub.mission.busy:
            time.sleep(0.3)
        for d in hub.drones.values():
            d.disconnect()
    finally:
        if os.path.exists(config.SETTINGS_FILE):
            os.remove(config.SETTINGS_FILE)
        reseed()



@test
def buzz_herkent_het_geinstalleerde_model():
    from gui import buzz

    assert buzz.has_model("qwen3.5:2b", ["qwen3.5:2b"]) and buzz.has_model("llama3.2", ["llama3.2:latest"])
    assert not buzz.has_model("qwen3.5:2b", ["qwen3:4b"])
    assert buzz._model_names([{"name": "qwen3.5:2b", "size": 1}, "llama3.2:latest"]) == ["qwen3.5:2b", "llama3.2:latest"]


@test
def buzz_krijgt_het_script_alleen_met_toestemming():
    from gui import buzz

    raw = {"code": "print(x)", "console": "a" * 5000, "diagnostics": "NameError", "drone_status": "ok",
           "geheim": "wachtwoord", "level": "Level 2"}
    zonder = buzz.clean_context(raw)
    assert "code" not in zonder and "geheim" not in zonder, zonder
    assert zonder["diagnostics"] == "NameError" and len(zonder["console"]) == buzz.LIMITS["console"]
    met = buzz.clean_context(raw, share_code=True)
    assert met["code"] == "print(x)" and "geheim" not in met, met
    assert buzz.clean_context("onzin") == {"course": "Drone Coding Challenge", "allowed_hint_level": 1}
    # Geselecteerde regels en cursorregel horen bij het script: ook alleen met toestemming
    raw2 = {"selected_code": "x = 1", "cursor_line": 4, "lesson": "Scripts", "section": "Scripts", "challenge": "Script: a.py",
            "previous_hints": ["Kijk naar de console.", "", 5, "x" * 400], "objectives": "geen lijst"}
    zonder = buzz.clean_context(raw2)
    assert "selected_code" not in zonder and "cursor_line" not in zonder, zonder
    assert zonder["lesson"] == "Scripts" and zonder["challenge"] == "Script: a.py" and "objectives" not in zonder, zonder
    assert zonder["previous_hints"] == ["Kijk naar de console.", "x" * 220], zonder
    met = buzz.clean_context(raw2, share_code=True)
    assert met["selected_code"] == "x = 1" and met["cursor_line"] == 4, met
    assert buzz.clean_context({"cursor_line": True}, share_code=True).get("cursor_line") is None


@test
def buzz_serveert_alleen_bestanden_uit_src():
    import tempfile
    from gui import buzz

    old = buzz.CHARACTER_DIR
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(os.path.join(d, "src"))
        open(os.path.join(d, "src", "buzz.js"), "w").write("//")
        open(os.path.join(d, "geheim.txt"), "w").write("x")
        buzz.CHARACTER_DIR = d
        try:
            assert buzz.character_file("buzz.js")
            assert buzz.character_file("../geheim.txt") is None
            assert buzz.character_file("/etc/passwd") is None
            assert buzz.character_file("bestaat_niet.js") is None
        finally:
            buzz.CHARACTER_DIR = old


@test
def buzz_praat_met_het_brein_en_valt_netjes_terug():
    """Met een nep-brein op een eigen poort: antwoord, verlopen sessie, en een brein dat er niet is."""
    import http.server
    import json as _json
    import threading
    from gui import admin, buzz

    seen = {"sessions": 0, "bodies": []}

    class Fake(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, data):
            raw = _json.dumps(data).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_POST(self):
            body = _json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))) or b"{}")
            if self.path == "/api/sessions":
                seen["sessions"] += 1
                return self._send(201, {"session_id": "s%d" % seen["sessions"]})
            if self.path.endswith("/messages"):
                seen["bodies"].append(body)
                if self.path == "/api/sessions/s1/messages":
                    return self._send(404, {"error": "Sessie verlopen."})
                return self._send(200, {"reply": {"message": "Hoi", "emotion": "friendly", "intensity": 0.5,
                                                  "gesture": "nod", "attention": "none"}, "coaching": None, "fallback": None})
            self._send(200, {"cleared": True})

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    if not admin._data:
        admin.load()
    keys = ("buzz_enabled", "buzz_port", "buzz_provider")
    saved = {k: admin._data.get(k) for k in keys}          # alleen in het geheugen, er wordt niets opgeslagen
    old_installed = buzz.installed
    try:
        admin._data.update({"buzz_enabled": True, "buzz_port": port, "buzz_provider": "mock"})
        buzz.installed = lambda: True
        buzz._session = None
        r = buzz.ask("Wat is NameError?", {"code": "print(x)", "diagnostics": "NameError"})
        assert r["ok"] and r["reply"]["message"] == "Hoi", r          # de verlopen sessie s1 is vervangen door s2
        assert seen["sessions"] == 2, seen
        sent = seen["bodies"][-1]
        assert len(sent["id"]) == 32 and sent["request"]["mode"] == "debugging", sent
        assert "code" not in sent["request"]["context"], sent           # niet aangevinkt: geen script mee
        r = buzz.ask("  ")
        assert not r["ok"]
        server.shutdown()
        server.server_close()
        r = buzz.ask("hoi")
        assert not r["ok"] and "rest van het paneel werkt" in r["error"], r   # brein weg: nette melding
    finally:
        buzz.installed = old_installed
        buzz._session = None
        admin._data.update(saved)


def main():
    ok = 0
    start = time.time()
    for func in RESULTS:
        name = func.__name__.replace("_", " ")
        t0 = time.time()
        try:
            func()
            ok += 1
            print(f"  OK    {name} ({time.time() - t0:.1f} s)")
        except Exception:
            print(f"  FOUT  {name}")
            traceback.print_exc()
    shutil.rmtree(TMP, ignore_errors=True)
    print(f"\n{ok} van {len(RESULTS)} tests gelukt in {time.time() - start:.0f} s")
    return 0 if ok == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
