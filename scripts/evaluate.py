"""The main experiment: which method wins, and when?

Every method plays exactly the same unseen days (test seeds 0 to 999). We report the
difference from the priority rule day by day, with a 95% confidence interval.
Dense fog was never used in training, so those rows test unfamiliar conditions.
"""
import argparse
import json
from dataclasses import replace
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from railcopilot.copilot import Gated
from railcopilot.policies import Lookahead, PatientPriority, fcfs, priority
from railcopilot.rl import RLPolicy
from railcopilot.safety import audit
from railcopilot.scenario import make_day
from railcopilot.sim import results, run_day
from railcopilot.solver import small_case, solve

OUT = Path(__file__).resolve().parents[1] / "results"
CELLS = [(f, t) for f in ("none", "light", "dense") for t in ("normal", "heavy")]
_P = {}


def methods():
    if not _P:
        torch.set_num_threads(1)
        agent = RLPolicy()
        _P.update({"FCFS": fcfs, "Priority": priority, "Patient priority": PatientPriority(2), "Look-ahead": Lookahead(),
                   "RL": agent, "Co-pilot": Gated(agent)})
    return _P


def unavoidable(day) -> int:
    """Delay each train would have even with the whole line to itself."""
    return sum(run_day(replace(day, trains=(t,)), priority).cost() for t in day.trains)


def full_day(job):
    seed, fog, traffic = job
    day = make_day(seed, fog, traffic)
    base, rows = unavoidable(day), []
    for name, policy in methods().items():
        sim = run_day(day, policy)
        r = results(sim)
        rows.append({"seed": seed, "fog": fog, "traffic": traffic, "method": name, **r,
                     "unavoidable": base, "avoidable_delay": r["weighted_delay"] - base,
                     "violations": len(audit(day, sim.log))})
    return rows


def small(job):
    seed, fog = job
    start = [60, 240, 420, 600, 780, 960, 1140][seed % 7]
    case = small_case(make_day(seed, fog, "heavy"), start)
    if len(case.trains) < 4:
        return None
    best = solve(case, seconds=60, workers=1)
    row = {"seed": seed, "fog": fog, "trains": len(case.trains), "solver_status": best["status"],
           "Solver (perfect hindsight)": best["cost"], "bound": best["bound"], "solver_seconds": round(best["seconds"], 2)}
    for name, policy in methods().items():
        row[name] = run_day(case, policy).cost()
    return row


def interval(x, n=4000):
    x = np.asarray(x, float)
    means = np.random.default_rng(0).choice(x, (n, len(x))).mean(1)
    return np.percentile(means, [2.5, 97.5])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=60)
    ap.add_argument("--small", type=int, default=60)
    ap.add_argument("--workers", type=int, default=2)
    args = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    with Pool(args.workers) as pool:
        jobs = [(s, f, t) for f, t in CELLS for s in range(args.days)]
        table = pd.DataFrame([r for rows in pool.imap(full_day, jobs, chunksize=4) for r in rows])
        cases = [r for r in pool.imap(small, [(s, ("none", "light", "dense")[s % 3]) for s in range(args.small)]) if r]
    table.to_csv(OUT / "full_days.csv", index=False)
    cases = pd.DataFrame(cases)
    cases.to_csv(OUT / "small_cases.csv", index=False)

    names, summary = list(dict.fromkeys(table.method)), []
    for fog, traffic in CELLS + [("all", "all")]:
        part = table if fog == "all" else table[(table.fog == fog) & (table.traffic == traffic)]
        wide = part.pivot_table(index=["fog", "traffic", "seed"], columns="method", values="avoidable_delay")
        for name in names:
            diff = wide[name] - wide["Priority"]
            low, high = interval(diff)
            p = part[part.method == name]
            summary.append({"fog": fog, "traffic": traffic, "method": name, "days": len(diff),
                            "avoidable_delay": round(wide[name].mean(), 1),
                            "total_weighted_delay": round(p.weighted_delay.mean(), 1),
                            "vs_priority": round(diff.mean(), 1), "ci_low": round(low, 1), "ci_high": round(high, 1),
                            "vs_priority_pct": round(100 * diff.mean() / wide["Priority"].mean(), 1),
                            "days_better": int((diff < 0).sum()), "days_worse": int((diff > 0).sum()),
                            "passenger_delay_min": round(p.passenger_delay.mean(), 1),
                            "freight_delay_min": round(p.freight_delay.mean(), 1),
                            "violations": int(p.violations.sum())})
    summary = pd.DataFrame(summary)
    summary.to_csv(OUT / "summary.csv", index=False)
    done = cases[cases.solver_status == "OPTIMAL"]
    small_summary = {"cases": len(cases), "proved_optimal": len(done),
                     "mean_cost": {c: round(float(done[c].mean()), 1) for c in ["Solver (perfect hindsight)", *names]},
                     "median_solver_seconds": float(done.solver_seconds.median()),
                     "solver_beaten": int((done[names].min(axis=1) < done["Solver (perfect hindsight)"]).sum())}
    (OUT / "small_summary.json").write_text(json.dumps(small_summary, indent=2))
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
    print(summary.drop(columns=["days"]).to_string(index=False))
    print(json.dumps(small_summary, indent=2))
