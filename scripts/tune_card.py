"""Give the points card the same tuning effort as the index rule: 40 tries on 4 validation days, the best 3 checked on all 24.

The saved log (results/card_tuning.log) is from a card with a fourth line, points for importance when late. Tuning gave that line zero points, so it was removed.
"""
import random
from multiprocessing import Pool

import numpy as np
from railcopilot.net.card import PointsCard
from railcopilot.net.policies import RULE
from railcopilot.net.sim import results, run_day
from railcopilot.net.world import make_day


def test(job):
    seed, p = job
    day = make_day(seed, ["clear", "rain"][seed % 2], ["normal", "heavy"][(seed // 2) % 2])
    return results(run_day(day, RULE if p is None else PointsCard(**p)))["weighted_delay"]


if __name__ == "__main__":
    rng = random.Random(0)
    draw = lambda: dict(near=rng.choice([0, .5, 1, 2]), far=rng.choice([0, .1, .2, .4]), track=rng.choice([40, 75, 120, 200]), idle=rng.choice([1, 2, 3, 5]), fixed=rng.choice([4, 10, 20]))
    with Pool(2) as pool:
        score = lambda p, n: float(np.mean(pool.map(test, [(500_000 + i, p) for i in range(n)], chunksize=1)))
        base, start = score(None, 4), dict(near=1, far=.2, track=75, idle=1, fixed=4)
        tried = [(score(start, 4), start)]
        print(f"start {100 * (tried[0][0] / base - 1):+.1f}%", flush=True)
        for n in range(39):
            p = dict(min(tried, key=lambda x: x[0])[1])
            p.update({k: v for k, v in draw().items() if rng.random() < (.6 if n < 12 else .3)})
            if any(p == q for _, q in tried):
                continue
            tried.append((score(p, 4), p))
            print(n, f"{100 * (tried[-1][0] / base - 1):+.1f}%", p, flush=True)
        final = sorted(((score(p, 24), p) for _, p in sorted(tried, key=lambda x: x[0])[:3]), key=lambda x: x[0])
        base = score(None, 24)
    for s, p in final:
        print(f"24 days {100 * (s / base - 1):+.1f}%", p, flush=True)
