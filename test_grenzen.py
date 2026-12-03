"""
Test van de veiligheidsgrenzen, en de border (zonder drones):

    python test_grenzen.py
"""

import os
import shutil
import sys
import tempfile

TMP = tempfile.mkdtemp(prefix="cf_grenzen_")
os.environ["CF_SETTINGS_FILE"] = os.path.join(TMP, "settings.json")
os.environ["CF_DATA_DIR"] = TMP

import config  # noqa: E402
from core.safety import border_limit, border_rect  # noqa: E402
from gui.drone_link import DroneLink  # noqa: E402

RESULTS = []


def check(name, cond, extra=""):
    RESULTS.append(bool(cond))
    print(f"  {'OK  ' if cond else 'FOUT'}  {name}" + (f"  ({extra})" if extra and not cond else ""))


class FakeHub:
    sim = True
    drones = {}

    def log(self, *args, **kw):
        pass


def link(start=(1.0, 1.0), yaw=0.0):
    cfg = {"uri": "radio://0/80/2M/E7E7E7E701", "height": 0.4, "start": start, "start_yaw": 0.0,
           "zone": (0.0, 3.5), "priority": 0}
    d = DroneLink("A", cfg, FakeHub())
    d.t.update(x=start[0], y=start[1], z=0.4, yaw=yaw)
    return d


# Standaard is er geen drone; deze test gebruikt A en B
config._apply(config._normalize({"drones": [
    {"name": "A", "uri": "radio://0/80/2M/E7E7E7E701", "height": 0.4, "start": [0.5, 1.0], "start_yaw": 0.0},
    {"name": "B", "uri": "radio://0/80/2M/E7E7E7E702", "height": 0.6, "start": [0.5, 2.0], "start_yaw": 0.0}]}))
print("Grenzen en plafonds")
config.set_limits({"MAX_HEIGHT": 1.0, "MAX_SPEED": 0.5, "BORDER_RANGE": 3.0, "BATTERY_MIN": 3.4,
                   "BATTERY_TAKEOFF_MIN": 3.7, "OBSTACLE_MIN": 0.3})
info = config.limits_info()
check("hoogte: plafond 1.0, vaste grens 1.2", info["MAX_HEIGHT"]["limit"] == 1.0 and info["MAX_HEIGHT"]["hard"] == 1.2)
s = config.current_settings()
s["MAX_HEIGHT"] = 1.1
check("hoogte boven het plafond geweigerd", any("hoogstens" in e for e in config.validate(s)))
s["MAX_HEIGHT"] = 1.0
check("hoogte op het plafond mag", config.validate(s) == [])
s = config.current_settings()
s["BATTERY_MIN"] = 3.2
check("landen onder een lagere spanning dan de ondergrens geweigerd", any("minstens" in e for e in config.validate(s)))
s = config.current_settings()
s["FORWARD_SPEED"], s["MAX_SPEED"] = 0.4, 0.3
check("missiesnelheid boven de maximale snelheid geweigerd", any("hoger dan de maximale" in e for e in config.validate(s)))

config.set_limits({"MAX_HEIGHT": 5})
check("Admin kan de hoogte niet boven 1.2 m zetten", config.limits_info()["MAX_HEIGHT"]["limit"] == 1.2)
config.set_limits({"BATTERY_MIN": 1.0})
check("Admin kan de ondergrens niet onder de vaste grens zetten", config.limits_info()["BATTERY_MIN"]["limit"] == 3.0)
config.set_limits({"MAX_HEIGHT": 1.0, "BATTERY_MIN": 3.4})

check("snel schuifje: hoogte 0.9 m", config.set_value("MAX_HEIGHT", 0.9) == [] and config.MAX_HEIGHT == 0.9)
check("snel schuifje boven het plafond geweigerd", config.set_value("MAX_HEIGHT", 1.1) != [] and config.MAX_HEIGHT == 0.9)
check("border is geen schuifje meer", config.set_value("BORDER_RANGE", 2.5) != [])
check("snel schuifje voor een andere instelling geweigerd", config.set_value("ROOM_LENGTH", 9) != [])
check("snel schuifje: tekst geweigerd", config.set_value("MAX_HEIGHT", "abc") != [])

config.set_value("MAX_HEIGHT", 0.9)
config.set_limits({"MAX_HEIGHT": 0.5, "BORDER_RANGE": 1.0})
check("lager plafond zet de waarde van de student mee omlaag", config.MAX_HEIGHT == 0.5 and config.BORDER_RANGE == 1.0)
check("drone-hoogtes zakken mee", all(d["height"] <= 0.5 for d in config.DRONES.values()))
config.set_limits({"MAX_HEIGHT": 1.0, "BORDER_RANGE": 3.0})
config.set_drone_max(1)
check("één drone in gebruik: alleen A", list(config.DRONES) == ["A"] and len(config.current_settings()["drones"]) == 1)
check("B blijft bewaard", [d["name"] for d in config.all_drones()] == ["A", "B"])
config.set_drone_max(2)
check("twee drones in gebruik: A en B", list(config.DRONES) == ["A", "B"])

print("Border (vierkant rond de startplek)")
rect = (0.0, 0.0, 2.0, 2.0)
vx, vy, hit = border_limit(0.3, 0.0, 1.0, 1.0, rect)
check("midden van de border: niets afgeremd", (vx, vy, hit) == (0.3, 0.0, False))
vx, vy, hit = border_limit(0.3, 0.0, 1.9, 1.0, rect)
check("vlak bij de rand: naar buiten wordt afgeremd", hit and 0 < vx < 0.3, (vx, vy))
vx, vy, hit = border_limit(0.3, 0.2, 2.0, 1.0, rect)
check("op de rand: naar buiten kan niet, langs de rand wel", vx == 0.0 and vy == 0.2 and hit)
vx, vy, hit = border_limit(-0.3, 0.0, 2.0, 1.0, rect)
check("op de rand: naar binnen kan altijd", vx == -0.3 and not hit)
vx, vy, hit = border_limit(0.3, 0.0, 2.4, 1.0, rect)
check("buiten de border: alleen naar binnen", vx == 0.0)
vx, vy, hit = border_limit(0.0, -0.3, 1.0, 0.0, rect)
check("onderrand werkt ook", vy == 0.0 and hit)
config.BORDER_RANGE = 1.5
cfg = {"start": (1.0, 2.0)}
check("border is een vierkant rond de startplek", border_rect(cfg) == (-0.5, 0.5, 2.5, 3.5))

print("Handbesturing: geen muren op de geschatte positie, wel obstakels")
d = link((1.0, 1.0))
d.t["x"], d.t["y"] = 9.0, -5.0          # schatting ver buiten de kamer en de oude border
vx, vy, reason = d.limit(0.3, -0.3)
check("geen kamerrand of border meer: beweging blijft", abs(vx - 0.3) < 1e-9 and abs(vy + 0.3) < 1e-9 and reason == "", (vx, vy, reason))
d = link((1.0, 1.0))
d.t["ranges"]["front"] = 0.2
vx, vy, reason = d.limit(0.3, 0.1)
check("obstakel net gezien: wel stoppen, nog niet terugduwen", vx == 0.0 and "obstakel voor" in reason, (vx, reason))
d.t["ranges"]["back"] = 0.02
vx, vy, reason = d.limit(0.0, 0.0)
check("meting onder 5 cm is een fout: geen obstakel, niet duwen", vx == 0.0 and "achter" not in reason, (vx, reason))
d.t["ranges"]["back"] = None
d._near_since = {k: 0.0 for k in ("front", "back", "left", "right")}   # al lang binnen de grens
vx, vy, reason = d.limit(0.3, 0.1)
check("obstakel voor: niet verder vooruit, maar terug", vx < 0 and abs(vy - 0.1) < 1e-9 and "obstakel voor" in reason, (vx, vy, reason))
vx, vy, reason = d.limit(-0.3, 0.0)
check("achteruit weg van het obstakel mag", vx <= -0.3)
vx, vy, reason = d.limit(0.0, 0.0)
check("binnen de grens zonder sturen: schuift terug, niet harder dan ingesteld", -config.OBSTACLE_PUSH - 1e-9 <= vx < 0, vx)
d.t["ranges"]["front"] = 0.29
vx, vy, reason = d.limit(0.0, 0.0)
check("net binnen de grens: maar zacht terugduwen", -0.1 < vx < 0, vx)
d.t["ranges"].update(front=None, left=0.25)
d._near_since = {k: 0.0 for k in ("front", "back", "left", "right")}
vx, vy, reason = d.limit(0.0, 0.2)
check("obstakel links: niet naar links, maar weg", vy < 0, vy)
d.t["ranges"].update(left=None, front=0.42)
vx, vy, reason = d.limit(0.3, 0.0)
check("vlak voor de obstakelgrens al afremmen", 0 < vx < 0.3 * 0.6, vx)
d.t["ranges"]["front"] = 0.62
vx, vy, reason = d.limit(0.3, 0.0)
check("op volle snelheid eerder afremmen", 0 < vx < 0.3, vx)
vx, vy, reason = d.limit(0.05, 0.0)
check("langzaam op die afstand: nog niet afremmen", abs(vx - 0.05) < 1e-9, vx)
d.t["ranges"].update(front=0.2, back=0.2)
d._near_since = {k: 0.0 for k in ("front", "back", "left", "right")}
vx, vy, reason = d.limit(0.0, 0.0)
check("obstakel voor en achter: duwen heft elkaar op", abs(vx) < 1e-9, vx)
d.t["ranges"].update(front=None, back=None)
config.MAX_SPEED = 0.3
d.t["ranges"]["left"] = None
d._cmd = (0, 0, 0, 0)
d.mode = "manual"
d.move(1.0, -1.0, 0, 0)
check("snelheid beperkt tot de maximale snelheid", d._cmd[0] == 0.3 and d._cmd[1] == -0.3)

d = link((1.0, 1.0))
d.params = ["posCtlPid.zVelMax"]
sent = []
d.param_set = lambda n, v, quiet=False: sent.append((n, v))
config.CLIMB_SPEED = 0.25
d.apply_climb_speed()
check("stijgsnelheid gaat naar de firmware (posCtlPid.zVelMax)", sent == [("posCtlPid.zVelMax", 0.25)], sent)
d.mode = "manual"
d.move(0, 0, 0, 1.0)
check("omhoog sturen niet sneller dan de stijgsnelheid", abs(d._cmd[3] - 0.25) < 1e-9, d._cmd)

print("Hoogte vasthouden boven een hand")
import time as _t
from gui import drone_link as _dl
d = link((1.0, 1.0))
d._follow_ground(0.40, 0.40, False)
_t.sleep(0.05)
d._follow_ground(0.10, 0.40, False)
check("uit: een hand eronder verandert het doel niet", d.ground_offset == 0.0)
d.hold_height = True
d._z_sent = 0.40                                  # het paneel stuurde 0,40 m, de drone hing stil
_t.sleep(0.05)
d._follow_ground(0.40, 0.40, False)
_t.sleep(0.05)
d._follow_ground(0.10, 0.40, False)
check("aan: hand 30 cm onder de drone, doel 30 cm lager", abs(d.ground_offset + 0.30) < 0.02, d.ground_offset)
d._z_sent = 0.40 + d.ground_offset
_t.sleep(_dl.HOLD_SETTLE + 0.1)                   # hand ligt stil, schuifmoment voorbij
d._follow_ground(0.102, 0.10, False)
check("kleine schommeling telt niet", abs(d.ground_offset + 0.30) < 0.02, d.ground_offset)
before = d.ground_offset
_t.sleep(0.05)
d._follow_ground(0.40, 0.102, False)
check("hand weg: doel weer terug", abs(d.ground_offset) < 0.02, d.ground_offset)
d._z_sent = 0.40 + d.ground_offset
_t.sleep(_dl.HOLD_SETTLE + 0.1)
before = d.ground_offset
d._follow_ground(0.10, 0.40, True)
check("zelf stijgen of dalen telt niet als hand", d.ground_offset == before, d.ground_offset)
d._follow_ground(0.104, 0.10, False)
check("vlak na zelf sturen: niets meenemen (drone beweegt nog)", d.ground_offset == before, d.ground_offset)
d.set_hold_height(False)
check("uitzetten: weer de ondergrond volgen", d.ground_offset == 0.0)

print("Controller: knoppen en sticks instellen")
import copy
from gui.gamepad import Gamepad, AX_LX, AX_RY
g = Gamepad(FakeHub())
g.axes = {AX_LX: -32767, AX_RY: -32767}
saved = copy.deepcopy(config.CONTROLLER)
v = g.values()
check("standaard: stick vooruit is vooruit, linker stick draait", v["vx"] > 0 and v["yaw"] < 0, v)
config.CONTROLLER["axes"]["0"]["invert"] = False
check("draaien omkeren werkt", g.values()["yaw"] > 0)
config.CONTROLLER = {"axes": {"4": {"action": "dz", "invert": False}}, "buttons": {}}
v = g.values()
check("rechter stick kan ook hoger/lager worden", v["dz"] > 0 and v["vx"] == 0, v)
clean = config.clean_controller({"axes": {"x": {"action": "vx"}, "2": {"action": "vliegen"}, "3": {"action": "vy"}},
                                 "buttons": {"0": "takeoff", "1": "ontploffen"}})
check("onzin in de indeling wordt weggelaten", clean == {"axes": {"3": {"action": "vy", "invert": False}},
                                                          "buttons": {"0": "takeoff"}}, clean)
check("kapotte indeling wordt de standaard", config.clean_controller("x") == config.DEFAULTS["CONTROLLER"])
config.CONTROLLER = saved

print("Lampjes")
from gui.drone_link import rainbow_rgb  # noqa: E402
check("regenboog begint rood en loopt via geel, groen, cyaan, blauw en paars terug naar rood",
      [rainbow_rgb(i) for i in (0, 6, 12, 18, 24, 30, 36)] ==
      [(255, 0, 0), (255, 255, 0), (0, 255, 0), (0, 255, 255), (0, 0, 255), (255, 0, 255), (255, 0, 0)])
logs, sets = [], []


class LedHub(FakeHub):
    def log(self, text, *args, **kw):
        logs.append(text)


led = DroneLink("A", {"uri": "radio://0/80/2M/E7E7E7E701", "height": 0.4, "start": (1.0, 1.0), "start_yaw": 0.0,
                      "zone": (0.0, 3.5), "priority": 0}, LedHub())
led.param_set = lambda name, value, quiet=False: sets.append((name, value))
led.status, led.mode, led.scf = "connected", "idle", object()
led.params = ["colorLedBot.wrgb8888", "ring.effect"]
led.decks_present = {"bcColorLedBot"}
led.led_set("Bot", 255, 128, 0)
check("kleur van het Color LED deck gaat als één getal (W R G B)", sets == [("colorLedBot.wrgb8888", 0x00FF8000)], sets)
sets.clear(); logs.clear()
led.led_set("Top", 1, 2, 3)
check("bovenste Color LED deck zonder deck: melding en niets geschreven", not sets and any("zit niet" in t for t in logs), logs)
sets.clear(); logs.clear()
led.ring_set(7, 1, 2, 3)
check("LED-ring zonder ring deck: melding en niets geschreven", not sets and any("ring.effect" in t for t in logs), logs)
sets.clear()
led.decks_present = {"bcLedRing"}
led.ring_set(7, 10, 20, 30, head=True)
check("LED-ring: eerst de kleur, dan het effect, dan de koplampen",
      [n for n, _ in sets] == ["ring.solidRed", "ring.solidGreen", "ring.solidBlue", "ring.effect", "ring.headlightEnable"], sets)
led.status, led.mode, led.scf = "flying", "manual", object()
sets.clear()
led.ring_set(7, 1, 2, 3)
check("tijdens het vliegen kunnen de lampjes wel van kleur veranderen",
      [n for n, _ in sets] == ["ring.solidRed", "ring.solidGreen", "ring.solidBlue", "ring.effect"], sets)
led.status, led.scf = "offline", None
sets.clear(); logs.clear()
led.ring_set(7, 1, 2, 3)
check("zonder verbinding: melding en niets geschreven", not sets and logs, logs)

import threading as _th, time as _t  # noqa: E402
led.status, led.mode, led.scf = "connected", "idle", object()
sets.clear()
led._rainbow(lambda rgb, ch: [led.param_set(f"c{i}", rgb[i]) for i in ch], lambda: led.param_set("uit", 0), rounds=1)
check("regenboog schrijft alleen de kanalen die veranderen (minder radioverkeer)",
      len(sets) < 36 * 3 and sets[-1] == ("uit", 0), len(sets))
sets.clear(); logs.clear()
def boem(rgb, ch): raise RuntimeError("radio weg")
led._rainbow(boem, lambda: None, rounds=1)
check("regenboog stopt met melding na 5 mislukte stappen", any("lukt niet" in t for t in logs), logs)
sets.clear()
t0 = _th.Thread(target=led._rainbow, args=(lambda rgb, ch: led.param_set("regen", 1), lambda: led.param_set("uit", 0), 5))
t0.start(); _t.sleep(0.5)
led.ring_set(7, 9, 9, 9)
t0.join(3)
check("kleur kiezen tijdens een regenboog: de gekozen kleur blijft staan",
      [v for n, v in sets if n == "ring.solidBlue"][-1:] == [9] and sets[-1][0] != "regen", sets[-4:])

print("Sensoren calibreren")
cal_logs = []
led.hub.log = lambda text, *a, **k: cal_logs.append(text)
led.status, led.mode, led.scf = "connected", "idle", object()
led.snapshot = lambda: {"gyro": [0.2, -0.1, 0.1], "acc": [0.0, 0.0, 1.0], "roll": 0.4, "pitch": -0.3}
resets = []
led.reset_estimator = lambda quiet=False: resets.append(1)
check("calibreren: drone in orde", led.calibrate_sensors(0.6) is True and resets and any("in orde" in t for t in cal_logs), cal_logs)
cal_logs.clear()
led.snapshot = lambda: {"gyro": [3.0, 0.0, 0.0], "acc": [0.0, 0.0, 1.0], "roll": 0.0, "pitch": 0.0}
check("calibreren: grote gyro-afwijking geeft het advies om uit en aan te zetten",
      led.calibrate_sensors(0.6) is False and any("uit" in t and "gyroscoop" in t for t in cal_logs), cal_logs)
cal_logs.clear()
led.snapshot = lambda: {"gyro": [0, 0, 0], "acc": [0.0, 0.0, 1.0], "roll": 6.0, "pitch": 0.0}
check("calibreren: scheef staan wordt gemeld", led.calibrate_sensors(0.6) is False and any("scheef" in t for t in cal_logs), cal_logs)
cal_logs.clear(); resets.clear()
import itertools as _it  # noqa: E402
c = _it.count()
led.snapshot = lambda: {"gyro": [(next(c) % 2) * 20.0, 0, 0], "acc": [0.0, 0.0, 1.0], "roll": 0.0, "pitch": 0.0}
check("calibreren: een drone die beweegt wordt geweigerd, positie niet gereset", led.calibrate_sensors(0.6) is None and not resets, cal_logs)
led.mode = "manual"
cal_logs.clear()
check("calibreren in de lucht geweigerd", led.calibrate_sensors(0.6) is None and cal_logs)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{sum(RESULTS)} van {len(RESULTS)} tests gelukt")
sys.exit(0 if all(RESULTS) else 1)
