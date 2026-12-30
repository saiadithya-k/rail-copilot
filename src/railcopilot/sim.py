"""The railway simulator. It jumps from event to event, in whole minutes.

It stops and asks for a decision only when there is a real choice: two or more trains
want the same single-line block, now or within LOOKAHEAD minutes. The answer is the
train that should get the block. Choosing a train that is still on its way means
"hold the others and wait for it".
"""
from __future__ import annotations

from dataclasses import dataclass
from math import ceil

from .safety import CLEARANCE, UnsafeMove, check_move
from .scenario import FOG_LIMIT, Day

LOOKAHEAD = 15    # minutes ahead that the controller can see an approaching train
RESTART = 2       # ASSUMED minutes lost when a stopped train starts again
MAX_HOLD = 45     # a train may be held back for this many minutes in total


@dataclass(frozen=True)
class Decision:
    block: int
    options: tuple[int, ...]   # train numbers in day.trains
    ready: tuple[bool, ...]    # can go now (True) or still on its way (False)


class Sim:
    AWAY, WAIT, RUN, DONE = range(4)

    def __init__(self, day: Day):
        self.day = day
        n = len(day.section.stations)
        self.last = n - 1
        self.lines = [s.lines for s in day.section.stations]
        self.t = 0
        self.status = [self.AWAY] * len(day.trains)
        self.pos = [0] * len(day.trains)
        self.ready = [t.entry for t in day.trains]          # when it can leave where it is
        self.arrive = [0] * len(day.trains)                 # real arrival (hidden from policies)
        self.expect = [0] * len(day.trains)                 # arrival the controller expects
        self.exit = [None] * len(day.trains)
        self.held = [0] * len(day.trains)
        self.stopped = [True] * len(day.trains)
        self.used = [0] * n
        self.on_line: list[int] = []
        self.next_in = 0                                    # trains are sorted by entry time
        self.active: list[int] = []                         # arrived and not finished
        self.in_block: list[int | None] = [None] * (n - 1)
        self.clear_at = [0] * (n - 1)
        self.waiting_for: dict[int, tuple] = {}
        self.log: list[dict] = []
        self.keep_log = True

    # ---------- small helpers ----------
    def is_inner(self, station: int) -> bool:
        """The two end stations are the edge of our model, with unlimited space."""
        return 0 < station < self.last

    def clone(self) -> "Sim":
        """Copy for 'what if' runs. Used by the look-ahead method and the dashboard."""
        c = object.__new__(Sim)
        c.__dict__.update(self.__dict__)
        for name in ("status", "pos", "ready", "arrive", "expect", "exit", "held", "stopped",
                     "used", "on_line", "active", "in_block", "clear_at"):
            setattr(c, name, list(getattr(self, name)))
        c.waiting_for = dict(self.waiting_for)
        c.log, c.keep_log = [], False
        return c

    def block_of(self, k: int) -> int:
        path, i = self.day.trains[k].path, self.pos[k]
        return min(path[i], path[i + 1])

    def run_time(self, k: int, leg: int, t: int) -> int:
        """Expected minutes on one leg, with fog, without bad luck."""
        train = self.day.trains[k]
        block = min(train.path[leg], train.path[leg + 1])
        run = train.run[leg]
        if self.day.fog.covers(block, t):
            limit = FOG_LIMIT[self.day.fog.level]
            run = max(run, ceil(self.day.section.blocks[block].km / limit * 60))
        return run

    def expected_exit(self, k: int) -> int:
        """If nothing else got in the way, when would this train finish?"""
        if self.exit[k] is not None:
            return self.exit[k]
        train = self.day.trains[k]
        if self.status[k] == self.RUN:
            i = self.pos[k] + 1
            return max(self.t, self.expect[k]) + (train.dwell[i] if i < self.last else 0) + train.rest[i]
        return max(self.t, self.ready[k]) + train.rest[self.pos[k]]

    def lateness(self, k: int) -> int:
        return max(0, self.expected_exit(k) - self.day.trains[k].due_exit)

    def cost(self) -> int:
        """Priority-weighted late minutes: finished trains exactly, others as expected now."""
        return sum(t.weight * self.lateness(k) for k, t in enumerate(self.day.trains))

    # ---------- moving trains ----------
    def dispatch(self, k: int) -> None:
        reason = check_move(self, k)
        if reason:
            raise UnsafeMove(f"{self.day.trains[k].id}: {reason}")
        train, i = self.day.trains[k], self.pos[k]
        block = self.block_of(k)
        here, ahead = train.path[i], train.path[i + 1]
        run = self.run_time(k, i, self.t) + (RESTART if self.stopped[k] else 0)
        if self.is_inner(here):
            self.used[here] -= 1
        if self.is_inner(ahead):
            self.used[ahead] += 1
        if i == 0:
            self.on_line.append(k)
        self.status[k] = self.RUN
        self.in_block[block] = k
        self.expect[k] = self.t + run
        self.arrive[k] = self.t + run + train.extra[i]
        self.waiting_for.pop(block, None)
        if self.keep_log:
            self.log.append({"train": train.id, "block": block, "from": here, "to": ahead,
                             "enter": self.t, "leave": self.arrive[k]})

    def _land(self, k: int) -> None:
        train = self.day.trains[k]
        block = self.block_of(k)
        self.in_block[block] = None
        self.clear_at[block] = self.t + CLEARANCE
        self.pos[k] += 1
        i = self.pos[k]
        if i == self.last:
            self.status[k], self.exit[k] = self.DONE, self.t
            self.on_line.remove(k)
            self.active.remove(k)
            return
        self.status[k] = self.WAIT
        if train.dwell[i]:
            self.stopped[k] = True
            self.ready[k] = max(self.t + train.dwell[i] + train.dwell_extra[i], train.not_before[i])
        else:
            self.stopped[k] = False
            self.ready[k] = self.t

    def _advance(self) -> bool:
        """Jump to the next minute when something happens."""
        times = []
        if self.next_in < len(self.day.trains):
            times.append(self.day.trains[self.next_in].entry)
        for k in self.active:
            if self.status[k] == self.RUN:
                times.append(self.arrive[k])
            elif self.ready[k] > self.t:
                times.append(self.ready[k])
        times += [c for c in self.clear_at if c > self.t]
        if not times:
            return False
        before, self.t = self.t, max(self.t + 1, min(times)) if min(times) <= self.t else min(times)
        for k in self.active:                      # a train that is ready but did not leave has stopped
            if self.status[k] == self.WAIT and self.ready[k] < self.t:
                self.stopped[k] = True
        for block, (blocked, _) in list(self.waiting_for.items()):
            for k in blocked:
                self.held[k] += self.t - before
        while self.next_in < len(self.day.trains) and self.day.trains[self.next_in].entry <= self.t:
            self.status[self.next_in] = self.WAIT
            self.active.append(self.next_in)
            self.next_in += 1
        for k in list(self.active):
            if self.status[k] == self.RUN and self.arrive[k] <= self.t:
                self._land(k)
        return True

    # ---------- decisions ----------
    def _approaching(self, block: int) -> list[int]:
        """Trains that will want this block within LOOKAHEAD minutes, but are not ready."""
        found = []
        for k in self.active:
            train = self.day.trains[k]
            if self.status[k] == self.RUN:
                i = self.pos[k] + 1
                if i < self.last and min(train.path[i], train.path[i + 1]) == block \
                        and self.expect[k] + train.dwell[i] <= self.t + LOOKAHEAD:
                    found.append(k)
            elif self.ready[k] > self.t and self.block_of(k) == block \
                    and self.ready[k] <= self.t + LOOKAHEAD:
                found.append(k)
        k = self.next_in
        while k < len(self.day.trains) and self.day.trains[k].entry <= self.t + LOOKAHEAD:
            if self.block_of(k) == block:
                found.append(k)
            k += 1
        return found

    def next_decision(self) -> Decision | None:
        """Run the railway until a real choice appears. None = the day is over."""
        while True:
            moved = False
            for block in range(self.last):
                if self.in_block[block] is not None or self.t < self.clear_at[block]:
                    continue
                if self.waiting_for.get(block, (None, -1))[1] == self.t:
                    continue                                   # already decided to wait this minute
                want = [k for k in self.active if self.status[k] == self.WAIT
                        and self.ready[k] <= self.t and self.block_of(k) == block]
                legal = [k for k in want if check_move(self, k) is None]
                if not legal:
                    self.waiting_for.pop(block, None)
                    continue
                coming = []
                if all(self.held[k] < MAX_HOLD for k in legal):
                    coming = self._approaching(block)
                if len(legal) + len(coming) >= 2:
                    options = (legal + coming)[:8]
                    return Decision(block, tuple(options), tuple(k in legal for k in options))
                self.dispatch(legal[0])
                moved = True
            if not moved and not self._advance():
                if self.active:
                    raise RuntimeError(f"trains are stuck at minute {self.t}")
                return None

    def apply(self, decision: Decision, choice: int) -> None:
        """Carry out a decision. `choice` is a position in decision.options."""
        k = decision.options[choice]
        if decision.ready[choice]:
            self.dispatch(k)                                   # safety is checked again here
        else:
            blocked = tuple(o for o, r in zip(decision.options, decision.ready) if r)
            self.waiting_for[decision.block] = (blocked, self.t)


def run_day(day: Day, policy) -> Sim:
    """Play a whole day with one dispatching method."""
    sim = Sim(day)
    while (decision := sim.next_decision()) is not None:
        sim.apply(decision, policy(sim, decision))
    return sim


def results(sim: Sim) -> dict:
    trains = sim.day.trains
    late = [max(0, sim.exit[k] - t.due_exit) for k, t in enumerate(trains)]
    people = [x for x, t in zip(late, trains) if t.cls < 5]
    goods = [x for x, t in zip(late, trains) if t.cls == 5]
    return {"weighted_delay": sum(x * t.weight for x, t in zip(late, trains)),
            "passenger_delay": sum(people) / max(1, len(people)),
            "freight_delay": sum(goods) / max(1, len(goods)),
            "on_time_pct": 100 * sum(x <= 15 for x in people) / max(1, len(people))}
