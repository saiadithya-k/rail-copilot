"""Was the Tamil Nadu result luck? Test the second agent, trained from another random start, on the same days.

    RAIL_REGION must be tamilnadu. Run evaluate_network.py for that region first.
"""
from pathlib import Path

import numpy as np
import pandas as pd

from railcopilot.net.policies import RLPolicy
from railcopilot.net.region import REGION
from railcopilot.net.sim import audit, results, run_day
from railcopilot.net.world import make_day

ROOT = Path(__file__).resolve().parents[1]

if __name__ == "__main__":
    assert REGION.key == "tamilnadu", "Set RAIL_REGION=tamilnadu"
    days = pd.read_csv(ROOT / "results/tamilnadu_days.csv")
    wide = days.pivot_table(index=["weather", "traffic", "seed"], columns="method", values="weighted_delay", sort=False)[["Patient priority", "RL"]].dropna()
    second, bad = RLPolicy(dict(np.load(ROOT / "models/tamilnadu_agent_repeat.npz"))), 0
    out = []
    for weather, traffic, seed in wide.index:
        sim = run_day(make_day(int(seed), weather, traffic), second)
        out.append(results(sim)["weighted_delay"])
        bad += len(audit(sim))
    wide["Repeat"] = out
    rng, base = np.random.default_rng(0), wide["Patient priority"]
    for name in ("RL", "Repeat"):
        diff = (wide[name] - base).values
        means = rng.choice(diff, (4000, len(diff))).mean(1)
        lo, hi = np.percentile(means, [2.5, 97.5]) / base.mean() * 100
        print(f"{name:7s} {100 * diff.mean() / base.mean():+.1f}% ({lo:+.1f} to {hi:+.1f}), better on {(diff < 0).sum()} of {len(diff)} days")
    print("safety violations of the second agent:", bad)
    cells = wide.groupby(level=[0, 1], sort=False).mean()
    print((100 * (cells.div(cells["Patient priority"], axis=0) - 1)).round(1).to_string())
    wide.reset_index().to_csv(ROOT / "results/tamilnadu_repeat.csv", index=False)
