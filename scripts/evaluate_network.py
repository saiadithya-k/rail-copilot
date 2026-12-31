"""Which method wins across the whole region (RAIL_REGION, south by default)? Same unseen days for every method.

Cyclone days were never used in training. Two rules are baselines: plain priority, and
patient priority, which may hold a train a few minutes for a more important one (4 in Tamil Nadu, 2 for five states).
"""
import argparse
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

from railcopilot.net.policies import RULE, CoPilot, Lookahead, RLPolicy
from railcopilot.net.region import REGION
from railcopilot.net.sim import audit, results, run_day
from railcopilot.net.world import make_day
from railcopilot.policies import fcfs, priority

OUT, MODELS = (Path(__file__).resolve().parents[1] / x for x in ("results", "models"))
CELLS = [(w, t) for w in ("clear", "rain", "cyclone") for t in ("normal", "heavy")]
BASE = "Patient priority"
TN = MODELS / "tamilnadu_agent.npz"
# How far does an agent go that has only ever seen Tamil Nadu?
OTHERS = {} if REGION.key == "tamilnadu" else {"Tamil Nadu agent": RLPolicy(dict(np.load(TN)))}


SLOW = ("Look-ahead", "Co-pilot")      # they simulate the options at every choice: minutes per day


def one_day(job):
    seed, weather, traffic, slow, skip = job
    day, agent = make_day(seed, weather, traffic), RLPolicy()
    rows = []
    for name, policy in {"FCFS": fcfs, "Priority": priority, BASE: RULE, "Look-ahead": Lookahead(),
                         "RL": agent, "Co-pilot": CoPilot(agent), **OTHERS}.items():
        if (name in SLOW) != slow or name in skip:
            continue
        sim = run_day(day, policy)
        end = sum(t.weight * max(0, sim.exit[k] - t.due_arr[-1]) for k, t in enumerate(day.trains))
        rows.append({"seed": seed, "weather": weather, "traffic": traffic, "method": name, **results(sim),
                     "exit_weighted_delay": end, "violations": len(audit(sim))})
    return rows


def interval(x):
    means = np.random.default_rng(0).choice(np.asarray(x, float), (4000, len(x))).mean(1)
    return np.percentile(means, [2.5, 97.5])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=14, help="days for each weather and traffic pair")
    ap.add_argument("--slow-days", type=int, default=4, help="the same, for look-ahead and co-pilot")
    ap.add_argument("--skip", nargs="*", default=[], choices=SLOW, help="slow methods to leave out")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--add", action="store_true", help="keep the saved days and add the new ones")
    args = ap.parse_args()
    with Pool(args.workers) as pool:
        jobs = [(s, w, t, slow, args.skip) for slow, n in ((False, args.days), (True, args.slow_days)) for s in range(n) for w, t in CELLS]
        rows = []
        for i, r in enumerate(pool.imap(one_day, jobs)):
            rows += r
            print(f"{i + 1} of {len(jobs)}", flush=True)
    table = pd.DataFrame(rows)
    if args.add:
        old = pd.read_csv(OUT / f"{REGION.key}_days.csv")
        table = pd.concat([old, table]).drop_duplicates(["seed", "weather", "traffic", "method"], keep="last")
    order = ["FCFS", "Protect on-time trains", "Priority", BASE, "Look-ahead", "Index rule", "Points card", "RL", "Co-pilot", *OTHERS]
    table = table.sort_values("method", key=lambda c: c.map(order.index), kind="stable")
    table.to_csv(OUT / f"{REGION.key}_days.csv", index=False)
    out = []
    for w, t in CELLS + [("all", "all")]:
        part = table if w == "all" else table[(table.weather == w) & (table.traffic == t)]
        wide = part.pivot_table(index=["weather", "traffic", "seed"], columns="method", values="weighted_delay")
        for name in dict.fromkeys(table.method):
            pair = wide[[name, BASE]].dropna() if name != BASE else wide[[BASE]].dropna()
            diff, p = pair[name] - pair[BASE], part[part.method == name]
            low, high = interval(diff)
            b = pair[BASE].mean()
            out.append({"weather": w, "traffic": t, "method": name, "weighted_delay": round(pair[name].mean()),
                        "vs_patient_pct": round(100 * diff.mean() / b, 1), "ci_low_pct": round(100 * low / b, 1),
                        "ci_high_pct": round(100 * high / b, 1), "days_better": int((diff < 0).sum()), "days": len(diff),
                        "exit_weighted_delay": "" if p.exit_weighted_delay.isna().any() else round(p.exit_weighted_delay.mean()),
                        "passenger_min": round(p.passenger_delay.mean(), 1), "freight_min": round(p.freight_delay.mean(), 1),
                        "on_time_pct": round(p.on_time_pct.mean(), 1), "violations": int(p.violations.sum())})
    out = pd.DataFrame(out)
    out.to_csv(OUT / f"{REGION.key}_summary.csv", index=False)
    pd.set_option("display.width", 250)
    print("\n" + out.to_string(index=False))
