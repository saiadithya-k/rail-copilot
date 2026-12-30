"""Draw the result for the region in RAIL_REGION (south by default)."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from railcopilot.net.region import REGION

OUT = Path(__file__).resolve().parents[1] / "results"
COLOUR = {"Look-ahead": "#257de0", "RL": "#f47230", "Co-pilot": "#00b894", "Tamil Nadu agent": "#257de0"}
MARK = {"Look-ahead": "o", "RL": "D", "Co-pilot": "s", "Tamil Nadu agent": "o"}
LABEL = {"RL": "Learning agent", "Tamil Nadu agent": "Agent trained only on Tamil Nadu"}
INK, MUTED = "#191919", "#666666"

if __name__ == "__main__":
    s = pd.read_csv(OUT / f"{REGION.key}_summary.csv")
    s = s[s.weather != "all"]
    cells = list(dict.fromkeys(zip(s.weather, s.traffic)))
    names = {"clear": "Clear", "rain": "Heavy rain", "cyclone": "Cyclone (never trained on)"}
    fig, ax = plt.subplots(figsize=(10, 6), facecolor="white")
    for row, (w, t) in enumerate(cells):
        part = s[(s.weather == w) & (s.traffic == t)].set_index("method")
        for shift, name in zip((-0.22, 0, 0.22, 0.22), COLOUR):
            if name not in part.index or part.loc[name].days < 3:      # too few days for an interval
                continue
            r = part.loc[name]
            ax.plot([r.ci_low_pct, r.ci_high_pct], [row + shift] * 2, color=COLOUR[name], lw=2)
            ax.plot(r.vs_patient_pct, row + shift, MARK[name], color=COLOUR[name], ms=8, mec="white", mew=1.5,
                    label=LABEL.get(name, name) if row == 0 else None)
    ax.axvline(0, color=MUTED, lw=1)
    ax.set_yticks(range(len(cells)), [f"{names[w]}, {t} freight" for w, t in cells], color=INK)
    ax.invert_yaxis()
    ax.set_xlabel("Change in weighted delay compared with the patient priority rule, %  (left is better)", color=MUTED)
    ax.grid(axis="x", color="#e6e6e6"); ax.set_axisbelow(True); ax.tick_params(length=0, colors=MUTED)
    for side in ax.spines.values():
        side.set_visible(False)
    agent = s[s.method == "RL"]
    won = (agent.ci_high_pct < 0).all()
    fig.suptitle("The agent wins in every weather" if won else "The agent wins in some conditions, not all", x=0.02, ha="left", fontsize=14, fontweight="bold", color=INK)
    fig.text(0.02, 0.905, f"{REGION.title}. {int(agent.days.iloc[0])} unseen days per row for the agent. Bars: 95% intervals.", color=MUTED)
    ax.legend(ncols=3, frameon=False, loc="lower left", bbox_to_anchor=(0, 1.0))
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(OUT / f"{REGION.key}_who_wins.png", dpi=150)
    if "Look-ahead" not in set(s.method):
        raise SystemExit
    t = pd.read_csv(OUT / f"{REGION.key}_days.csv").pivot_table(index=["weather", "traffic", "seed"], columns="method", values="weighted_delay")
    for cell, d in (t["RL"] - t["Look-ahead"]).dropna().groupby(["weather", "traffic"], sort=False):
        m = np.random.default_rng(0).choice(d.values, (4000, len(d))).mean(1)
        lo, hi = np.percentile(m, [2.5, 97.5])
        print(f"RL minus look-ahead {cell}: {d.mean():.0f} [{lo:.0f}, {hi:.0f}] {'clear' if hi < 0 or lo > 0 else 'NOT clear'}")
