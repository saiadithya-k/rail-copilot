"""Strong simple rules, tuned as carefully as the agent, so that the comparison is fair.

IndexRule is the classic "apparent tardiness cost" idea from machine scheduling (Vepsalainen and Morton, 1987),
adapted to tracks: serve the train with the most importance per minute of track time, and care less about a train
that still has spare time. Like the agent, it sees only local facts and may wait for a train that is coming soon.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import exp

from ..safety import CLEARANCE
from ..sim import RESTART
from .sim import RUN, NetSim


@dataclass(frozen=True)
class IndexRule:
    power: float = 1.0       # how strongly importance counts
    spare: float = 10.0      # minutes of spare time after which a train is much less urgent
    wait: float = 1.0        # cost of each idle minute spent waiting for a coming train
    fixed: float = 4.0       # minutes added to every track time
    crowd: float = 0.0       # how much a full next station counts against a train

    def values(self, sim: NetSim, d) -> list[float]:
        out = []
        for k, ready in zip(d.options, d.ready):
            train = sim.day.trains[k]
            i = sim.pos[k] + (sim.status[k] == RUN)
            idle = max(0, sim.ready[k] - sim.t)
            track = sim.run_time(k, i, sim.t) + CLEARANCE + (RESTART if ready and sim.stopped[k] else 0)
            urgent = exp(min(0, sim.signed(k)) / self.spare)
            value = train.weight ** self.power * urgent / (track + self.fixed + self.wait * idle)
            if i + 2 < len(train.path):
                pool = train.pools[i + 1]
                value *= 1 - self.crowd * len(sim.at[pool]) / sim.lines[pool]
            out.append(value)
        return out

    def __call__(self, sim: NetSim, d) -> int:
        values = self.values(sim, d)
        return max(range(len(values)), key=lambda i: (values[i], -i))


def protect_on_time(sim: NetSim, d) -> int:
    """A rule used at SNCF in France, as described in a KTH thesis (diva2:1702837): a train that is on time (under 5 minutes
    late) is not held for a late one, and among late trains the fastest goes first. On-time trains: the most important first."""
    ready = [i for i, r in enumerate(d.ready) if r]

    def rank(i):
        k = d.options[i]
        late = sim.signed(k) >= 5
        place = sim.pos[k] + (sim.status[k] == RUN)
        return (late, sim.run_time(k, place, sim.t) if late else sim.day.trains[k].cls, sim.ready[k], k)
    return min(ready, key=rank)
