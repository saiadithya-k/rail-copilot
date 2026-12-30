"""The railway at this moment.

Every train is placed where the public timetable says it should be, moved by its real delay
when we know it. The same simulator then plays the next hour, to find the places where two
trains will want the same track. Nothing here is random and nothing is invented: there is no
simulated luck, weather or freight.
"""
from __future__ import annotations

from collections import defaultdict
from heapq import heapify

from ..sim import LOOKAHEAD
from .policies import RULE
from .sim import _ARRIVE, _ENTER_SOON, _READY, AWAY, DONE, RUN, WAIT, NetSim
from .world import NetDay, Storm, build, world


class NoLuck:
    """Stands in for the random generator: nothing unlucky ever happens."""
    random = staticmethod(lambda: 1.0)
    choice = staticmethod(lambda x: x[0])
    randint = staticmethod(lambda a, b: a)


def key(service: dict, shift: int) -> tuple:
    return service["id"], service["part"], shift


VERY_LATE = 900         # minutes: a train this late can still be on the line, if a real report says so


def runs(weekday: int, now: int, back: int = 300):
    """Trains that can be on the line around now: yesterday's, today's and early tomorrow's."""
    for shift, day in ((-1440, weekday - 1), (0, weekday), (1440, weekday + 1)):
        for t in world().services:
            if day % 7 in t["days"]:
                first, last = t["path"][0][2] + shift, t["path"][-1][1] + shift
                if last > now - back and first < now + 240:
                    yield t, shift


def snapshot(now: int, weekday: int, delays: dict | None = None, cancelled: frozenset = frozenset()) -> NetSim:
    """The state of the railway at minute `now` (0 = midnight today). delays: key -> minutes late."""
    w, delays = world(), delays or {}
    trains = []
    for t, shift in runs(weekday, now, VERY_LATE):
        k = key(t, shift)
        if k in cancelled or (k not in delays and t["path"][-1][1] + shift <= now - 300):
            continue
        stops = [(w.code[c], a + shift, d + shift) for c, a, d, _ in t["path"]]
        trains.append(build(w, t["id"], t["name"], t["cls"], stops, delays.get(k, 0), NoLuck, {**t, "key": k}))
    trains.sort(key=lambda x: (x.entry, x.id))
    sim = NetSim(NetDay(w, tuple(trains), Storm(), "live", weekday))
    sim.t, sim.heap, sim.want, sim.dirty = now, [], defaultdict(set), set()
    for k, t in enumerate(trains):
        late, last = delays.get(t.service["key"], 0), len(t.path) - 1
        if t.entry > now:
            sim.heap += [(max(now, t.entry - LOOKAHEAD), _ENTER_SOON, k), (t.entry, _READY, k)]
            continue
        if t.due_arr[last] + late <= now:
            sim.status[k], sim.pos[k], sim.exit[k] = DONE, last, t.due_arr[last] + late
            continue
        i = max(j for j in range(last) if t.due_dep[j] + late <= now or j == 0)
        if t.due_arr[i + 1] + late <= now:                  # standing at the next station
            i += 1
            _stand(sim, k, i, max(now, t.due_dep[i] + late))
            continue
        r = t.res[i]
        # Timetable positions are estimates, so two trains can appear on one track. Then the
        # later one is shown waiting at the station behind.
        if sim.busy[r] >= sim.capacity[r]:
            _stand(sim, k, i, now)
            continue
        sim.status[k], sim.pos[k], sim.stopped[k] = RUN, i, False
        sim.left[k] = t.due_dep[i] + late
        sim.arrive[k] = max(now + 1, t.due_arr[i + 1] + late)
        sim.busy[r] += 1
        if i + 1 < last:
            _hold_line(sim, k, t.pools[i + 1])
        sim.expect_ready(k, sim.arrive[k])
        sim.heap.append((sim.arrive[k], _ARRIVE, k))
        if (nxt := sim.next_res(k)) is not None:
            sim.want[nxt].add(k)
    heapify(sim.heap)
    return sim


def _hold_line(sim, k, pool):
    sim.at[pool].add(k)
    if len(sim.at[pool]) >= sim.lines[pool]:
        sim._crowded.add(pool)


def _stand(sim, k, i, ready):
    t = sim.day.trains[k]
    sim.status[k], sim.pos[k], sim.ready[k] = WAIT, i, ready
    if t.pools[i] >= 0:
        _hold_line(sim, k, t.pools[i])
    sim.want[t.res[i]].add(k)
    sim.heap.append((max(ready, sim.t), _READY, k))
    sim.dirty.add(t.res[i])
