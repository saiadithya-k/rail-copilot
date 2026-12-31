"""Tune the index rule on the agent's own validation days (never the test days): random search, then a final check.

A first search over a wider range (results/index_rule_tuning_first.log) showed that little weight on importance works best."""
import argparse
import json
import random
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from railcopilot.net.baselines import IndexRule
from railcopilot.net.policies import RULE, RLPolicy
from railcopilot.net.region import REGION
from railcopilot.net.sim import results, run_day
from railcopilot.net.world import make_day

OUT = Path(__file__).resolve().parents[1] / "models" / f"{REGION.key}_index_rule.json"


def test(job):
    seed, p = job
    day = make_day(seed, ["clear", "rain"][seed % 2], ["normal", "heavy"][(seed // 2) % 2])
    policy = RULE if p == "rule" else RLPolicy() if p == "agent" else IndexRule(**p)
    return results(run_day(day, policy))["weighted_delay"]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--tries", type=int, default=26)
    ap.add_argument("--workers", type=int, default=2)
    args = ap.parse_args()
    rng = random.Random(0)
    draw = lambda: dict(power=rng.choice([0, 0.25, 0.5, 0.75, 1]), spare=rng.choice([2, 5, 10, 20]), wait=rng.choice([1, 2, 3, 5]),
                        fixed=rng.choice([0, 5, 10, 20, 40]), crowd=rng.choice([0, 0.2, 0.5]))
    with Pool(args.workers) as pool:
        score = lambda p, days: float(np.mean(pool.map(test, [(500_000 + i, p) for i in range(days)], chunksize=1)))
        base = score("rule", 4)
        tried = [(0.901 * base, dict(power=0.5, spare=10, wait=5, fixed=20, crowd=0))]      # best of the first search
        for n in range(args.tries):
            p = draw() if n < args.tries * 0.6 else dict(min(tried, key=lambda x: x[0])[1])
            if n >= args.tries * 0.6:                       # then change one or two settings of the best
                p.update({k: v for k, v in draw().items() if rng.random() < 0.35})
            if any(p == q for _, q in tried):
                continue
            tried.append((score(p, 4), p))
            print(n, f"{100 * (tried[-1][0] / base - 1):+.1f}%", p, flush=True)
        final = sorted(((score(p, 24), p) for _, p in sorted(tried, key=lambda x: x[0])[:3]), key=lambda x: x[0])
        base, agent = score("rule", 24), score("agent", 24)
    print(f"24 validation days: index rule {100 * (final[0][0] / base - 1):+.1f}%, agent {100 * (agent / base - 1):+.1f}% against the old rule")
    OUT.write_text(json.dumps(final[0][1]))
