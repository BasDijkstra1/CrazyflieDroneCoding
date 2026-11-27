"""
Verslag van een vlucht: verslag.md, in gewone taal en klaar om in je stageverslag
te plakken. De cijfers komen uit de CSV-bestanden, dus het werkt ook achteraf.
"""

import math
import os
import time

import numpy as np

import config


def _track_stats(rows):
    rows = [r for r in rows if r["x"] is not None]
    if not rows:
        return None
    t = np.array([r["t"] for r in rows])
    x = np.array([r["x"] for r in rows])
    y = np.array([r["y"] for r in rows])
    z = np.array([r["z"] or 0.0 for r in rows])
    v = [r["vbat"] for r in rows if r["vbat"]]
    airborne = z > 0.1
    return {
        "metingen": len(rows),
        "duur_s": float(t[-1] - t[0]),
        "afstand_m": float(np.sum(np.hypot(np.diff(x), np.diff(y)))),
        "hoogte_m": float(np.median(z[airborne])) if airborne.any() else 0.0,
        "accu_start_v": float(np.median(v[:10])) if v else None,
        "accu_eind_v": float(np.median(v[-10:])) if v else None,
        "t": t, "x": x, "y": y, "airborne": airborne,
    }


def min_drone_distance(stats):
    """Kleinste horizontale afstand tussen twee drones die tegelijk in de lucht waren."""
    best = None
    names = [n for n, s in stats.items() if s]
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            sa, sb = stats[a], stats[b]
            if len(sb["t"]) < 2:
                continue
            for k in range(0, len(sa["t"]), 2):
                if not sa["airborne"][k]:
                    continue
                j = int(np.clip(np.searchsorted(sb["t"], sa["t"][k]), 0, len(sb["t"]) - 1))
                if abs(sb["t"][j] - sa["t"][k]) > 0.2 or not sb["airborne"][j]:
                    continue
                d = math.hypot(sa["x"][k] - sb["x"][j], sa["y"][k] - sb["y"][j])
                if best is None or d < best[0]:
                    best = (d, a, b)
    return best


def write_report(folder, session, coverage, info, files):
    stats = {n: _track_stats(rows) for n, rows in session.items()}
    closest = min_drone_distance(stats)
    started = info.get("started")
    when = time.strftime("%d-%m-%Y %H:%M", time.localtime(started)) if started else "onbekend"

    lines = [f"# Vluchtverslag {os.path.basename(folder)}", ""]
    lines += [f"- Datum: {when}"]
    if info.get("sim"):
        lines += ["- Soort: simulatie (geen echte drones)"]
    pattern = info.get("pattern")
    if pattern:
        lines += [f"- Zoekpatroon: {config.PATTERNS.get(pattern, pattern)}"]
    room = info.get("room")
    if room:
        lines += [f"- Kamer: {room[0]:.2f} x {room[1]:.2f} m"]
    if info.get("flight_time"):
        lines += [f"- Ingestelde vliegtijd: {info['flight_time']:.0f} s"]
    if info.get("end_reason"):
        lines += [f"- Einde: {info['end_reason']}"]
    lines += [f"- Dekking van de kamer: {coverage * 100:.0f} %"]
    if closest:
        lines += [f"- Kleinste afstand tussen drones: {closest[0]:.2f} m ({closest[1]} en {closest[2]}, "
                  f"minimaal ingesteld: {info.get('min_dist', config.DRONE_MIN_DIST):.2f} m)"]
    lines += ["", "## Per drone", "",
              "| Drone | Hoogte | Duur | Afgelegd | Accu start | Accu eind | Metingen |",
              "|---|---|---|---|---|---|---|"]
    for n, s in stats.items():
        if not s:
            lines.append(f"| {n} | - | - | - | - | - | 0 |")
            continue
        fmt_v = lambda v: f"{v:.2f} V" if v else "-"  # noqa: E731
        lines.append(f"| {n} | {s['hoogte_m'] * 100:.0f} cm | {s['duur_s']:.0f} s | "
                     f"{s['afstand_m']:.1f} m | {fmt_v(s['accu_start_v'])} | "
                     f"{fmt_v(s['accu_eind_v'])} | {s['metingen']} |")
    events = info.get("events", {})
    if events:
        lines += ["", "## Gebeurtenissen", ""]
        lines += [f"- {text}: {count}x" for text, count in sorted(events.items(), key=lambda e: -e[1])]
    lines += ["", "## Bestanden", ""]
    lines += [f"- `{f}`" for f in files]
    lines += ["", "Alle meldingen met tijd staan in `logboek.txt`.", ""]

    with open(os.path.join(folder, "verslag.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return {
        "coverage": coverage,
        "closest": closest[0] if closest else None,
        "drones": {n: {k: v for k, v in s.items() if k not in ("t", "x", "y", "airborne")}
                   for n, s in stats.items() if s},
    }
