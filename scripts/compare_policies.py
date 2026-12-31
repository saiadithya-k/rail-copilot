"""Play the same days with any set of methods. Every line of the output is one method on one day."""
import argparse
import json
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

from railcopilot.net.baselines import IndexRule, protect_on_time
from railcopilot.net.card import PointsCard
from railcopilot.net.policies import RULE, RLPolicy
from railcopilot.net.region import REGION
from railcopilot.net.sim import audit, results, run_day
from railcopilot.net.world import make_day
from railcopilot.policies import fcfs, priority

INDEX = Path(__file__).resolve().parents[1] / "models" / f"{REGION.key}_index_rule.json"
METHODS = {"FCFS": lambda: fcfs, "Protect on-time trains": lambda: protect_on_time, "Priority": lambda: priority, "Patient priority": lambda: RULE,
           "Index rule": lambda: IndexRule(**json.loads(INDEX.read_text())), "Points card": PointsCard, "Neural agent": RLPolicy}


def one_day(job):
    seed, weather, traffic, names = job
    day = make_day(seed, weather, traffic)
    rows = []
    for name in names:
        sim = run_day(day, METHODS[name]())
        rows.append({"seed": seed, "weather": weather, "traffic": traffic, "method": name, **results(sim), "violations": len(audit(sim))})
    return rows


def compare(jobs, workers=2):
    rows = []
    with Pool(workers) as pool:
        for r in pool.imap_unordered(one_day, jobs, chunksize=1):
            rows += r
    return pd.DataFrame(rows)


def against(table, base):
    """Mean change against a base method on the same days, with a 95% bootstrap interval."""
    wide = table.pivot_table(index=[c for c in ("weather", "traffic", "seed") if c in table], columns="method", values="weighted_delay")
    out, rng = {}, np.random.default_rng(0)
    pick = rng.integers(0, len(wide), (4000, len(wide)))
    for m in wide:
        diff, b = (wide[m] - wide[base]).to_numpy(), wide[base].mean()
        lo, hi = np.percentile(diff[pick].mean(1), [2.5, 97.5]) * 100 / b
        out[m] = {"change_pct": round(100 * diff.mean() / b, 1), "low": round(lo, 1), "high": round(hi, 1), "better_days": int((diff < 0).sum()), "days": len(diff)}
    return pd.DataFrame(out).T


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--first", type=int, default=500_000, help="first day; 500000 is the validation set")
    ap.add_argument("--days", type=int, default=24)
    ap.add_argument("--methods", nargs="*", default=["Patient priority", "Points card", "Neural agent"])
    ap.add_argument("--out", type=Path)
    ap.add_argument("--grid", action="store_true", help="the final test: 14 days for each weather and freight level, added to results/<region>_days.csv")
    ap.add_argument("--grid-days", type=int, default=14)
    a = ap.parse_args()
    if a.grid:                                       # the other methods are already in the file, on the same days
        file = INDEX.parents[1] / "results" / f"{REGION.key}_days.csv"
        new = compare([(s, w, t, ["Index rule", "Points card", "Protect on-time trains"]) for w in ("clear", "rain", "cyclone") for t in ("normal", "heavy") for s in range(a.grid_days)])
        table = pd.concat([pd.read_csv(file), new]).drop_duplicates(["seed", "weather", "traffic", "method"], keep="last")
        table.to_csv(file, index=False)
        full = table[table.method.isin(["FCFS", "Priority", "Patient priority", "Tamil Nadu agent", "RL", "Index rule", "Points card", "Protect on-time trains"])]
        for base in ("Patient priority", "Points card"):
            print(against(full, base).to_string(), "\n")
        names = [("FCFS", "First come, first served"), ("Priority", "Most important first"), ("Patient priority", "Importance, may wait a little"), ("Protect on-time trains", "French rule: protect on-time trains"), ("Index rule", "Best tuned simple rule"),
                 ("Points card", "Points card (3 lines)"), ("RL", "Learned agent")]
        change, mean = against(full, "Index rule"), full.groupby("method").weighted_delay.mean()
        old = json.loads((file.parent / "headline.json").read_text()) if (file.parent / "headline.json").exists() else {}
        (file.parent / "headline.json").write_text(json.dumps({**old, "days": int(change.days.iloc[0]), "rows": [{"name": n, "delay": round(mean[m]), "change": float(change.change_pct[m]), "us": m == "RL"} for m, n in sorted(names, key=lambda x: -mean[x[0]])]}))
        print(full[full.weather == "cyclone"].pipe(against, "Patient priority").to_string(), "\nviolations", full.violations.sum())
        raise SystemExit
    table = compare([(a.first + i, ("clear", "rain")[i % 2], ("normal", "heavy")[(i // 2) % 2], a.methods) for i in range(a.days)])
    print(against(table, a.methods[0]).to_string()); print("violations", table.violations.sum())
    if a.out:
        table.to_csv(a.out, index=False)
