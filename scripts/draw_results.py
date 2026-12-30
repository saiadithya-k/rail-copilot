"""Draw the main result: how much avoidable delay does each method remove, and when?"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parents[1] / "results"
COLOUR = {"Look-ahead": "#257de0", "RL": "#f47230", "Co-pilot": "#00b894"}
MARK = {"Look-ahead": "o", "RL": "D", "Co-pilot": "s"}
INK, MUTED = "#191919", "#666666"


def interval(x):
    means = np.random.default_rng(0).choice(x, (4000, len(x))).mean(1)
    return np.percentile(means, [2.5, 97.5])


if __name__ == "__main__":
    s = pd.read_csv(OUT / "summary.csv", keep_default_na=False)
    s = s[s.fog != "all"].copy()
    for c in ("vs_priority", "ci_low", "ci_high", "avoidable_delay"):
        s[c] = s[c].astype(float)
    cells = list(dict.fromkeys(zip(s.fog, s.traffic)))
    fig, ax = plt.subplots(figsize=(10, 6), facecolor="white")
    for row, (fog, traffic) in enumerate(cells):
        part = s[(s.fog == fog) & (s.traffic == traffic)].set_index("method")
        base = part.loc["Priority", "avoidable_delay"]
        for shift, name in zip((-0.22, 0, 0.22), COLOUR):
            r = part.loc[name]
            x, lo, hi = (100 * r[c] / base for c in ("vs_priority", "ci_low", "ci_high"))
            ax.plot([lo, hi], [row + shift] * 2, color=COLOUR[name], lw=2)
            ax.plot(x, row + shift, MARK[name], color=COLOUR[name], ms=8, mec="white", mew=1.5,
                    label=name if row == 0 else None)
    ax.axvline(0, color=MUTED, lw=1)
    fogs = {"none": "No fog", "light": "Light fog", "dense": "Dense fog (never trained on)"}
    ax.set_yticks(range(len(cells)), [f"{fogs[f]}, {t} freight" for f, t in cells], color=INK)
    ax.invert_yaxis()
    ax.set_xlabel("Change in avoidable delay compared with the priority rule, %  (left is better)", color=MUTED)
    ax.grid(axis="x", color="#e6e6e6"); ax.set_axisbelow(True); ax.tick_params(length=0, colors=MUTED)
    for side in ax.spines.values():
        side.set_visible(False)
    fig.suptitle("RL wins clearly without fog; in fog its lead shrinks", x=0.02, ha="left", fontsize=14,
                 fontweight="bold", color=INK)
    fig.text(0.02, 0.905, "60 unseen simulated days per row. Bars are 95% confidence intervals.", color=MUTED)
    ax.legend(ncols=3, frameon=False, loc="lower left", bbox_to_anchor=(0, 1.0))
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(OUT / "who_wins.png", dpi=150)

    t = pd.read_csv(OUT / "full_days.csv", keep_default_na=False)
    wide = t.pivot_table(index=["fog", "traffic", "seed"], columns="method", values="avoidable_delay")
    diff = wide["RL"] - wide["Look-ahead"]
    print("RL minus look-ahead, average per day (negative = RL better)")
    for cell, d in diff.groupby(["fog", "traffic"], sort=False):
        lo, hi = interval(d.values)
        print(f"  {cell}: {d.mean():.0f}  [{lo:.0f}, {hi:.0f}]  {'clear' if hi < 0 or lo > 0 else 'NOT clear'}")
    change = wide["RL"] - wide["Priority"]
    print("RL worst day vs priority:", change.max(), " co-pilot worst day:", (wide["Co-pilot"] - wide["Priority"]).max())
