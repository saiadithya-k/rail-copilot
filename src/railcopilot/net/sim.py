"""Network simulator: single, double and four-track lines that meet at junctions.

Same idea as version 1: it stops only when two or more trains want the same piece of
track. New: it looks only at places where something just changed, so it stays fast
with hundreds of trains.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from heapq import heappop, heappush
from math import ceil

from ..safety import CLEARANCE, UnsafeMove
from ..sim import LOOKAHEAD, MAX_HOLD, RESTART
from .world import EARLY, WEATHER, NetDay, without_luck

AWAY, WAIT, RUN, DONE = range(4)
MAX_WAIT = 45        # a ready train that has waited this long goes next, whoever else is there
_ENTER_SOON, _READY, _ARRIVE, _CLEAR, _LOOK = range(5)


@dataclass(frozen=True)
class Decision:
    res: int
    options: tuple[int, ...]
    ready: tuple[bool, ...]


class NetSim:
    AWAY, WAIT, RUN, DONE = AWAY, WAIT, RUN, DONE

    def __init__(self, day: NetDay):
        self.day, w = day, day.world
        n = len(day.trains)
        self.t = min((t.entry for t in day.trains), default=0) - LOOKAHEAD
        self.status, self.pos, self.held = [AWAY] * n, [0] * n, [0] * n
        self.ready = [t.entry for t in day.trains]       # known or expected time it can leave
        self.arrive, self.exit = [0] * n, [None] * n
        self.stopped = [True] * n
        self.left = [0] * n                              # when it entered the track it is on
        self.lines, self.capacity = w.pool_size, w.capacity
        self.at = [set() for _ in w.pool_size]           # trains that hold a line in each pool
        self.busy = [0] * len(w.capacity)
        self.clear_at = [-10 ** 6] * len(w.capacity)
        self.want = defaultdict(set)                     # track -> trains that want it now or soon
        self.dirty, self.refused = set(), set()
        self.holding: dict[int, tuple] = {}
        self.points: list[tuple[int, int, int]] = []     # (train, place in path, minutes late)
        self.log, self.keep_log = [], True
        self.heap = []
        for k, t in enumerate(day.trains):
            heappush(self.heap, (t.entry - LOOKAHEAD, _ENTER_SOON, k))
            heappush(self.heap, (t.entry, _READY, k))
        self.closed = day.closed
        for r, (start, end) in day.closed.items():
            heappush(self.heap, (end, _CLEAR, r))
        self.members = None
        self.over = False

    # ---------- questions about the state ----------
    def next_res(self, k):
        """The track this train wants next (after its current leg, if it is running)."""
        i = self.pos[k] + (self.status[k] == RUN)
        res = self.day.trains[k].res
        return res[i] if i < len(res) else None

    def run_time(self, k, leg, t):
        train = self.day.trains[k]
        run, storm = train.run[leg], self.day.storm
        if storm.kind != "clear" and storm.start <= t < storm.end:
            e = (train.path[leg], train.path[leg + 1])
            if e in storm.links:
                run = max(run, ceil(self.day.world.link[e][0] / WEATHER[storm.kind][0] * 60))
        return run

    def signed(self, k) -> int:
        """Minutes behind (+) or ahead (-) of the timetable, as known right now."""
        train, i = self.day.trains[k], self.pos[k]
        if self.status[k] == DONE:
            return self.exit[k] - train.due_arr[-1]
        if self.status[k] == RUN:
            if i + 1 == len(train.path) - 1:
                return max(self.t, self.ready[k]) - train.due_arr[-1]
            return max(self.t, self.ready[k]) - train.due_dep[i + 1]
        return max(self.t, self.ready[k]) - train.due_dep[i]

    def lateness(self, k) -> int:
        return max(0, self.signed(k))

    def cost(self) -> int:
        ks = self.members if self.members is not None else range(len(self.day.trains))
        return sum(self.day.trains[k].weight * self.lateness(k) for k in ks)

    # ---------- safety ----------
    def check(self, k) -> str | None:
        if self.status[k] != WAIT:
            return "train is not standing at a station"
        if self.ready[k] > self.t:
            return "train is not ready to leave yet"
        train, i = self.day.trains[k], self.pos[k]
        r = train.res[i]
        if r in self.closed and self.closed[r][0] <= self.t < self.closed[r][1]:
            return "track is closed"
        if self.busy[r] >= self.capacity[r]:
            return "track is occupied"
        if self.t < self.clear_at[r]:
            return "track was cleared too recently"
        ahead = train.pools[i + 1]
        if i + 1 < len(train.path) - 1:                  # its last station takes it off the line
            room = self.lines[ahead] - len(self.at[ahead])
            if room <= 0:
                return "no free line at the next station"
            if room == 1 and self._locks(k, ahead):
                return "move could lead to a deadlock"
        return None

    def _locks(self, mover, ahead) -> bool:
        """Deadlock check, fast version.

        If a free line is left at the next station after the move, other trains can still
        pass through it one by one, so nothing new can lock. Only a move that takes the LAST
        line needs checking: every full station must be able to let one train out.
        """
        here = self.day.trains[mover].pools[self.pos[mover]]
        full = {s for s in self._full() if s != here}
        full.add(ahead)
        trains, pos, status = self.day.trains, self.pos, self.status
        # Which other full stations each train still has to pass through.
        needs = {}
        for s in full:
            needs[s] = rows = []
            for k in (*self.at[s], *((mover,) if s == ahead else ())):
                if k == mover and s != ahead:
                    continue
                train = trains[k]
                place, last = pos[k] + (status[k] == RUN or k == mover), len(train.path) - 1
                index = train.index
                row = [f for f in full & index.keys() if f != s and place < index[f] < last]
                rows.append(row)
                if not row:                              # this train can leave freely
                    break
        while full:
            freed = [s for s in full if any(full.isdisjoint(row) for row in needs[s])]
            if not freed:
                return True
            full.difference_update(freed)
        return False

    def _full(self):
        return [s for s in self._crowded if len(self.at[s]) >= self.lines[s]]

    @property
    def _crowded(self):
        return self.__dict__.setdefault("_busy_stations", set())

    # ---------- moving ----------
    def dispatch(self, k):
        reason = self.check(k)
        if reason:
            raise UnsafeMove(f"{self.day.trains[k].id}: {reason}")
        train, i = self.day.trains[k], self.pos[k]
        here, ahead, r = train.path[i], train.path[i + 1], train.res[i]
        run = self.run_time(k, i, self.t) + (RESTART if self.stopped[k] else 0)
        mine, there = train.pools[i], train.pools[i + 1]
        if mine >= 0:
            self.at[mine].discard(k)
            self._crowded.discard(mine)
            for u in self.day.world.next[here]:          # a line became free: neighbours may move
                rr = self.day.world.link[u, here][2]
                if self.want.get(rr):
                    self.dirty.add(rr)
        if i + 1 < len(train.path) - 1:
            self.at[there].add(k)
            if len(self.at[there]) >= self.lines[there]:
                self._crowded.add(there)
        self.left[k] = self.t
        self.want[r].discard(k)
        self.busy[r] += 1
        self.status[k] = RUN
        run = max(1, run)
        self.arrive[k] = self.t + run + train.extra[i]
        self.expect_ready(k, self.t + run)
        self.holding.pop(r, None)
        heappush(self.heap, (self.arrive[k], _ARRIVE, k))
        nxt = self.next_res(k)
        if nxt is not None:
            self.want[nxt].add(k)
        self.dirty |= self.refused
        self.refused.clear()
        if self.busy[r] < self.capacity[r]:
            self.dirty.add(r)
        if self.keep_log:
            self.log.append((k, r, here, ahead, self.t, self.arrive[k]))

    def expect_ready(self, k, lands):
        train, i = self.day.trains[k], self.pos[k] + 1
        if i == len(train.path) - 1:
            self.ready[k] = lands
        elif train.dwell[i]:
            self.ready[k] = max(lands + train.dwell[i], train.due_dep[i])
        else:
            self.ready[k] = max(lands, train.due_dep[i] - EARLY)

    def _land(self, k):
        train = self.day.trains[k]
        r = train.res[self.pos[k]]
        self.busy[r] -= 1
        self.clear_at[r] = self.t + CLEARANCE
        heappush(self.heap, (self.t + CLEARANCE, _CLEAR, r))
        i = self.pos[k] = self.pos[k] + 1
        last = len(train.path) - 1
        if i == last or len(self.day.world.next[train.path[i]]) >= 3:
            self.points.append((k, i, max(0, self.t - train.due_arr[i])))
        if i == last:
            self.status[k], self.exit[k] = DONE, self.t
            return
        self.status[k] = WAIT
        self.stopped[k] = bool(train.dwell[i])
        go = self.t + train.dwell[i] + train.dwell_extra[i]
        self.ready[k] = max(go, train.due_dep[i] - (0 if train.dwell[i] else EARLY))
        if self.ready[k] > self.t:
            self.stopped[k] = True
            heappush(self.heap, (self.ready[k], _READY, k))
        self.dirty.add(train.res[i])

    def _advance(self) -> bool:
        if not self.heap:
            return False
        self.t = now = self.heap[0][0]
        while self.heap and self.heap[0][0] == now:
            _, kind, x = heappop(self.heap)
            if kind == _ARRIVE:
                if self.status[x] == RUN and self.arrive[x] == now:
                    self._land(x)
            elif kind == _ENTER_SOON:
                self.want[self.day.trains[x].res[0]].add(x)
            elif kind == _READY:
                if self.status[x] == AWAY:
                    self.status[x] = WAIT
                    self.want[self.day.trains[x].res[0]].add(x)
                if self.status[x] == WAIT:
                    self.dirty.add(self.day.trains[x].res[self.pos[x]])
            else:
                self.dirty.add(x)
        return True

    # ---------- decisions ----------
    def next_decision(self, until: int | None = None) -> Decision | None:
        """Run to the next real choice. With `until`, stop there instead: the caller can tell
        by self.over whether the day has ended."""
        while True:
            while self.dirty:
                r = min(self.dirty)
                self.dirty.discard(r)
                if self.busy[r] >= self.capacity[r] or self.t < self.clear_at[r] or not self.want.get(r):
                    continue
                legal, coming = [], []
                for k in sorted(self.want[r]):
                    if self.status[k] == WAIT and self.ready[k] <= self.t:
                        if self.ready[k] < self.t:
                            self.stopped[k] = True
                        reason = self.check(k)
                        if reason is None:
                            legal.append(k)
                        elif "deadlock" in reason:
                            self.refused.add(r)
                    elif self.ready[k] <= self.t + LOOKAHEAD:
                        coming.append(k)
                if r in self.holding:                    # count the minutes spent waiting
                    blocked, since = self.holding.pop(r)
                    for k in blocked:
                        self.held[k] += self.t - since
                if not legal:
                    continue
                if any(self.held[k] >= MAX_HOLD for k in legal):
                    coming = []
                overdue = [k for k in legal if self.t - self.ready[k] >= MAX_WAIT]
                if overdue:                              # fairness: nobody waits for ever
                    self.dispatch(min(overdue, key=lambda k: self.ready[k]))
                    continue
                if len(legal) + len(coming) < 2:
                    self.dispatch(legal[0])
                    continue
                legal.sort(key=lambda k: (self.ready[k], k))
                coming.sort(key=lambda k: (self.ready[k], k))
                options = (legal + coming)[:8]
                return Decision(r, tuple(options), tuple(k in legal for k in options))
            if until is not None and self.heap and self.heap[0][0] > until:
                self.t = max(self.t, until)
                return None
            if not self._advance():
                self.over = True
                left = [k for k, s in enumerate(self.status) if s != DONE and (self.members is None or k in self.members)]
                if left:
                    raise RuntimeError(f"{len(left)} trains are stuck at minute {self.t}")
                return None

    def apply(self, d: Decision, choice: int):
        k = d.options[choice]
        if d.ready[choice]:
            self.dispatch(k)
        else:
            self.holding[d.res] = (tuple(o for o, r in zip(d.options, d.ready) if r), self.t)
            heappush(self.heap, (max(self.t + 1, min(self.t + 5, self.ready[k])), _LOOK, d.res))

    # ---------- what-if copies ----------
    def local_copy(self, res: int, horizon: int, forecast: bool = True, radius: float = 80) -> NetSim:
        """A small copy with only the trains near this track. Far trains cannot matter
        within the horizon, and leaving them out makes 'what if' runs many times faster."""
        w = self.day.world
        close = w.near(w.res_name[res][0], radius)
        c = object.__new__(NetSim)
        c.day = without_luck(self.day) if forecast else self.day
        c.t, c.over, c._zones = self.t, False, getattr(self, "_zones", None)
        keep = []
        for k, s in enumerate(self.status):
            if s == DONE:
                continue
            train = self.day.trains[k]
            if s == AWAY and train.entry > self.t + horizon:
                break                                    # sorted by entry time
            if train.path[self.pos[k]] in close:
                keep.append(k)
        c.members = set(keep)
        for name in ("status", "pos", "held", "ready", "arrive", "exit", "stopped", "left", "busy", "clear_at"):
            setattr(c, name, list(getattr(self, name)))
        c.lines, c.capacity = self.lines, self.capacity
        c.at = [set(s) & c.members if s else set() for s in self.at]
        c.__dict__["_busy_stations"] = {s for s in self._crowded if len(c.at[s]) >= c.lines[s]}
        c.want, c.heap = defaultdict(set), []
        c.busy = [0] * len(self.busy)
        c.dirty, c.refused, c.holding = set(self.dirty), set(), {}
        c.points, c.log, c.keep_log = [], [], False
        for k in keep:
            train, i = self.day.trains[k], self.pos[k]
            if self.status[k] == RUN:
                c.busy[train.res[i]] += 1
                if forecast:
                    lands = self.t + 1
                    if self.arrive[k] - train.extra[i] > self.t:
                        lands = self.arrive[k] - train.extra[i]
                    c.arrive[k] = lands
                c.heap.append((c.arrive[k], _ARRIVE, k))
                nxt = c.next_res(k)
                if nxt is not None:
                    c.want[nxt].add(k)
            else:
                if self.status[k] == WAIT or train.entry <= self.t + LOOKAHEAD:
                    c.want[train.res[i]].add(k)
                else:
                    c.heap.append((train.entry - LOOKAHEAD, _ENTER_SOON, k))
                c.heap.append((max(self.t + 1, self.ready[k]), _READY, k))
        for r, when in enumerate(self.clear_at):
            if when > self.t:
                c.heap.append((when, _CLEAR, r))
        c.closed = {r: x for r, x in self.closed.items() if not forecast or x[0] <= self.t}      # nobody can foresee a failure
        for r, (start, end) in c.closed.items():
            if end > self.t:
                c.heap.append((end, _CLEAR, r))
        c.heap.sort()
        return c


def play(sim: NetSim, policy, until: int = 10 ** 9) -> None:
    while sim.t < until and (d := sim.next_decision()) is not None:
        if sim.t >= until:
            return
        sim.apply(d, policy(sim, d))


def run_day(day: NetDay, policy) -> NetSim:
    sim = NetSim(day)
    play(sim, policy)
    return sim


def results(sim: NetSim) -> dict:
    """Delay is measured at every junction a train passes and at its last station."""
    trains = sim.day.trains
    by = defaultdict(list)
    for k, _, late in sim.points:
        if trains[k].counted:
            by[k].append(late)
    mean = {k: sum(v) / len(v) for k, v in by.items()}
    people = [v for k, v in mean.items() if trains[k].cls < 5]
    goods = [v for k, v in mean.items() if trains[k].cls == 5]
    end = [max(0, sim.exit[k] - t.due_arr[-1]) for k, t in enumerate(trains) if t.cls < 5 and t.counted]
    return {"weighted_delay": sum(v * trains[k].weight for k, v in mean.items()),
            "passenger_delay": sum(people) / len(people), "freight_delay": sum(goods) / max(1, len(goods)),
            "on_time_pct": 100 * sum(x <= 15 for x in end) / len(end)}


def audit(sim: NetSim) -> list[str]:
    """Independent safety check of the finished day, from the log only."""
    problems, w = [], sim.day.world
    track, station, legs = defaultdict(list), defaultdict(list), defaultdict(int)
    for k, r, here, ahead, enter, leave in sim.log:
        train = sim.day.trains[k]
        i = legs[k]
        legs[k] += 1
        if r in sim.day.closed and sim.day.closed[r][0] <= enter < sim.day.closed[r][1]:
            problems.append(f"{train.id} entered a closed track")
        track[r] += [(enter, 1), (leave + CLEARANCE if w.capacity[r] == 1 else leave, -1)]
        if i > 0:
            station[train.pools[i]].append((enter, -1))
        if i + 1 < len(train.path) - 1:
            station[train.pools[i + 1]].append((enter, 1))
    for r, ev in track.items():
        count = 0
        for _, step in sorted(ev):
            count += step
            if count > w.capacity[r]:
                problems.append(f"track {w.res_name[r]}: too many trains")
                break
    for s, ev in station.items():
        count = 0
        for _, step in sorted(ev):
            count += step
            if count > w.pool_size[s]:
                problems.append(f"station lines {s}: more trains than lines")
                break
    problems += [f"{t.id} did not finish" for k, t in enumerate(sim.day.trains) if legs[k] != len(t.res)]
    return problems
