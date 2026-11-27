"""
Kaart en metingen exporteren voor andere programma's.

  kaart.png          plaatje van de kaart (zie plotting.py)
  kaart_raster.csv   elke kaartcel: x, y, kans op bezet, status
  punten.csv         alle gemeten punten op muren en obstakels: x, y, z, drone
  puntenwolk.ply     dezelfde punten als 3D-puntenwolk (openen in MeshLab of CloudCompare)
"""

import csv
import os

import numpy as np

from core.mapping import KNOWN

COLORS = [(78, 167, 252), (242, 153, 74), (187, 135, 252), (76, 183, 130)]


def export_grid_csv(grid, path):
    prob = grid.probability()
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["x", "y", "kans_bezet", "status"])
        for iy in range(grid.ny):
            for ix in range(grid.nx):
                lo = grid.logodds[iy, ix]
                status = "onbekend" if abs(lo) < KNOWN else ("bezet" if lo > 0 else "vrij")
                w.writerow([f"{grid.xmin + (ix + 0.5) * grid.cell:.3f}",
                            f"{grid.ymin + (iy + 0.5) * grid.cell:.3f}",
                            f"{prob[iy, ix]:.3f}", status])


def export_points_csv(hits, path):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["x", "y", "z", "drone"])
        for x, y, z, name in hits:
            w.writerow([f"{x:.3f}", f"{y:.3f}", f"{z:.3f}", name])


def export_ply(hits, path):
    names = sorted({h[3] for h in hits})
    color = {n: COLORS[i % len(COLORS)] for i, n in enumerate(names)}
    with open(path, "w") as f:
        f.write("ply\nformat ascii 1.0\n")
        f.write(f"element vertex {len(hits)}\n")
        f.write("property float x\nproperty float y\nproperty float z\n")
        f.write("property uchar red\nproperty uchar green\nproperty uchar blue\n")
        f.write("end_header\n")
        for x, y, z, name in hits:
            r, g, b = color[name]
            f.write(f"{x:.3f} {y:.3f} {z:.3f} {r} {g} {b}\n")


def export_all(folder, grid, hits):
    """Schrijft alle exportbestanden en geeft de bestandsnamen terug."""
    files = {
        "kaart_raster.csv": lambda p: export_grid_csv(grid, p),
        "punten.csv": lambda p: export_points_csv(hits, p),
        "puntenwolk.ply": lambda p: export_ply(hits, p),
    }
    for name, write in files.items():
        write(os.path.join(folder, name))
    return list(files)


def downsample(hits, cell=0.02):
    """Eén punt per 2 cm, zodat de puntenwolk niet onnodig groot wordt."""
    if not hits:
        return []
    keys = {}
    for h in hits:
        k = (int(np.floor(h[0] / cell)), int(np.floor(h[1] / cell)),
             int(np.floor(h[2] / cell)), h[3])
        keys.setdefault(k, h)
    return list(keys.values())
