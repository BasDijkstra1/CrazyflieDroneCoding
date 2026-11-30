"""
Veiligheidsregels. Elke stuurcyclus vraagt de vlieg-thread hier wat mag.

Uitkomsten:
  GO    gewoon verder verkennen
  TURN  wegdraaien (rand van de kamer, eigen strook of andere drone vooruit)
  HOLD  stil zweven (andere drone te dichtbij en ik heb geen voorrang)
  LAND  landen (tijd op, accu leeg, kamer klaar of noodstop)
"""

import math
import time
from enum import Enum

import config


class Action(Enum):
    GO = "verkennen"
    TURN = "draaien"
    HOLD = "zweven"
    LAND = "landen"


def wrap(angle):
    """Hoek naar het bereik -180 .. 180 graden."""
    return (angle + 180.0) % 360.0 - 180.0


def horizontal_distance(a, b):
    return math.hypot(a.x - b.x, a.y - b.y)


def angle_to(me, other):
    """Hoek naar de andere drone, gezien vanuit mijn kijkrichting."""
    direction = math.degrees(math.atan2(other.y - me.y, other.x - me.x))
    return wrap(direction - me.yaw)


def is_alive(state, now):
    return state.has_pose and not state.stopped and now - state.updated <= config.STALE_TIME


def allowed_rect(my_cfg, live_others, all_cfgs):
    """
    Het gebied waarin deze drone mag vliegen: de kamer min de marge, en daarbinnen
    zijn eigen strook. Is er aan één kant geen werkende drone meer, dan schuift de
    grens aan die kant op naar de rand van de kamer. Zo neemt hij het werk over.
    """
    m = config.ROOM_MARGIN
    x0, y0, x1, y1 = config.ROOM
    x0, y0, x1, y1 = x0 + m, y0 + m, x1 - m, y1 - m
    my_y = my_cfg["start"][1]
    others_y = [all_cfgs[o.name]["start"][1] for o in live_others if o.name in all_cfgs]
    if any(y < my_y for y in others_y):
        y0 = max(y0, my_cfg["zone"][0])
    if any(y > my_y for y in others_y):
        y1 = min(y1, my_cfg["zone"][1])
    return x0, y0, x1, y1


def _outside(x, y, rect):
    x0, y0, x1, y1 = rect
    return math.hypot(max(x0 - x, 0.0, x - x1), max(y0 - y, 0.0, y - y1))


def fence_turn_direction(me, rect):
    """Geeft 1 (links), -1 (rechts) of None. Alleen als de drone naar buiten gaat."""
    a = math.radians(me.yaw)
    nx = me.x + config.FENCE_LOOKAHEAD * math.cos(a)
    ny = me.y + config.FENCE_LOOKAHEAD * math.sin(a)
    out_next = _outside(nx, ny, rect)
    if out_next <= 0.0 or out_next < _outside(me.x, me.y, rect):
        return None
    cx, cy = (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2
    cross = math.cos(a) * (cy - me.y) - math.sin(a) * (cx - me.x)
    return 1 if cross > 0 else -1


def check(me, others, my_cfg, all_cfgs, elapsed, stop_event, done_event=None, now=None):
    """Geeft (Action, reden, draairichting) terug."""
    now = time.time() if now is None else now
    if stop_event.is_set():
        return Action.LAND, "noodstop", None
    if me.stopped:
        return Action.LAND, "gestopt", None
    if done_event is not None and done_event.is_set():
        return Action.LAND, "kamer is in kaart gebracht", None
    if elapsed > config.FLIGHT_TIME:
        return Action.LAND, "vliegtijd voorbij", None
    if 0.0 < me.vbat < config.BATTERY_MIN:
        return Action.LAND, f"accu bijna leeg ({me.vbat:.2f} V)", None
    if not me.has_pose:
        return Action.HOLD, "wacht op positie", None
    if now - me.updated > config.STALE_TIME:
        return Action.LAND, "geen sensordata meer", None

    # Uitgevallen of gestopte drones tellen niet mee, zo vliegt de rest door.
    live = [o for o in others if is_alive(o, now) and o.name in all_cfgs]
    for other in live:
        other_cfg = all_cfgs[other.name]

        # Lage drone ziet met zijn bovensensor iets vlak boven zich: de hoge drone.
        if (my_cfg["height"] < other_cfg["height"] and me.up is not None
                and me.up < config.UP_MIN):
            return Action.HOLD, f"{other.name} vliegt boven mij", None

        if horizontal_distance(me, other) < config.DRONE_MIN_DIST:
            if my_cfg["priority"] < other_cfg["priority"]:
                return Action.HOLD, f"{other.name} te dichtbij, ik wacht", None
            side = angle_to(me, other)
            if abs(side) < 60.0:
                # Andere drone links van mij -> naar rechts draaien, en andersom.
                return Action.TURN, f"{other.name} vooruit, wegdraaien", (-1 if side > 0 else 1)

    direction = fence_turn_direction(me, allowed_rect(my_cfg, live, all_cfgs))
    if direction is not None:
        return Action.TURN, "grens van mijn gebied", direction

    return Action.GO, "verkennen", None


BORDER_SOFT = 0.30   # m, binnen deze afstand van de rand van de border remt de drone af


def border_rect(cfg):
    """De border: een vierkant rond de startplek van de drone, zijde 2 x BORDER_RANGE. (x0, y0, x1, y1)."""
    r = config.BORDER_RANGE
    sx, sy = cfg["start"]
    return sx - r, sy - r, sx + r, sy + r


def intersect(a, b):
    """Overlap van twee rechthoeken. Is er geen overlap, dan een rechthoek zonder oppervlak in het midden van a."""
    x0, y0 = max(a[0], b[0]), max(a[1], b[1])
    x1, y1 = min(a[2], b[2]), min(a[3], b[3])
    if x0 > x1:
        x0 = x1 = (a[0] + a[2]) / 2
    if y0 > y1:
        y0 = y1 = (a[1] + a[3]) / 2
    return x0, y0, x1, y1


def border_limit(wx, wy, x, y, rect, soft=BORDER_SOFT):
    """
    De border. wx, wy: gewenste snelheid in het assenstelsel van de kamer, x, y: positie van de drone.
    Het deel van de beweging dat naar buiten wijst wordt kleiner naarmate de drone de rand nadert en
    is nul op de rand (of erbuiten). Naar binnen en langs de rand sturen kan altijd.
    Geeft (wx, wy, geraakt) terug; geraakt is True als er iets is afgeremd.
    """
    x0, y0, x1, y1 = rect
    hit = False

    def brake(v, room):
        nonlocal hit
        if room <= 0.0:
            hit = True
            return 0.0
        if room < soft:
            hit = True
            return v * room / soft
        return v

    if wx > 0:
        wx = brake(wx, x1 - x)
    elif wx < 0:
        wx = brake(wx, x - x0)
    if wy > 0:
        wy = brake(wy, y1 - y)
    elif wy < 0:
        wy = brake(wy, y - y0)
    return wx, wy, hit


def remove_approach(me, vx, vy, live_others):
    """
    Haalt het deel van de beweging weg dat naar een andere drone toe gaat,
    zodra die dichterbij is dan DRONE_MIN_DIST + 10 cm. Zo blijft de afstand
    ook boven het minimum als beide drones bewegen.
    """
    a = math.radians(me.yaw)
    wx = vx * math.cos(a) - vy * math.sin(a)
    wy = vx * math.sin(a) + vy * math.cos(a)
    for o in live_others:
        dx, dy = o.x - me.x, o.y - me.y
        d = math.hypot(dx, dy)
        if 0 < d < config.DRONE_MIN_DIST + 0.10:
            ux, uy = dx / d, dy / d
            toward = wx * ux + wy * uy
            if toward > 0:
                wx, wy = wx - toward * ux, wy - toward * uy
    return wx * math.cos(a) + wy * math.sin(a), -wx * math.sin(a) + wy * math.cos(a)
