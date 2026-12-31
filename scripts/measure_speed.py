"""How fast is it, and how much memory does it need? Writes results/speed.json."""
import json
import platform
import resource
import statistics as st
import time
from pathlib import Path

from railcopilot.net.card import PointsCard
from railcopilot.net.policies import RULE, RLPolicy, option_costs
from railcopilot.net.sim import run_day
from railcopilot.net.world import make_day, world

if __name__ == "__main__":
    start = time.perf_counter(); world(); load = time.perf_counter() - start
    day, out = make_day(700), {}
    for name, policy in {"Patient priority": RULE, "Points card": PointsCard(), "Neural agent": RLPolicy()}.items():
        spent = []
        def timed(sim, d, policy=policy, spent=spent):
            t = time.perf_counter(); choice = policy(sim, d); spent.append(time.perf_counter() - t); return choice
        start = time.perf_counter(); run_day(day, timed)
        spent.sort()
        out[name] = {"choices": len(spent), "median_ms": round(1000 * st.median(spent), 3), "p99_ms": round(1000 * spent[int(.99 * len(spent))], 3), "whole_day_s": round(time.perf_counter() - start, 1)}
    checks, n = [], [0]
    agent = RLPolicy()
    def sample(sim, d):
        n[0] += 1
        if n[0] % 200 == 0:
            t = time.perf_counter(); option_costs(sim, d); checks.append(time.perf_counter() - t)
        return agent(sim, d)
    run_day(day, sample)
    checks.sort()
    out["What-if check"] = {"choices": len(checks), "median_ms": round(1000 * st.median(checks), 1), "p99_ms": round(1000 * checks[int(.99 * len(checks))], 1)}
    result = {"trains_that_day": len(day.trains), "load_network_s": round(load, 2), "peak_memory_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024), "python": platform.python_version(), "methods": out}
    (Path(__file__).resolve().parents[1] / "results" / "speed.json").write_text(json.dumps(result, indent=1))
    print(json.dumps(result, indent=1))
