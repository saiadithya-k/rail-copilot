"""Compare the simulator with published punctuality. Nothing in the simulator was tuned to these numbers.

India counts a train as punctual when it reaches its last station within 15 minutes of the timetable.
"""
import json
from pathlib import Path

import numpy as np

from railcopilot.net.policies import RULE
from railcopilot.net.sim import run_day
from railcopilot.net.world import make_day

OUT = Path(__file__).resolve().parents[1] / "results" / "realism.json"
PUBLISHED = {"Southern Railway, Mail and Express, 2025-26, % punctual": 91.3, "Average Mail and Express delay, Jan-Jun 2018, minutes": {"Southern": 26, "South Western": 29, "South Central": 20}}

if __name__ == "__main__":
    late = []
    for seed in range(700, 707):
        sim = run_day(make_day(seed), RULE)
        late += [max(0, sim.exit[k] - t.due_arr[-1]) for k, t in enumerate(sim.day.trains) if t.counted and t.cls <= 3]
    x = np.array(late)
    out = {"simulated_trains": len(x), "punctual_pct": round(100 * float((x <= 15).mean()), 1), "average_delay_min": round(float(x.mean()), 1), "average_delay_of_late_trains_min": round(float(x[x > 15].mean()), 1),
           "published": PUBLISHED, "sources": ["dtnext.in, Southern Railway 2025-26 performance", "Answer to Lok Sabha starred question 112, 25 July 2018 (it does not define 'average delay')"],
           "reading": "The share of late trains fits. The published average delay is larger than ours unless it covers late trains only, so long delays may be too rare here. scripts/robustness.py tests longer delays."}
    OUT.write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))
