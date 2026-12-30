"""A master agent and four zone agents.

Zone agent : one network for each railway zone. It sees only its own zone. What lies beyond the border is hidden from it.
Master     : one network that sees every zone. When a train in the choice will soon cross into another zone, it adds its own
             opinion to the zone agent's scores. It leaves all other choices to the zone.
Safety     : as before, both only see moves that already passed the safety checks.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from .policies import LAYERS, MODEL, RLPolicy, features
from .sim import RUN, WAIT
from .zones import ZONES, zone_of

TEAM = MODEL.with_name("south_team.npz")
SOON = 60                           # the master joins in when a border is at most this many minutes away
AHEAD, BEYOND, OTHER_WAY = (19, 21, 20, 26, 27, 31, 32), 20, 33     # columns of features() that look over a border
N_VIEW = 25                         # numbers the master gets for each option, before the comparison with the average
HALF = 38


def score(w, x) -> np.ndarray:
    a, b, c, e, f, g = w
    h = np.tanh(np.tanh(x @ a + b) @ c + e)
    n = h.shape[1]
    return (h @ f[:n]).ravel() + h.mean(0) @ f[n:] + g


def both(x) -> np.ndarray:
    return np.concatenate([x, x - x.mean(0)], 1)


def place(sim, k) -> int:
    return sim.pos[k] + (sim.status[k] == RUN)


def next_border(train, i) -> int:
    """Number of the first leg from place i that ends in another zone, or -1. Remembered, because trains do not change."""
    known = train.service.setdefault("_borders", {})
    legs = known.get(train.path)
    if legs is None:
        z = zone_of()
        legs = known[train.path] = tuple(j for j in range(len(train.path) - 1) if z[train.path[j]] != z[train.path[j + 1]])
    return next((j for j in legs if j >= i), -1)


def zone_view(sim) -> np.ndarray:
    """How busy and how late each zone is. Refreshed every ten minutes."""
    old = getattr(sim, "_zones", None)
    if old is not None and (sim.members is not None or sim.t - old[0] < 10):
        return old[1]                                      # a what-if copy keeps the picture it started with
    z, trains = zone_of(), sim.day.trains
    n, late, bad = np.zeros(4), np.zeros(4), np.zeros(4)
    for k, s in enumerate(sim.status):
        if s in (WAIT, RUN):
            m, j = sim.lateness(k), z[trains[k].path[sim.pos[k]]]
            n[j] += 1
            late[j] += min(m, 120)
            bad[j] += m >= 15
    view = np.stack([n / 150, late / np.maximum(n, 1) / 20, bad / np.maximum(n, 1)], 1)
    sim._zones = (sim.t, view)
    return view


def look(sim, d):
    """What each agent sees: (zone number, zone agent's input, master's own facts or None when it stays out)."""
    w, z = sim.day.world, zone_of()
    full = features(sim, d)[:, :HALF]
    mine = full.copy()
    u, v = w.res_name[d.res]
    first = d.options[0]
    zone = z[sim.day.trains[first].path[place(sim, first)]] if d.res in w.single else z[u]
    facts, near = [], False
    for row, k in zip(mine, d.options):
        t, i = sim.day.trains[k], place(sim, k)
        ahead = t.path[i + 1]
        if z[ahead] != zone:
            row[list(AHEAD)] = 0
        elif i + 2 < len(t.path) and z[t.path[i + 2]] != zone:
            row[BEYOND] = 0
        j = next_border(t, i)
        away = 999 if j < 0 else t.due_dep[j] - t.due_dep[i]
        near |= away <= SOON
        facts.append((t, i, j, away))
    if z[v] != zone or z[u] != zone:
        mine[:, OTHER_WAY] = 0
    if not near:
        return zone, both(mine), None
    view, out = zone_view(sim), []
    for (t, i, j, away), row in zip(facts, full):
        to = z[t.path[j + 1]] if j >= 0 else zone
        out.append([row[0], row[1], row[8], row[9], row[10], row[12],
                    1.0 if away <= SOON else 0.0, min(away, 180) / 180, 1.0 if j == i else 0.0, min(t.due_arr[-1] - t.due_dep[i], 900) / 900,
                    *view[zone], *(view[to] if j >= 0 else (0, 0, 0)), row[19], row[20], row[26], row[27], row[31], row[22]])
    return zone, both(mine), np.array(out, np.float32)


def master_input(zone_scores, facts) -> np.ndarray:
    s = zone_scores - zone_scores.max()
    p = np.exp(s)
    return both(np.concatenate([(p / p.sum())[:, None], np.maximum(s, -10)[:, None] / 5, (s == 0).astype(np.float32)[:, None], facts], 1))


def pack(weights) -> list:
    return [np.asarray(weights[k]).T for k in LAYERS]


def save_team(nets: dict, path: Path = TEAM) -> None:
    np.savez(path, **{f"{who}/{k}": np.asarray(w[k]) for who, w in nets.items() for k in LAYERS})


def load_team(path: Path = TEAM) -> dict:
    with np.load(path) as saved:
        return {who: {k: saved[f"{who}/{k}"] for k in LAYERS} for who in {f.split("/")[0] for f in saved.files}}


class Team:
    """The whole team as one policy. `why` says who decided last."""
    def __init__(self, nets: dict | None = None, use_master: bool = True):
        nets = nets or load_team()
        self.zones = [pack(nets[z.key]) for z in ZONES]
        self.master = pack(nets["master"]) if use_master and "master" in nets else None
        self.why = None

    def judge(self, sim, d):
        zone, x, facts = look(sim, d)
        first = score(self.zones[zone], x)
        final = first
        if facts is not None and self.master is not None:
            final = first + score(self.master, master_input(first, facts))
        self.why = {"zone": zone, "zone_pick": int(first.argmax()), "master": facts is not None and self.master is not None, "pick": int(final.argmax())}
        return final

    def __call__(self, sim, d) -> int:
        return int(self.judge(sim, d).argmax())


def single() -> RLPolicy:
    return RLPolicy()
