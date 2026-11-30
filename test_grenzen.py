"""
Test van de veiligheidsgrenzen, de border en de eigen route (zonder drones):

    python test_grenzen.py
"""

import math
import os
import shutil
import sys
import tempfile

TMP = tempfile.mkdtemp(prefix="cf_grenzen_")
os.environ["CF_SETTINGS_FILE"] = os.path.join(TMP, "settings.json")
os.environ["CF_DATA_DIR"] = TMP

import config  # noqa: E402
from core.safety import border_limit, border_rect, intersect  # noqa: E402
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


config._apply(config._normalize({"drones": [{"name": "A", "uri": "radio://0/80/2M/E7E7E7E701", "height": 0.4, "start": [0.5, 1.0], "start_yaw": 0.0},
         {"name": "B", "uri": "radio://0/80/2M/E7E7E7E702", "height": 0.6, "start": [0.5, 2.0], "start_yaw": 0.0}]}))
print("Zoeken: één drone op buurkanalen telt één keer")
from drivers.crazyflie import merge_duplicates
r = merge_duplicates(["radio://0/79/2M/E7E7E7E7E7", "radio://0/80/2M/E7E7E7E7E7", "radio://0/81/2M/E7E7E7E7E7",
                      "radio://0/80/250K/E7E7E7E7E7"])
check("buurkanalen en andere snelheid worden één drone, middelste kanaal op 2M", r == ["radio://0/80/2M/E7E7E7E7E7"], r)
r = merge_duplicates(["radio://0/79/2M/E7E7E7E7E7", "radio://0/80/2M/E7E7E7E7E7"], ["radio://0/80/2M/E7E7E7E7E7"])
check("bekende uri wint", r == ["radio://0/80/2M/E7E7E7E7E7"], r)
r = merge_duplicates(["radio://0/20/2M/E7E7E7E7E7", "radio://0/80/2M/E7E7E7E7E7", "radio://0/80/2M/E7E7E7E7E8"])
check("ver uit elkaar of ander adres blijven apart", len(r) == 3, r)
from core.sensors import decode_supervisor, supervisor_problem
check("gearmd is geen firmwarefout (kan-armen-bit staat dan uit)", supervisor_problem(decode_supervisor(0b1010)) is None)
check("niet armbaar en niet gearmd is wel een fout", supervisor_problem(decode_supervisor(0)) is not None)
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

check("snel schuifje: bereik 2.5 m", config.set_value("BORDER_RANGE", 2.5) == [] and config.BORDER_RANGE == 2.5)
check("snel schuifje boven het plafond geweigerd", config.set_value("BORDER_RANGE", 5) != [] and config.BORDER_RANGE == 2.5)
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
check("overlap van twee rechthoeken", intersect((0, 0, 4, 4), (1, -1, 3, 2)) == (1, 0, 3, 2))

print("Handbesturing met border en obstakels")
config.BORDER_RANGE = 1.0
d = link((1.0, 1.0))
d.t["x"] = 1.99
vx, vy, reason = d.limit(0.3, 0.0)
check("naar de rand: afgeremd met uitleg", vx < 0.05 and "border" in reason, (vx, reason))
d.t["x"] = 2.0
vx, vy, reason = d.limit(0.3, 0.0)
check("op de rand van de border niet verder", vx == 0.0 and "border" in reason)
vx, vy, reason = d.limit(-0.3, 0.0)
check("van de rand af is toegestaan", abs(vx + 0.3) < 1e-9)
d = link((1.0, 1.0), yaw=90.0)    # kijkt naar +y: vooruit is de y-richting
d.t["y"] = 2.0
vx, vy, reason = d.limit(0.3, 0.0)
check("border telt in kamerrichting, ook als de drone gedraaid is", abs(vx) < 1e-6 and "border" in reason, (vx, reason))
d = link((1.0, 1.0))
d.t["ranges"]["front"] = 0.2
vx, vy, reason = d.limit(0.3, 0.1)
check("obstakel voor: niet verder vooruit, rustig terug", vx < 0 and abs(vy - 0.1) < 1e-9 and "obstakel" in reason, (vx, vy, reason))
vx, vy, reason = d.limit(-0.3, 0.0)
check("achteruit weg van het obstakel mag", abs(vx + 0.3) < 1e-9)
d.t["ranges"].update(front=None, left=0.25)
vx, vy, reason = d.limit(0.0, 0.2)
check("obstakel links: niet naar links, rustig terug", vy < 0, vy)
d.t["ranges"].update(left=None, front=0.45)
vx, vy, reason = d.limit(0.3, 0.0)
check("vlak voor de grens remt hij al af", 0 < vx < 0.3 * 0.5, vx)
config.MAX_SPEED = 0.3
d.t["ranges"]["left"] = None
d._cmd = (0, 0, 0, 0)
d.mode = "manual"
d.move(1.0, -1.0, 0, 0)
check("snelheid beperkt tot de maximale snelheid", d._cmd[0] == 0.3 and d._cmd[1] == -0.3)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{sum(RESULTS)} van {len(RESULTS)} tests gelukt")
sys.exit(0 if all(RESULTS) else 1)
