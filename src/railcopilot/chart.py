"""The section controller's own picture: time across, distance up.

A sloping line is a train. Where two lines cross BETWEEN stations, two trains are
on the same single track, which is impossible. Crossings must sit ON a station line.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")   # draw to a file, no window needed
import matplotlib.pyplot as plt
import pandas as pd

from .section import Section

COLOURS = {"DN": "#257de0", "UP": "#f47230"}
INK, MUTED, GRID, SURFACE = "#191919", "#666666", "#e6e6e6", "#ffffff"


def draw(section: Section, table: pd.DataFrame, title: str, subtitle: str, path: Path) -> None:
    km = {s.code: s.km for s in section.stations}
    first, last = section.stations[0].name.title(), section.stations[-1].name.title()
    names = {"DN": f"{first} to {last}", "UP": f"{last} to {first}"}

    fig, ax = plt.subplots(figsize=(14, 7), facecolor=SURFACE)
    ax.set_facecolor(SURFACE)
    for (_, direction), g in table.sort_values("seq").groupby(["train", "direction"]):
        times, places = [], []
        for r in g.itertuples():
            times += [r.arr / 60, r.dep / 60]
            places += [km[r.station]] * 2
        for shift in (0, -24):   # second copy shows trains that run past midnight
            ax.plot([t + shift for t in times], places, color=COLOURS[direction], lw=1.6)
    for direction, label in names.items():
        ax.plot([], [], color=COLOURS[direction], lw=2, label=label)

    ax.set_yticks([s.km for s in section.stations], [s.name.title() for s in section.stations])
    ax.set_xticks(range(0, 25, 2), [f"{h:02d}:00" for h in range(0, 25, 2)])
    ax.set_xlim(0, 24)
    ax.invert_yaxis()
    ax.grid(color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(length=0, colors=MUTED)
    for side in ax.spines.values():
        side.set_visible(False)
    fig.suptitle(title, x=0.012, ha="left", fontsize=15, color=INK, fontweight="bold")
    fig.text(0.012, 0.915, subtitle, ha="left", fontsize=10.5, color=MUTED)
    ax.legend(loc="lower right", bbox_to_anchor=(1, 1.0), ncols=2, frameon=False, labelcolor=INK)
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150, facecolor=SURFACE)
    plt.close(fig)
