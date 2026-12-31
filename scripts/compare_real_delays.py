"""Compare the simulator with the average delays of real trains collected by scripts/collect_real_delays.py.

Both sides are averages over many runs, for the same trains and their stops inside the five states. The numbers say how late trains
join the network and how the delay changes on the way, which are the two things the simulator had to assume.
Writes only totals (results/real_delays.json), never one train's data.
"""
import argparse
import json
from collections import defaultdict
from multiprocessing import Pool
from pathlib import Path

import numpy as np

import railcopilot.net.world as W
from railcopilot.net.policies import RULE
from railcopilot.net.sim import run_day

ROOT = Path(__file__).resolve().parents[1]


def one_day(job):
    """Signed delay of every wanted train at each of its stops, on one simulated day with the ordinary rule."""
    seed, wanted, assume = job
    vars(W.ASSUME).update(assume)
    sim, out = run_day(W.make_day(seed), RULE), {}
    came = defaultdict(dict)
    for k, _, _, ahead, _, leave in sim.log:
        came[k][ahead] = leave
    codes = W.world().code
    for k, t in enumerate(sim.day.trains):
        if t.id not in wanted or not t.counted or t.service.get("part"):
            continue
        halts = {codes[c] for c, _, _, stop in t.service["path"] if stop}
        row = [t.entry - t.due_dep[0]] if t.path[0] in halts else []
        row += [came[k][s] - t.due_arr[i] for i, s in enumerate(t.path) if i and s in halts and s in came[k]]
        out[t.id] = row
    return out


def simulate(wanted, days=14, assume=None, workers=2, first=700):
    runs = defaultdict(list)
    with Pool(workers) as pool:
        for day in pool.imap_unordered(one_day, [(first + i, wanted, assume or {}) for i in range(days)]):
            for t, row in day.items():
                runs[t].append(row)
    return {t: np.mean([r for r in rows if len(r) == len(rows[0])], axis=0) for t, rows in runs.items() if rows[0]}


def summary(table, trains, outside):
    """Middle and average of the trains' own averages. One wild report cannot move the averages much: they are cut at -30 and +240 minutes."""
    parts = {"at the first stop": lambda x: x[0], "on the way": lambda x: np.median(x[1:-1]) if len(x) > 2 else np.mean(x), "at the last stop": lambda x: x[-1]}
    out = {}
    for group, inside in (("start inside", False), ("come from outside", True)):
        rows = [table[t] for t in trains if t in table and (t in outside) == inside]
        out[group] = {"trains": len(rows)} | {n: {"middle": round(float(np.median([f(r) for r in rows])), 1), "average": round(float(np.mean(np.clip([f(r) for r in rows], -30, 240))), 1)} for n, f in parts.items()}
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=ROOT / "data" / "real_delays.json")
    ap.add_argument("--days", type=int, default=7)
    a = ap.parse_args()
    real = {t: np.array(d["inside"], float) for t, d in json.loads(a.data.read_text()).items() if len(d["inside"]) > 2}
    outside = {t["id"] for t in W.world().services if t["scope"].split()[0] in ("to", "passes")}
    first, second = sorted(real)[::2], sorted(real)[1::2]                      # the setting was chosen on the first half only
    from robustness import MEASURED
    old, new = simulate(set(real), a.days), simulate(set(real), a.days, MEASURED)
    out = {name: {"real": summary(real, half, outside), "first assumptions": summary(old, half, outside), "fitted": summary(new, half, outside)} for name, half in (("used for fitting", first), ("used for checking", second))}
    out["note"] = "RailRadar average delays, asked on 1 January 2027. The averaging period is not published, and north India had dense fog. Minutes; minus means early."
    (ROOT / "results" / "real_delays.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))
