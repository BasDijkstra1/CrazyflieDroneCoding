"""
Zoekpatronen: hoe een drone door zijn deel van de kamer vliegt.

  wall    muur volgen: vliegt naar een muur en houdt die rechts van zich
  grid    raster: vliegt heen en weer in banen, zoals een grasmaaier
  bounce  stuiteren: rechtdoor tot er iets voor zit, dan een willekeurige draai
  route   eigen route: de waypoints uit het menu Waypoints

Elk patroon geeft per stap (vx, vy, yaw_rate) terug, in het assenstelsel van de
drone. vx = vooruit, vy = links, yaw_rate positief = tegen de klok in.
Een nieuw patroon toevoegen: maak een klasse met step() en zet hem in PATTERNS.
"""

import math
import random

import config
from core.safety import Action, wrap


def far(value):
    """None betekent dat de sensor niets ziet, dus veel ruimte."""
    return 9.9 if value is None else value


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


class _Base:
    def __init__(self, cfg):
        self.cfg = cfg
        self.turning = False
        self.target_yaw = 0.0
        self.turn_started = 0.0

    def start_turn(self, me, now, direction=None, angle=None):
        """direction: 1 = links, -1 = rechts, None = kant met de meeste ruimte."""
        if direction is None:
            direction = 1 if far(me.left) >= far(me.right) else -1
        if angle is None:
            angle = random.uniform(config.TURN_MIN_DEG, config.TURN_MAX_DEG)
        self.target_yaw = wrap(me.yaw + direction * angle)
        self.turn_started = now
        self.turning = True

    def continue_turn(self, me, now):
        """Geeft een draaicommando terug, of None als de draai klaar is."""
        if not self.turning:
            return None
        error = wrap(self.target_yaw - me.yaw)
        if abs(error) < 5.0 or now - self.turn_started > config.TURN_TIMEOUT:
            self.turning = False
            return None
        return 0.0, 0.0, math.copysign(config.TURN_RATE, error)

    @staticmethod
    def side_push(me):
        vy = 0.0
        if far(me.left) < config.SIDE_MIN:
            vy -= config.SIDE_SPEED
        if far(me.right) < config.SIDE_MIN:
            vy += config.SIDE_SPEED
        return vy


class Bounce(_Base):
    def step(self, me, action, direction, rect, now):
        turn = self.continue_turn(me, now)
        if turn:
            return turn
        if action == Action.TURN or far(me.front) < config.FRONT_STOP:
            self.start_turn(me, now, direction)
            return 0.0, 0.0, 0.0
        return config.FORWARD_SPEED, self.side_push(me), 0.0


class WallFollow(_Base):
    """Rechterhandregel. Eerst een muur zoeken, dan die rechts houden."""

    def __init__(self, cfg):
        super().__init__(cfg)
        self.found_wall = False
        self.curved = 0.0   # graden rechtsom gedraaid zonder muur te zien

    def step(self, me, action, direction, rect, now):
        turn = self.continue_turn(me, now)
        if turn:
            return turn
        dt = 1.0 / config.LOOP_HZ
        if action == Action.TURN:
            # Grens van het gebied telt als muur: linksom of naar het midden draaien.
            self.start_turn(me, now, direction, angle=90.0)
            self.found_wall = True
            self.curved = 0.0
            return 0.0, 0.0, 0.0
        if far(me.front) < config.FRONT_STOP:
            self.start_turn(me, now, 1, angle=90.0)
            self.found_wall = True
            self.curved = 0.0
            return 0.0, 0.0, 0.0
        if not self.found_wall:
            return config.FORWARD_SPEED, self.side_push(me), 0.0

        right = far(me.right)
        if right > config.WALL_DIST + 0.5:
            # Muur kwijt (hoek naar buiten): rechtsom een bocht maken.
            rate = -0.6 * config.TURN_RATE
            self.curved += abs(rate) * dt
            if self.curved > 360.0:
                self.found_wall = False   # rondje gedraaid zonder muur: opnieuw zoeken
                self.curved = 0.0
            return config.FORWARD_SPEED * 0.6, 0.0, rate
        self.curved = 0.0
        vy = _clamp(-1.5 * (right - config.WALL_DIST), -config.SIDE_SPEED, config.SIDE_SPEED)
        if far(me.left) < config.SIDE_MIN:
            vy = -config.SIDE_SPEED
        return config.FORWARD_SPEED, vy, 0.0


class Grid(_Base):
    """Heen en weer in banen langs x, binnen het eigen gebied."""

    def __init__(self, cfg):
        super().__init__(cfg)
        self.rect = None
        self.points = []
        self.index = 0
        self.point_started = 0.0

    def _plan(self, me, rect, now):
        x0, y0, x1, y1 = rect
        inset = 0.15
        lanes = []
        y = y0 + config.LANE_SPACING / 2
        while y <= y1 - config.LANE_SPACING / 2 + 1e-9:
            lanes.append(y)
            y += config.LANE_SPACING
        if not lanes:
            lanes = [(y0 + y1) / 2]
        if abs(me.y - lanes[-1]) < abs(me.y - lanes[0]):
            lanes.reverse()
        left_first = abs(me.x - (x0 + inset)) < abs(me.x - (x1 - inset))
        self.points = []
        for i, ly in enumerate(lanes):
            xs = [x0 + inset, x1 - inset]
            if (i % 2 == 0) != left_first:
                xs.reverse()
            self.points += [(xs[0], ly), (xs[1], ly)]
        self.rect = rect
        self.index = 0
        self.point_started = now

    def _next(self, now):
        self.index += 1
        self.point_started = now
        if self.index >= len(self.points):
            self.points.reverse()   # klaar: terug in omgekeerde volgorde
            self.index = 0

    def step(self, me, action, direction, rect, now):
        grown = self.rect is not None and (rect[3] - rect[1]) > (self.rect[3] - self.rect[1]) + 0.2
        if self.rect is None or grown:
            self._plan(me, rect, now)   # opnieuw plannen als het gebied groter wordt
        turn = self.continue_turn(me, now)
        if turn:
            return turn
        if action == Action.TURN:
            self.start_turn(me, now, direction)
            return 0.0, 0.0, 0.0

        tx, ty = self.points[self.index]
        dist = math.hypot(tx - me.x, ty - me.y)
        if dist < 0.15 or now - self.point_started > config.WAYPOINT_TIMEOUT:
            self._next(now)
            return 0.0, 0.0, 0.0
        error = wrap(math.degrees(math.atan2(ty - me.y, tx - me.x)) - me.yaw)
        if abs(error) > 25.0:
            return 0.0, 0.0, math.copysign(config.TURN_RATE, error)
        if far(me.front) < config.FRONT_STOP:
            self._next(now)   # iets in de weg: dit punt overslaan
            return 0.0, 0.0, 0.0
        speed = min(config.FORWARD_SPEED, 0.5 + dist)   # niet over het punt heen schieten
        rate = _clamp(2.0 * error, -config.TURN_RATE, config.TURN_RATE)
        return speed, self.side_push(me), rate


class Route(_Base):
    """Eigen route: vliegt de waypoints uit het menu Waypoints achter elkaar en blijft op het laatste punt hangen."""

    def __init__(self, cfg):
        super().__init__(cfg)
        from core import route_file
        # Punten staan in meters vanaf de startplek (x vooruit, y links, in de startrichting van de drone).
        # Hier worden ze omgerekend naar het assenstelsel van de kamer.
        sx, sy = cfg["start"]
        a = math.radians(cfg.get("start_yaw", 0.0))
        self.points = [(sx + math.cos(a) * p["x"] - math.sin(a) * p["y"],
                        sy + math.sin(a) * p["x"] + math.cos(a) * p["y"]) for p in route_file.load()]
        self.index = 0
        self.point_started = None

    @property
    def finished(self):
        """True als alle punten gevlogen zijn: de drone landt dan."""
        return bool(self.points) and self.index >= len(self.points)

    def step(self, me, action, direction, rect, now):
        if not self.points or self.index >= len(self.points):
            return 0.0, 0.0, 0.0
        if self.point_started is None:
            self.point_started = now
        turn = self.continue_turn(me, now)
        if turn:
            return turn
        if action == Action.TURN:
            self.start_turn(me, now, direction)
            return 0.0, 0.0, 0.0
        x0, y0, x1, y1 = rect
        tx = _clamp(self.points[self.index][0], x0 + 0.2, x1 - 0.2)
        ty = _clamp(self.points[self.index][1], y0 + 0.2, y1 - 0.2)
        dist = math.hypot(tx - me.x, ty - me.y)
        if dist < 0.15 or now - self.point_started > config.WAYPOINT_TIMEOUT:
            self.index += 1
            self.point_started = now
            return 0.0, 0.0, 0.0
        error = wrap(math.degrees(math.atan2(ty - me.y, tx - me.x)) - me.yaw)
        if abs(error) > 25.0:
            return 0.0, 0.0, math.copysign(config.TURN_RATE, error)
        if far(me.front) < config.FRONT_STOP:
            self.index += 1          # iets in de weg: dit punt overslaan
            self.point_started = now
            return 0.0, 0.0, 0.0
        speed = min(config.FORWARD_SPEED, 0.5 + dist)
        rate = _clamp(2.0 * error, -config.TURN_RATE, config.TURN_RATE)
        return speed, self.side_push(me), rate


PATTERNS = {"bounce": Bounce, "wall": WallFollow, "grid": Grid, "route": Route}


def make_explorer(pattern, cfg):
    return PATTERNS.get(pattern, WallFollow)(cfg)
