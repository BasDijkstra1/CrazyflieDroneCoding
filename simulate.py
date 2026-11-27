"""
Snelle simulatie zonder drones: test zoekpatroon, veiligheid en kaart in een paar seconden.

    python simulate.py                     alle drones, patroon uit de instellingen
    python simulate.py --pattern grid      ander patroon (wall, grid, bounce)
    python simulate.py --drones A          alleen drone A
    python simulate.py --fail A:30         drone A valt na 30 s uit

Gebruikt dezelfde safety, explorer, mapping, export en verslag als de echte vlucht.
De kamer komt uit de instellingen, met een doos erin (drivers/sim_world.py).
Voor een simulatie in echte tijd met de interface: python start_interface.py --sim
"""

import argparse
import math
import random
import time

import build_map
import config
from core.data_logger import CsvLogger
from core.drone_state import SharedState
from core.explorer import make_explorer
from core.mapping import LiveMapper
from core.safety import Action, allowed_rect, check, is_alive, remove_approach
from drivers.sim_world import inside_obstacle, ray_distance

SIM_DT = 1 / config.LOOP_HZ


def run(names=None, pattern=None, fail=None, seed=1, duration=None, quiet=False):
    """Geeft (samenvatting, kleinste afstand tussen drones, map) terug."""
    random.seed(seed)
    pattern = pattern or config.PATTERN
    drones = config.drones_for(names or list(config.DRONES))
    fail = fail or {}
    duration = duration or config.FLIGHT_TIME
    clock = [time.time()]
    shared = SharedState(drones, clock=lambda: clock[0])
    shared.on_log = (lambda text, level="info": None) if quiet else None
    logger = CsvLogger(config.DATA_DIR, drones)
    logger.write_info({"started": clock[0], "sim": True, "pattern": pattern,
                       "room": [config.ROOM[2], config.ROOM[3]], "flight_time": duration,
                       "min_dist": config.DRONE_MIN_DIST, "drones": drones})
    mapper = LiveMapper()
    explorers = {n: make_explorer(pattern, c) for n, c in drones.items()}
    pose = {n: [c["start"][0], c["start"][1], c["start_yaw"]] for n, c in drones.items()}
    flying = set(drones)
    min_dist = None
    reason = "vliegtijd voorbij"
    start = clock[0]

    while flying:
        clock[0] += SIM_DT
        now = clock[0]
        elapsed = now - start
        for n in list(flying):
            if n in fail and elapsed >= fail[n]:
                flying.discard(n)   # radio weg: geen data meer, andere drones moeten doorgaan
                continue
            x, y, yaw = pose[n]
            ranges = {s: ray_distance(x, y, yaw + off)
                      for s, off in (("front", 0), ("left", 90), ("back", 180), ("right", -90))}
            ranges["up"] = None
            shared.update_pose(n, x, y, drones[n]["height"], yaw)
            shared.update_ranges(n, ranges, 4.0)

        for n in list(flying):
            me = shared.get(n)
            others = shared.others(n)
            action, why, direction = check(me, others, drones[n], drones, elapsed,
                                           shared.stop_event, shared.done_event, now)
            if action == Action.LAND:
                flying.discard(n)
                shared.stop_drone(n)
                if why != "gestopt":
                    reason = why
                continue
            if action == Action.HOLD:
                vx = vy = rate = 0.0
            else:
                live = [o for o in others if is_alive(o, now)]
                rect = allowed_rect(drones[n], live, drones)
                vx, vy, rate = explorers[n].step(me, action, direction, rect, now)
                vx, vy = remove_approach(me, vx, vy, live)
            x, y, yaw = pose[n]
            a = math.radians(yaw)
            nx = x + (vx * math.cos(a) - vy * math.sin(a)) * SIM_DT
            ny = y + (vx * math.sin(a) + vy * math.cos(a)) * SIM_DT
            if inside_obstacle(nx, ny):
                raise AssertionError(f"{n} vloog tegen de doos op ({nx:.2f}, {ny:.2f})")
            x0, y0, x1, y1 = config.ROOM
            if not (x0 < nx < x1 and y0 < ny < y1):
                raise AssertionError(f"{n} vloog tegen de muur op ({nx:.2f}, {ny:.2f})")
            pose[n] = [nx, ny, yaw + rate * SIM_DT]

        live_names = [n for n in drones if n in flying]
        for i, a in enumerate(live_names):
            for b in live_names[i + 1:]:
                d = math.hypot(pose[a][0] - pose[b][0], pose[a][1] - pose[b][1])
                min_dist = d if min_dist is None else min(min_dist, d)
        for n in drones:
            s = shared.get(n)
            if n in flying or (n not in fail):
                logger.write(s, t=now)
            if n in flying:
                mapper.add(s, [(o.x, o.y) for o in shared.others(n) if o.has_pose])
        if int(elapsed / SIM_DT) % config.LOOP_HZ == 0:
            cov = mapper.coverage()
            if config.COVERAGE_TARGET > 0 and cov * 100 >= config.COVERAGE_TARGET:
                shared.done_event.set()
        if elapsed > duration + 5:
            break

    logger.write_info({"started": start, "sim": True, "pattern": pattern,
                       "room": [config.ROOM[2], config.ROOM[3]], "flight_time": duration,
                       "min_dist": config.DRONE_MIN_DIST, "drones": drones,
                       "end_reason": reason, "coverage_live": mapper.coverage()})
    logger.close()
    summary = build_map.run(logger.folder)
    summary["folder"] = logger.folder
    summary["duration"] = clock[0] - start
    if not quiet:
        print(f"Patroon {pattern}: dekking {summary['coverage'] * 100:.0f} % na "
              f"{summary['duration']:.0f} s, einde: {reason}")
        if min_dist is not None:
            print(f"Kleinste afstand tussen de drones: {min_dist:.2f} m")
    return summary, min_dist, mapper


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--drones", nargs="+", default=None)
    parser.add_argument("--pattern", choices=list(config.PATTERNS), default=None)
    parser.add_argument("--fail", nargs="*", default=[], help="bijv. A:30 = A valt na 30 s uit")
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()
    fail = {}
    for item in args.fail:
        name, sec = item.split(":")
        fail[name] = float(sec)
    run(args.drones, args.pattern, fail, args.seed)


if __name__ == "__main__":
    main()
