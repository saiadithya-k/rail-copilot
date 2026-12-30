"""Is the model railway realistic, and is any train missing? Writes results/<region>_coverage.json.
Choose the region with the RAIL_REGION setting: south (default) or tamilnadu.

1. Coverage: every train in the two source timetables that touches the state is accounted for.
2. Each train alone on the line must be able to keep its own timetable.
3. All trains together, with no bad luck, should still run close to time.
"""
import csv
import json
from collections import Counter
from dataclasses import replace
from pathlib import Path

import numpy as np

from railcopilot.net.policies import RULE
from railcopilot.net.region import REGION
from railcopilot.net.sim import audit, results, run_day
from railcopilot.net.world import DATA, make_day, without_luck, world

if __name__ == "__main__":
    with open(DATA / "every_train.csv", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    status = Counter(r["status"] for r in rows)
    w = world()
    placed = {n for t in w.services for n in [t["id"], *t["also"]]}
    lost = [r["number"] for r in rows if r["status"].startswith("included") and r["number"] not in placed]
    alone, together, late, bad = [], [], [], 0
    for weekday in range(7):
        day = without_luck(make_day(weekday, weekday=weekday))
        booked = tuple(sorted((replace(t, entry=t.due_dep[0]) for t in day.trains if t.cls < 5), key=lambda t: (t.entry, t.id)))
        sim = run_day(replace(day, trains=booked), RULE)
        r = results(sim)
        together.append(r["on_time_pct"]); late.append(r["passenger_delay"]); bad += len(audit(sim))
        if weekday == 0:
            for t in booked:
                points = run_day(replace(day, trains=(t,)), RULE).points
                alone.append(max((x[2] for x in points), default=0))
    report = {"trains_in_sources": len(rows), "status": dict(status), "lost": lost,
              "movements": len(w.services), "per_weekday": [sum(d in t["days"] for t in w.services) for d in range(7)],
              "kinds": dict(Counter(t["kind"] for t in w.services).most_common()), "scope": dict(Counter(t["scope"] for t in w.services)),
              "stations_in_state": sum(w.inside), "route_km": round(sum(l["km"] for l in w.links)),
              "alone_worst_delay_min": max(alone), "alone_trains": len(alone),
              "on_time_pct": round(float(np.mean(together)), 1), "mean_delay_min": round(float(np.mean(late)), 1), "violations": bad}
    out = Path(__file__).resolve().parents[1] / "results" / f"{REGION.key}_coverage.json"
    out.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
