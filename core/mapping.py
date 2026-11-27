"""
Van metingen naar een plattegrond (occupancy grid).

Elke meting is een straal vanaf de drone. De cellen langs de straal zijn vrij,
de cel aan het eind is bezet. Per cel wordt bijgehouden hoe zeker dat is
(log-odds): vaak bezet gezien -> zwart, vaak vrij gezien -> wit, nooit gezien -> grijs.

Dekking = het deel van de kamer dat minstens één keer gezien is (vrij of bezet).
"""

import math
import threading

import numpy as np

import config

SENSOR_ANGLES = {"front": 0.0, "left": 90.0, "back": 180.0, "right": -90.0}

HIT = 0.85
MISS = -0.40
CLAMP = 5.0
KNOWN = 0.35        # |log-odds| vanaf hier telt een cel als gezien
MIN_Z = 0.10        # m, metingen lager dan dit (op de grond) tellen niet mee


class OccupancyGrid:
    def __init__(self):
        self.cell = config.CELL_SIZE
        self.xmin, self.ymin = config.MAP_MIN
        self.xmax, self.ymax = config.MAP_MAX
        self.nx = int(math.ceil((self.xmax - self.xmin) / self.cell))
        self.ny = int(math.ceil((self.ymax - self.ymin) / self.cell))
        self.logodds = np.zeros((self.ny, self.nx))
        # Masker van de cellen binnen de kamer, voor de dekking.
        xs = self.xmin + (np.arange(self.nx) + 0.5) * self.cell
        ys = self.ymin + (np.arange(self.ny) + 0.5) * self.cell
        x0, y0, x1, y1 = config.ROOM
        self.room_mask = ((ys[:, None] > y0) & (ys[:, None] < y1)
                          & (xs[None, :] > x0) & (xs[None, :] < x1))

    @property
    def extent(self):
        return (self.xmin, self.xmin + self.nx * self.cell, self.ymin, self.ymin + self.ny * self.cell)

    def to_cell(self, x, y):
        ix = int(math.floor((x - self.xmin) / self.cell))
        iy = int(math.floor((y - self.ymin) / self.cell))
        if 0 <= ix < self.nx and 0 <= iy < self.ny:
            return ix, iy
        return None

    def add_ray(self, x, y, angle_deg, dist, hit):
        a = math.radians(angle_deg)
        dx, dy = math.cos(a), math.sin(a)
        end_cell = self.to_cell(x + dx * dist, y + dy * dist) if hit else None

        free = set()
        half = self.cell / 2
        for i in range(int(dist / half)):
            c = self.to_cell(x + dx * i * half, y + dy * i * half)
            if c is not None and c != end_cell:
                free.add(c)
        if free:
            ix, iy = zip(*free)
            iy, ix = np.array(iy), np.array(ix)
            self.logodds[iy, ix] = np.maximum(self.logodds[iy, ix] + MISS, -CLAMP)
        if end_cell is not None:
            ix, iy = end_cell
            self.logodds[iy, ix] = min(self.logodds[iy, ix] + HIT, CLAMP)

    def probability(self):
        return 1.0 / (1.0 + np.exp(-self.logodds))

    def coverage(self):
        """Deel van de kamer (0..1) dat minstens één keer gezien is."""
        total = int(self.room_mask.sum())
        if total == 0:
            return 0.0
        seen = (np.abs(self.logodds) >= KNOWN) & self.room_mask
        return float(seen.sum()) / total

    def occupied_cells(self, threshold=0.7):
        """(x, y) van het midden van elke cel die waarschijnlijk bezet is."""
        iy, ix = np.nonzero(self.probability() >= threshold)
        return [(self.xmin + (i + 0.5) * self.cell, self.ymin + (j + 0.5) * self.cell)
                for i, j in zip(ix, iy)]


def rays_from(x, y, yaw, ranges):
    """Geeft per horizontale sensor (hoek, afstand, raak) terug."""
    out = []
    for sensor, offset in SENSOR_ANGLES.items():
        d = ranges.get(sensor)
        angle = yaw + offset
        if d is None or d > config.MAX_RANGE:
            out.append((angle, config.MAX_RANGE, False))
        else:
            out.append((angle, d, True))
    return out


def _near_any(px, py, positions):
    return any(math.hypot(px - ox, py - oy) < config.OTHER_DRONE_RADIUS for ox, oy in positions)


class LiveMapper:
    """Kaart die tijdens de vlucht meegroeit. Thread-safe."""

    def __init__(self):
        self.grid = OccupancyGrid()
        self._lock = threading.Lock()

    def add(self, state, other_positions=()):
        if not state.has_pose or state.z < MIN_Z:
            return  # op de grond meten de sensoren vooral de vloer
        ranges = {s: getattr(state, s) for s in SENSOR_ANGLES}
        with self._lock:
            for angle, d, hit in rays_from(state.x, state.y, state.yaw, ranges):
                if hit:
                    a = math.radians(angle)
                    hit = not _near_any(state.x + d * math.cos(a), state.y + d * math.sin(a),
                                        other_positions)
                self.grid.add_ray(state.x, state.y, angle, d, hit)

    def coverage(self):
        with self._lock:
            return self.grid.coverage()


class _Track:
    """Positie van een drone opzoeken op een bepaald tijdstip."""

    def __init__(self, rows):
        rows = [r for r in rows if r["x"] is not None]
        self.t = np.array([r["t"] for r in rows])
        self.x = np.array([r["x"] for r in rows])
        self.y = np.array([r["y"] for r in rows])

    def position_at(self, t):
        if len(self.t) == 0:
            return None
        i = int(np.clip(np.searchsorted(self.t, t), 0, len(self.t) - 1))
        if abs(self.t[i] - t) > 0.5:  # andere drone vloog toen niet
            return None
        return self.x[i], self.y[i]


def build_grid(session, names, hits=None):
    """
    Bouwt een kaart uit de metingen van de drones in names.
    hits: lijst waar de geraakte punten (x, y, z, drone) in komen, voor de export.
    """
    grid = OccupancyGrid()
    tracks = {n: _Track(rows) for n, rows in session.items()}

    for name in names:
        others = [tr for n, tr in tracks.items() if n != name]
        for row in session[name]:
            if row["x"] is None or (row["z"] is not None and row["z"] < MIN_Z):
                continue
            positions = [p for p in (tr.position_at(row["t"]) for tr in others) if p]
            for angle, d, hit in rays_from(row["x"], row["y"], row["yaw"], row):
                if hit:
                    a = math.radians(angle)
                    px, py = row["x"] + d * math.cos(a), row["y"] + d * math.sin(a)
                    hit = not _near_any(px, py, positions)
                    if hit and hits is not None:
                        hits.append((px, py, row["z"] or 0.0, name))
                grid.add_ray(row["x"], row["y"], angle, d, hit)
            if hits is not None and row.get("up") is not None and row["up"] < config.MAX_RANGE:
                hits.append((row["x"], row["y"], (row["z"] or 0.0) + row["up"], name))
    return grid


def build_maps(session):
    """Eén kaart per drone (per hoogte) en één gecombineerde kaart, plus alle geraakte punten."""
    maps = {}
    if len(session) > 1:
        for name in session:
            maps[f"Drone {name}"] = build_grid(session, [name])
    hits = []
    maps["Samen"] = build_grid(session, list(session), hits)
    tracks = {n: _Track(rows) for n, rows in session.items()}
    return maps, {n: (tr.x, tr.y) for n, tr in tracks.items()}, hits
