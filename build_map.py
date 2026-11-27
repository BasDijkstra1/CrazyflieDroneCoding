"""
Kaart, export en verslag maken van een vlucht. Gebeurt na elke vlucht vanzelf,
maar je kunt het ook later opnieuw doen:

    python build_map.py                          laatste vlucht
    python build_map.py data/2026-11-26_193000   een specifieke vlucht
"""

import os
import sys

import config
from core.data_logger import latest_session, load_info, load_session
from core.export import downsample, export_all
from core.mapping import build_maps
from core.plotting import plot_maps
from core.report import write_report


def run(folder, show=False):
    """Geeft een samenvatting terug: dekking, bestanden en cijfers per drone."""
    session = load_session(folder)
    if not session or not any(session.values()):
        raise RuntimeError(f"Geen metingen gevonden in {folder}. Is de drone wel opgestegen?")
    info = load_info(folder)
    maps, tracks, hits = build_maps(session)
    combined = maps["Samen"]
    coverage = combined.coverage()
    heights = {n: c["height"] for n, c in info.get("drones", config.DRONES).items()}

    plot_maps(maps, tracks, os.path.join(folder, "kaart.png"), heights, coverage)
    files = ["kaart.png"] + export_all(folder, combined, downsample(hits))
    files += [f"drone_{n}.csv" for n in session] + ["logboek.txt", "info.json"]
    summary = write_report(folder, session, coverage, info, ["verslag.md"] + files)
    summary["files"] = ["verslag.md"] + [f for f in files if os.path.exists(os.path.join(folder, f))]

    print(f"Kaart en verslag klaar in {folder} (dekking {coverage * 100:.0f} %)")
    if show and hasattr(os, "startfile"):   # alleen op Windows: kaart meteen openen
        os.startfile(os.path.join(folder, "kaart.png"))
    return summary


if __name__ == "__main__":
    try:
        target = sys.argv[1] if len(sys.argv) > 1 else latest_session(config.DATA_DIR)
        run(target, show=True)
    except Exception as e:
        from core.errors import explain
        print(explain(e))
        sys.exit(1)
