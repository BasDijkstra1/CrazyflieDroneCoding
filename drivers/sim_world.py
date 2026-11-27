"""
De nepkamer voor de simulatie: de kamer uit de instellingen met een doos erin.
"""

import math

import config


def boxes():
    """Doos van 40 x 40 cm, iets rechts van het midden van de kamer."""
    x0, y0, x1, y1 = config.ROOM
    cx, cy = x0 + (x1 - x0) * 0.58, y0 + (y1 - y0) * 0.35
    return [(cx - 0.2, cy - 0.2, cx + 0.2, cy + 0.2)]


def ray_distance(x, y, angle_deg, box_list=None):
    """Afstand tot de eerste muur of doos in deze richting, None als verder dan MAX_RANGE."""
    x0, y0, x1, y1 = config.ROOM
    box_list = boxes() if box_list is None else box_list
    a = math.radians(angle_deg)
    dx, dy = math.cos(a), math.sin(a)
    step = 0.01
    for i in range(1, int(config.MAX_RANGE / step) + 1):
        px, py = x + dx * i * step, y + dy * i * step
        if not (x0 < px < x1 and y0 < py < y1):
            return i * step
        for bx0, by0, bx1, by1 in box_list:
            if bx0 < px < bx1 and by0 < py < by1:
                return i * step
    return None


def inside_obstacle(x, y, box_list=None):
    box_list = boxes() if box_list is None else box_list
    return any(bx0 < x < bx1 and by0 < y < by1 for bx0, by0, bx1, by1 in box_list)
