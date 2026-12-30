"""Is a master with four zone agents better than one agent for everything? The same 84 unseen days as evaluate_network.py."""
import argparse
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

from railcopilot.net.policies import RLPolicy
from railcopilot.net.sim import audit, results, run_day
from railcopilot.net.team import TEAM, Team
from railcopilot.net.world import make_day

OUT = Path(__file__).resolve().parents[1] / "results"
CELLS = [(w, t) for w in ("clear", "rain", "cyclone") for t in ("normal", "heavy")]
METHODS = {"One agent": RLPolicy, "One agent, same extra training": lambda: RLPolicy(dict(np.load(TEAM.with_name("south_agent_more.npz")))), "Zone agents alone": lambda: Team(use_master=False), "Master and zone agents": Team}


def one_day(job):
    seed, weather, traffic = job
    day, rows = make_day(seed, weather, traffic), []
    for name, build in METHODS.items():
        sim = run_day(day, build())
        rows.append({"seed": seed, "weather": weather, "traffic": traffic, "method": name, **results(sim), "violations": len(audit(sim))})
    return rows


def interval(x):
    means = np.random.default_rng(0).choice(np.asarray(x, float), (4000, len(x))).mean(1)
    return np.percentile(means, [2.5, 97.5])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=14)
    ap.add_argument("--workers", type=int, default=2)
    args = ap.parse_args()
    with Pool(args.workers) as pool:
        rows = []
        for r in pool.imap_unordered(one_day, [(s, w, t) for s in range(args.days) for w, t in CELLS]):
            rows += r
            pd.DataFrame(rows).to_csv(OUT / "team_days.csv", index=False)
    d = pd.DataFrame(rows)
    key, out = ["weather", "traffic", "seed"], []
    rule = pd.read_csv(OUT / "south_days.csv")
    rule = rule[rule.method == "Patient priority"].set_index(key).weighted_delay
    one = d[d.method == "One agent"].set_index(key).weighted_delay
    for name in METHODS:
        x = d[d.method == name].set_index(key)
        for weather in ("all", "clear", "rain", "cyclone"):
            y = x.weighted_delay if weather == "all" else x.weighted_delay.xs(weather, drop_level=False)
            a, b = one.loc[y.index], rule.loc[y.index]
            lo, hi = interval(100 * (y - a) / a)
            out.append({"method": name, "weather": weather, "days": len(y), "vs_one_agent_pct": round(100 * ((y - a) / a).mean(), 2), "ci_low": round(lo, 2), "ci_high": round(hi, 2),
                        "better_days": int((y < a).sum()), "vs_simple_rule_pct": round(100 * ((y - b) / b).mean(), 1), "violations": int(x.violations.sum())})
    pd.DataFrame(out).to_csv(OUT / "team_summary.csv", index=False)
    print(pd.DataFrame(out).to_string(index=False))
