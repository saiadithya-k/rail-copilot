"""Simple dispatching methods. A policy takes (sim, decision) and returns an option number."""
from __future__ import annotations


def fcfs(sim, d) -> int:
    """First come, first served: whoever has been ready the longest."""
    ready = [i for i, r in enumerate(d.ready) if r]
    return min(ready, key=lambda i: (sim.ready[d.options[i]], d.options[i]))


def priority(sim, d) -> int:
    """Fixed priority: the most important ready train, then the longest waiting."""
    ready = [i for i, r in enumerate(d.ready) if r]
    return min(ready, key=lambda i: (sim.day.trains[d.options[i]].cls, sim.ready[d.options[i]], d.options[i]))


class Lookahead:
    """Try each option in a copy of the railway, continue with a simple rule, keep the best.

    The copy uses only what a controller would know: `forecast` removes the hidden bad luck.
    """
    def __init__(self, horizon: int = 120, base=priority):
        self.horizon, self.base = horizon, base

    def scores(self, sim, d) -> list[int]:
        out = []
        for i in range(len(d.options)):
            trial = forecast(sim)
            trial.apply(d, i)
            roll(trial, self.base, sim.t + self.horizon)
            out.append(trial.cost())
        return out

    def __call__(self, sim, d) -> int:
        scores = self.scores(sim, d)
        safe = self.base(sim, d)
        best = min(range(len(scores)), key=lambda i: scores[i])
        return best if scores[best] < scores[safe] else safe    # ties go to the simple rule


def forecast(sim):
    """A copy of the railway without any knowledge of future bad luck."""
    trial = sim.clone()
    trial.day = _without_luck(sim.day)
    for k in trial.active:
        if trial.status[k] == trial.RUN:
            trial.arrive[k] = max(trial.t + 1, trial.expect[k])
    return trial


_CLEAN: dict = {}


def _without_luck(day):
    from dataclasses import replace
    if id(day) not in _CLEAN or _CLEAN[id(day)][0] is not day:
        if len(_CLEAN) > 64:
            _CLEAN.clear()
        trains = tuple(replace(t, extra=(0,) * len(t.extra), dwell_extra=(0,) * len(t.dwell_extra))
                       for t in day.trains)
        _CLEAN[id(day)] = (day, replace(day, trains=trains))
    return _CLEAN[id(day)][1]


def roll(sim, policy, until: int) -> None:
    """Run on with `policy` until the clock passes `until`."""
    while sim.t < until and (d := sim.next_decision()) is not None:
        if sim.t >= until:
            break
        sim.apply(d, policy(sim, d))


class PatientPriority:
    """Fixed priority that can also WAIT, as an experienced controller would.

    A more important train that is due within `minutes` gets the track first. This is a much
    tougher rule to beat than plain priority, so it is the fair test for the learning agent.
    """
    def __init__(self, minutes: int = 8):
        self.minutes = minutes

    def __call__(self, sim, d) -> int:
        best = priority(sim, d)
        cls = lambda i: sim.day.trains[d.options[i]].cls
        for i, ready in enumerate(d.ready):
            if not ready and cls(i) < cls(best) and self._due(sim, d.options[i]) <= self.minutes:
                best = i
        return best

    @staticmethod
    def _due(sim, k) -> int:
        when = sim.ready[k]
        if hasattr(sim, "expect") and sim.status[k] == sim.RUN:      # version 1 keeps arrivals apart
            when = sim.expect[k] + sim.day.trains[k].dwell[sim.pos[k] + 1]
        return max(0, when - sim.t)
