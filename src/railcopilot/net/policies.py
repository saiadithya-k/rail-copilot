"""Look-ahead, the RL agent and the co-pilot for the network."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from ..policies import PatientPriority
from ..sim import LOOKAHEAD, MAX_HOLD
from .region import REGION
from .sim import RUN, NetSim, play

MODEL = Path(__file__).resolve().parents[3] / "models" / f"{REGION.agent or REGION.key}_agent.pt"     # for more training
WEIGHTS = MODEL.with_suffix(".npz")                                              # what the app loads
LAYERS = ["body.0.weight", "body.0.bias", "body.2.weight", "body.2.bias", "score.weight", "score.bias"]
HORIZON = 75
MARGIN = 10
RULE = PatientPriority(REGION.patience)       # the normal rule here


def option_costs(sim: NetSim, d, base=RULE, horizon: int = HORIZON, forecast: bool = True, radius: float = 80) -> list[int]:
    """Try every option in a copy of the nearby railway. Lower is better."""
    out = []
    for i in range(len(d.options)):
        trial = sim.local_copy(d.res, horizon, forecast, radius)
        before = trial.cost()
        trial.apply(d, i)
        play(trial, base, sim.t + horizon)
        out.append(trial.cost() - before)
    return out


class Lookahead:
    def __init__(self, horizon: int = HORIZON, base=RULE):
        self.horizon, self.base = horizon, base

    def __call__(self, sim, d) -> int:
        costs, safe = option_costs(sim, d, self.base, self.horizon), self.base(sim, d)
        best = min(range(len(costs)), key=lambda i: costs[i])
        return best if costs[best] < costs[safe] else safe


def features(sim: NetSim, d) -> np.ndarray:
    """Local facts only, so the same small network works anywhere in the state."""
    w, trains, t, r = sim.day.world, sim.day.trains, sim.t, d.res
    status, pos, at, lines, busy, cap, single = sim.status, sim.pos, sim.at, sim.lines, sim.busy, sim.capacity, w.single
    one = r in single
    u, v = w.res_name[r]
    storm = sim.day.storm
    wet = 1.0 if storm.kind != "clear" and storm.start <= t < storm.end and (u, v) in storm.links else 0.0
    behind = 0.0 if one else len(sim.want.get(w.link[v, u][2], ())) / 4
    late = {}

    def due(o):                                         # weight of a train that is running late, else 0
        if o not in late:
            late[o] = trains[o].weight if sim.signed(o) > 0 else 0
        return late[o]

    place = [pos[k] + (status[k] == RUN) for k in d.options]
    start = [trains[k].path[i] for k, i in zip(d.options, place)]
    rows = []
    for k, ready, i, s in zip(d.options, d.ready, place, start):
        train = trains[k]
        m = sim.signed(k)
        last = len(train.path) - 1
        here, ahead = train.pools[i], train.pools[i + 1]
        nxt = train.res[i + 1] if i + 1 < last else None
        rivals = [o for o, q in zip(d.options, start) if q != s]
        queue = [o for o in sim.want.get(nxt, ()) if o != k and sim.ready[o] <= t + 30] if nxt is not None else ()
        mates = [o for o in at[here] if o != k] if here >= 0 else ()
        wait = max(0, sim.ready[k] - t)
        kind = [0.0] * 5
        kind[train.cls - 1] = 1.0
        beyond = train.pools[i + 2] if i + 2 < last else -1
        rows.append([
            1.0 if ready else 0.0, min(wait, LOOKAHEAD) / LOOKAHEAD, (sim.run_time(k, i, t) + wait) / 20, *kind, train.weight / 5,
            max(-1.0, min(3.0, m / 60)), max(-1.0, min(1.0, m / 15)), 1.0 if m > 0 else 0.0,
            min(last - i, 60) / 60, 1.0 if i + 1 == last else 0.0, 1.0 if sim.stopped[k] else 0.0,
            sim.held[k] / MAX_HOLD, min(60, max(0, t - sim.ready[k])) / 60, 1.0 if i == 0 else 0.0,
            len(at[here]) / lines[here] if here >= 0 else 0.0, len(at[ahead]) / lines[ahead] if i + 1 < last else 0.0,
            len(at[beyond]) / lines[beyond] if beyond >= 0 else 0.0, lines[ahead] / 8, 1.0 if one else 0.0,
            cap[r] / 2, busy[r] / cap[r], len(rivals) / 4, len(queue) / 4, sum(map(due, queue)) / 10,
            len(mates) / 4, sum(map(due, mates)) / 10, sum(map(due, rivals)) / 10,
            1.0 if nxt is not None and busy[nxt] >= cap[nxt] else 0.0, 1.0 if nxt is not None and nxt in single else 0.0,
            behind, train.dwell[i + 1] / 10, wet, 1.0 if train.service["kind"] == "Suburban" else 0.0, w.link[u, v][0] / 15])
    x = np.array(rows, np.float32)
    return np.concatenate([x, x - x.mean(0)], 1)


N_IN = 76


def save_weights(weights: dict, path: Path = WEIGHTS) -> None:
    np.savez(path, **{k: np.asarray(weights[k]) for k in LAYERS})


class RLPolicy:
    """The trained network in plain numpy: no PyTorch needed, and much faster for one small question at a time."""
    def __init__(self, weights: dict | None = None):
        if weights is None:
            with np.load(WEIGHTS) as saved:
                weights = {k: saved[k] for k in LAYERS}
        self.w = [np.asarray(weights[k]).T for k in LAYERS]

    def scores(self, sim, d) -> np.ndarray:
        a, b, c, e, f, g = self.w
        h = np.tanh(np.tanh(features(sim, d) @ a + b) @ c + e)
        n = h.shape[1]
        return (h @ f[:n]).ravel() + h.mean(0) @ f[n:] + g

    def __call__(self, sim, d) -> int:
        return int(self.scores(sim, d).argmax())


def recommend(sim, d, agent, margin: int = MARGIN) -> dict:
    """The agent proposes, simulation tests it, the normal rule is the default."""
    costs = option_costs(sim, d)
    rule = RULE(sim, d)
    proposal = agent(sim, d) if agent else int(np.argmin(costs))
    gain = costs[rule] - costs[proposal]
    override = proposal != rule and gain >= margin
    return {"choice": proposal if override else rule, "rule": rule, "proposal": proposal,
            "gain": gain, "override": override, "costs": costs}


class CoPilot:
    def __init__(self, agent, margin: int = MARGIN):
        self.agent, self.margin = agent, margin

    def __call__(self, sim, d) -> int:
        rule = RULE(sim, d)
        if self.agent(sim, d) == rule:
            return rule
        return recommend(sim, d, self.agent, self.margin)["choice"]
