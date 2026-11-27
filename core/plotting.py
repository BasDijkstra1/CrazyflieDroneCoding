"""Kaarten tekenen en opslaan als PNG."""

import matplotlib

matplotlib.use("Agg")  # werkt ook zonder scherm, bijvoorbeeld vanuit de interface

import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

import config  # noqa: E402

COLORS = ["#4ea7fc", "#f2994a", "#bb87fc", "#4cb782"]


def plot_maps(maps, tracks, out_path, heights=None, coverage=None):
    fig, axes = plt.subplots(1, len(maps), figsize=(6 * len(maps), 6), squeeze=False)
    names = list(tracks)

    for ax, (title, grid) in zip(axes[0], maps.items()):
        ax.imshow(grid.probability(), origin="lower", extent=grid.extent,
                  cmap="gray_r", vmin=0, vmax=1)
        x0, y0, x1, y1 = config.ROOM
        ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fill=False,
                               edgecolor="#e5484d", linestyle="--", linewidth=1, label="kamer"))
        for name, (xs, ys) in tracks.items():
            color = COLORS[names.index(name) % len(COLORS)]
            label = f"route {name}"
            if heights and name in heights:
                label += f" ({heights[name] * 100:.0f} cm)"
            ax.plot(xs, ys, linewidth=1, label=label, color=color)
            if len(xs):
                ax.plot(xs[0], ys[0], "o", markersize=5, color=color)
        if title == "Samen" and coverage is not None:
            title = f"Samen, dekking {coverage * 100:.0f} %"
        ax.set_title(title)
        ax.set_xlabel("x (m)")
        ax.set_ylabel("y (m)")
        ax.set_aspect("equal")
        ax.legend(loc="upper right", fontsize=8)

    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
