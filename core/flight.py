"""
De vlucht van één drone: opstijgen, verkennen met de veiligheidscheck, landen.
Elke drone krijgt een eigen thread met deze functie.
"""

import time

import config
from core.commander import HoverCommander
from core.explorer import make_explorer
from core.safety import Action, allowed_rect, cage_rect, check, intersect, is_alive, remove_approach


def _takeoff(cmd, height, stop_event):
    steps = int(config.TAKEOFF_TIME * config.LOOP_HZ)
    for i in range(1, steps + 1):
        if stop_event.is_set():
            return
        cmd.hover(0, 0, 0, height * i / steps)
        time.sleep(1 / config.LOOP_HZ)
    for _ in range(config.LOOP_HZ):  # 1 seconde stil hangen
        if stop_event.is_set():
            return
        cmd.hover(0, 0, 0, height)
        time.sleep(1 / config.LOOP_HZ)


def land(cmd, current_z):
    steps = int(config.LAND_TIME * config.LOOP_HZ)
    for i in range(steps):
        cmd.hover(0, 0, 0, max(current_z * (1 - i / steps), 0.05))
        time.sleep(1 / config.LOOP_HZ)
    cmd.stop()


def fly(scf, name, cfg, shared, all_cfgs, pattern=None):
    cmd = HoverCommander(scf.cf.commander)
    height = cfg["height"]
    explorer = make_explorer(pattern or config.PATTERN, cfg)
    last_reason = None

    try:
        shared.log(f"{name}: opstijgen naar {height:.2f} m")
        _takeoff(cmd, height, shared.stop_event)
        start = time.time()

        while True:
            now = time.time()
            me = shared.get(name)
            others = shared.others(name)
            action, reason, direction = check(
                me, others, cfg, all_cfgs, now - start,
                shared.stop_event, shared.done_event, now,
            )
            if reason != last_reason:
                level = "warn" if action in (Action.HOLD, Action.LAND) else "info"
                shared.log(f"{name}: {reason}", level)
                last_reason = reason

            if action == Action.LAND:
                break
            if getattr(explorer, "finished", False):
                shared.log(f"{name}: route klaar", "ok")
                break
            if action == Action.HOLD:
                vx, vy, yaw_rate = 0.0, 0.0, 0.0
            else:
                live = [o for o in others if is_alive(o, now)]
                rect = allowed_rect(cfg, live, all_cfgs)
                if pattern == "route":
                    rect = intersect(rect, cage_rect(cfg))   # een eigen route blijft binnen de kooi
                vx, vy, yaw_rate = explorer.step(me, action, direction, rect, now)
                vx, vy = remove_approach(me, vx, vy, live)

            cmd.hover(vx, vy, yaw_rate, height)
            time.sleep(1 / config.LOOP_HZ)

    except Exception as e:
        # Alleen deze drone stopt. De andere ziet hem als uitgevallen en vliegt door.
        shared.log(f"{name}: fout tijdens de vlucht ({e})", "error")
        raise
    finally:
        shared.stop_drone(name)
        z = min(max(shared.get(name).z, 0.05), height)
        shared.log(f"{name}: landen")
        try:
            land(cmd, z)
        except Exception:
            pass  # verbinding weg: de drone stopt zelf als er geen commando's meer komen
