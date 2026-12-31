"""The points card: a dispatcher that a person can read, check and work out by hand.

Its three lines came from asking which facts explain the lessons of the neural agent (every option of a choice, tried in a copy of
the railway). The numbers were then tuned on whole validation days, with the same effort as the index rule (scripts/tune_card.py).
Each train gets points and the highest goes first. A train that is still coming may win: then the track waits for it.

    + 2 for each minute late, up to 15 minutes          (- 2 for each minute early, up to 15)
    + 1 for each 10 minutes late, up to 3 hours         (- 1 for each 10 minutes early, up to 1 hour)
    + 120 x importance / (minutes on this track + 2 x minutes until it is ready + 4)

Importance is 5 for premium trains, 4 superfast, 3 express, 2 passenger and 1 freight.
"""
from __future__ import annotations

from dataclasses import dataclass

from .sim import RUN, NetSim


@dataclass(frozen=True)
class PointsCard:
    near: float = 2.0        # points for each minute late or early, up to 15
    far: float = 0.1         # points for each minute late, up to 180
    track: float = 120.0     # points for importance per minute of track
    idle: float = 2.0        # a minute of waiting for a coming train counts this many times
    fixed: float = 4.0       # minutes added to every track time

    def points(self, sim: NetSim, k: int) -> list[float]:
        """The three parts of one train's points."""
        train = sim.day.trains[k]
        i = sim.pos[k] + (sim.status[k] == RUN)
        behind = sim.signed(k)
        minutes = sim.run_time(k, i, sim.t) + self.idle * max(0, sim.ready[k] - sim.t)
        return [self.near * max(-15, min(15, behind)), self.far * max(-60, min(180, behind)), self.track * train.weight / (minutes + self.fixed)]

    def __call__(self, sim: NetSim, d) -> int:
        totals = [sum(self.points(sim, k)) for k in d.options]
        return max(range(len(totals)), key=lambda i: (totals[i], -i))
