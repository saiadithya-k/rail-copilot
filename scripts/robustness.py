"""Do the conclusions survive when the assumptions, the data or the railway change? One change at a time, same days for every method.

    python scripts/robustness.py assumptions     what we do not know about the real railway
    python scripts/robustness.py measured        delays fitted to real trains
    python scripts/robustness.py stress          heavy demand, failures, wrong and missing delay data
    python scripts/robustness.py ablation        take one kind of information away
"""
import argparse
import json
import random
import time
from multiprocessing import Pool
from pathlib import Path

import pandas as pd
from compare_policies import METHODS, against

import railcopilot.net.world as W
from railcopilot.net import policies as P
from railcopilot.net.card import PointsCard
from railcopilot.net.sim import audit, results, run_day
from railcopilot.scenario import WEIGHT

OUT = Path(__file__).resolve().parents[1] / "results"
NORMAL, FREIGHT, WEIGHTS = dict(vars(W.ASSUME)), dict(W.FREIGHT), dict(WEIGHT)
MAIN = ["Patient priority", "Index rule", "Points card", "Neural agent"]


def with_sensor(policy, wrong=0.0, missing=0.0, seed=0):
    """The method sees delays with an error, or sees 'on time' when a report is missing. The railway itself is unchanged."""
    def choose(sim, d):
        true = sim.signed
        def seen(k):
            rng = random.Random(f"{seed}-{k}-{int(sim.t) // 30}")          # a new report every half hour
            return 0 if rng.random() < missing else true(k) + round(rng.gauss(0, wrong))
        sim.signed = seen
        try:
            return policy(sim, d)
        finally:
            del sim.signed
    return choose


class Without:
    """The agent with some of its inputs replaced by zero, for every train alike."""
    def __init__(self, columns):
        self.agent, self.columns = P.RLPolicy(), columns

    def __call__(self, sim, d):
        normal = P.features
        def cut(sim, d):
            x = normal(sim, d)
            x[:, [c + s for c in self.columns for s in (0, P.N_IN // 2)]] = 0
            return x
        P.features = cut
        try:
            return self.agent(sim, d)
        finally:
            P.features = normal


# Fitted to the average delays of 100 real trains and checked on 97 others (scripts/compare_real_delays.py, RailRadar, 1 January 2027).
MEASURED = dict(long_late=(.15, 10), outside_late=(45, 90), slips=10, breakdown=.02)

SETS = {
    "measured": {"Delays like real trains": MEASURED, "The same, outside trains twice as late": {**MEASURED, "outside_late": (90, 180)}},
    "assumptions": {
        "As assumed": {}, "Half as many late trains": dict(local_late=(.06, 8), long_late=(.2, 25)), "Delays twice as long": dict(local_late=(.12, 16), long_late=(.4, 50)),
        "All-India delays of 2024": dict(heavy_tail=(19, 39)), "No small losses on the way": dict(slips=0, breakdown=0), "Three times the small losses": dict(slips=3, breakdown=.003),
        "No freight": dict(freight=0), "Every train equally important": dict(weights={1: 1, 2: 1, 3: 1, 4: 1, 5: 1}), "Importance much steeper": dict(weights={1: 25, 2: 16, 3: 9, 4: 4, 5: 1}),
        "One more line at every station": dict(lines=1)},
    "stress": {
        "Normal day": {}, "Heavy freight (400 trains)": dict(freight=400), "Double the heavy freight (800)": dict(freight=800), "40 tracks fail": dict(closures=40), "150 tracks fail": dict(closures=150),
        "Delay data wrong by about 10 min": dict(sensor=dict(wrong=10)), "Delay data wrong by about 30 min": dict(sensor=dict(wrong=30)), "Half the delay data missing": dict(sensor=dict(missing=.5)),
        "All delay data missing": dict(sensor=dict(missing=1)), "Several at once": dict(freight=800, closures=40, heavy_tail=(19, 39), sensor=dict(wrong=10, missing=.3))},
}
ABLATION = {"Neural agent": P.RLPolicy, "Agent without lateness": lambda: Without([9, 10, 11]), "Agent without importance": lambda: Without([3, 4, 5, 6, 7, 8]), "Agent without track time": lambda: Without([1, 2, 37]),
            "Agent without congestion": lambda: Without(list(range(18, 34))), "Points card": PointsCard, "Card without lateness": lambda: PointsCard(near=0, far=0), "Card without long delays": lambda: PointsCard(far=0),
            "Card without importance and track time": lambda: PointsCard(track=0), "Card without the waiting penalty": lambda: PointsCard(idle=1), "Patient priority": lambda: P.RULE}


def one(job):
    case, change, seed, name = job
    change = dict(change)
    freight, weights, lines, sensor = (change.pop(k, None) for k in ("freight", "weights", "lines", "sensor"))
    vars(W.ASSUME).update({**NORMAL, **change})
    W.FREIGHT.update({**FREIGHT, **({} if freight is None else {"normal": freight})})
    WEIGHT.update(weights or WEIGHTS)
    w = W.world()
    before = list(w.pool_size)
    w.pool_size[:] = [x + (lines or 0) for x in before]
    start = time.time()
    try:
        policy = (ABLATION if case == "ablation" else METHODS)[name]()
        sim = run_day(W.make_day(seed, "clear", "normal"), with_sensor(policy, seed=seed, **sensor) if sensor else policy)
        out = {**results(sim), "violations": len(audit(sim)), "stuck": 0}
    except RuntimeError as error:
        out = {"stuck": 1, "note": str(error)}
    finally:
        w.pool_size[:] = before
    return {"case": case, "seed": seed, "method": name, **out, "seconds": round(time.time() - start, 1)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=[*SETS, "ablation"])
    ap.add_argument("--days", type=int, default=7, help="one for each weekday")
    ap.add_argument("--first", type=int, default=700, help="days never used before, neither to train nor to choose anything")
    ap.add_argument("--resume", action="store_true", help="keep finished runs from the saved table")
    ap.add_argument("--workers", type=int, default=2)
    a = ap.parse_args()
    cases = SETS.get(a.what, {"ablation": {}})
    jobs = [(c, ch, a.first + s, m) for c, ch in cases.items() for s in range(a.days) for m in (ABLATION if a.what == "ablation" else MAIN)]
    file, rows = OUT / f"{a.what}_days.csv", []
    if a.resume and file.exists():
        rows = pd.read_csv(file).to_dict("records")
        done = {(r["case"], r["seed"], r["method"]) for r in rows}
        jobs = [j for j in jobs if (j[0], j[2], j[3]) not in done]
    with Pool(a.workers) as pool:
        for r in pool.imap(one, jobs, chunksize=1):
            rows.append(r)
            if len(rows) % 8 == 0:
                pd.DataFrame(rows).to_csv(file, index=False)
    table = pd.DataFrame(rows)
    table.to_csv(file, index=False)
    out = []
    for c in cases:
        part = table[table.case == c]
        good = part[part.groupby("seed").stuck.transform("max") == 0]
        if len(good):
            for m, r in against(good, "Patient priority").iterrows():
                p = good[good.method == m]
                out.append({"case": c, "method": m, **r, "on_time_pct": round(p.on_time_pct.mean(), 1), "violations": int(p.violations.sum()), "stuck_days": int(part[part.method == m].stuck.sum())})
        else:
            out += [{"case": c, "method": m, "stuck_days": int(part[part.method == m].stuck.sum())} for m in part.method.unique()]
    out = pd.DataFrame(out)
    out.to_csv(OUT / f"{a.what}_summary.csv", index=False)
    print(out.to_string(index=False))
    if a.what == "measured":            # the numbers the guided demo and the README lead with
        case, names = table[table.case == next(iter(cases))], {"Index rule": "Tuned rule from 1987", "Points card": "Points card (3 lines)", "Patient priority": "Usual rule: importance, may wait", "Neural agent": "Learned agent"}
        mean, first = case.groupby("method").weighted_delay.mean(), out[out.case == next(iter(cases))].set_index("method")
        head = json.loads((OUT / "headline.json").read_text()) if (OUT / "headline.json").exists() else {}
        head["real"] = {"days": int(first.days.max()), "rows": [{"name": n, "delay": round(mean[m]), "change": float(first.change_pct[m]), "us": m == "Neural agent"} for m, n in sorted(names.items(), key=lambda x: -mean[x[0]])]}
        (OUT / "headline.json").write_text(json.dumps(head))
