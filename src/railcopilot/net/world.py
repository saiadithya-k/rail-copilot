"""The railway network of the chosen region and one simulated day on it.

Public timetable: every train that touches the state, with running days (2026 copies). Published: number of tracks.
SIMULATED: delays, freight trains, heavy rain and cyclone days.
"""
from __future__ import annotations

import gzip
import heapq
import json
import random
from bisect import bisect_left
from dataclasses import dataclass, field, replace
from functools import lru_cache, cache
from math import asin, ceil, cos, exp, log, radians, sin, sqrt
from pathlib import Path

from ..scenario import SLOWNESS, WEIGHT
from .region import REGION

DATA = Path(__file__).resolve().parents[3] / "data" / REGION.key
FREIGHT = dict(zip(("normal", "heavy"), REGION.freight))    # SIMULATED freight trains per day
COAST = ((13.9, 79.3), (14.5, 79.5), (15.5, 79.8), (16.3, 80.5), (16.9, 81.6), (17.7, 82.7), (18.9, 83.9))   # latitude, longitude
WEATHER = {"clear": (None, 0), "rain": (60, 70), "cyclone": (30, 130)}   # ASSUMED km/h limit, radius in km


@dataclass
class Assumptions:
    """What we do not know about the real railway. The tests in scripts/robustness.py change these one at a time."""
    local_late: tuple = (0.12, 8)        # share of local trains that join late, and by how many minutes on average
    long_late: tuple = (0.40, 25)        # the same for long-distance trains
    outside_late: tuple | None = None    # (median, mean): the same long-tailed curve, only for trains that come from outside
    heavy_tail: tuple | None = None      # (median, mean): long-distance delays from a long-tailed curve instead
    slips: float = 1.0                   # how often small losses on the way happen, 1 = normal
    breakdown: float = 0.001             # chance of a 10 to 30 minute stop on each leg
    closures: int = 0                    # tracks that fail during the day


ASSUME = Assumptions()
RESTART = 2    # ASSUMED minutes lost when a stopped train starts again
EARLY = 5      # a train may run at most this many minutes early where it does not stop


@dataclass(frozen=True)
class NetTrain:
    id: str
    name: str
    cls: int
    path: tuple[int, ...]
    res: tuple[int, ...]         # which piece of track each leg uses
    run: tuple[int, ...]
    due_arr: tuple[int, ...]     # timetable
    due_dep: tuple[int, ...]
    dwell: tuple[int, ...]
    entry: int
    extra: tuple[int, ...]       # hidden bad luck
    dwell_extra: tuple[int, ...]
    pools: tuple[int, ...]       # station lines used at each place (-1 at the start)
    index: dict                  # pool -> last place in the path
    service: dict                # the timetable entry: name, kind, scope, days ...

    @property
    def weight(self) -> int:
        return WEIGHT[self.cls]

    @property
    def counted(self) -> bool:
        """Yesterday's trains fill the line at midnight but do not count in the results."""
        return self.due_dep[0] >= 0

    def __hash__(self):
        return hash(self.id)


@dataclass(frozen=True)
class Storm:
    kind: str = "clear"
    start: int = 0
    end: int = 0
    links: frozenset = frozenset()      # (u, v) pairs under the speed limit
    lon: float = 0.0
    lat: float = 0.0


@dataclass(frozen=True)
class NetDay:
    world: World
    trains: tuple[NetTrain, ...]
    storm: Storm
    label: str = ""
    weekday: int = 0             # 0 = Monday
    closed: dict = field(default_factory=dict)      # track -> (from, until): nothing may enter


def dist(p, q) -> float:
    a, b, c, d = map(radians, (*p, *q))
    return 12742 * asin(sqrt(sin((d - b) / 2) ** 2 + cos(b) * cos(d) * sin((c - a) / 2) ** 2))


class World:
    def __init__(self):
        raw = json.loads((DATA / "network.json").read_text())
        self.stations = raw["stations"]
        self.outline = raw["outline"]
        self.code = {s["code"]: i for i, s in enumerate(self.stations)}
        self.name = [s["name"] for s in self.stations]
        self.inside = [s["inside"] for s in self.stations]
        self.halt = [s["halt"] for s in self.stations]
        self.xy = [(s["lon"], s["lat"]) for s in self.stations]
        self.links = raw["links"]
        self.next = [[] for _ in self.stations]
        self.link = {}                      # (u, v) -> km, minutes, piece of track
        self.capacity, self.res_name = [], []
        for l in self.links:
            u, v = self.code[l["a"]], self.code[l["b"]]
            both = l["tracks"] == 1
            first = len(self.capacity)
            for r in range(1 if both else 2):
                self.capacity.append(max(1, l["tracks"] // 2))
                self.res_name.append((u, v) if r == 0 else (v, u))
            self.link[u, v] = (l["km"], l["min_run"], first)
            self.link[v, u] = (l["km"], l["min_run"], first if both else first + 1)
            self.next[u].append(v)
            self.next[v].append(u)
        self.single = {r for r, c in enumerate(self.capacity)
                       if self.link[self.res_name[r]][2] == self.link[self.res_name[r][::-1]][2]}
        # Station lines come in pools. On double lines each direction has its own lines, as in
        # real yards. On single lines both directions share the same loops.
        self.pool_of, self.pool_size, shared = [], [], {}
        for r, (u, v) in enumerate(self.res_name):
            big = len(self.next[v]) >= 3
            if r in self.single:
                self.pool_of.append(None)
            else:
                self.pool_of.append(len(self.pool_size))
                self.pool_size.append((4 if big else 1 if self.halt[v] else 2) + (self.capacity[r] - 1))
        for s in range(len(self.stations)):
            shared[s] = len(self.pool_size)
            # A small halt on a single line has no loop: trains cannot cross there.
            self.pool_size.append(4 if len(self.next[s]) >= 3 else 1 if self.halt[s] else 2)
        self.shared = shared
        self.junctions = [i for i in range(len(self.stations)) if len(self.next[i]) >= 3]
        with gzip.open(DATA / "trains.json.gz", "rt", encoding="utf-8") as f:
            self.services = json.load(f)

    @cache
    def near(self, s: int, radius: float = 80) -> frozenset:
        return frozenset(i for i, p in enumerate(self.xy) if dist(self.xy[s], p) <= radius)

    def pool(self, r: int, station: int) -> int:
        """Which group of station lines a train uses after arriving on track r."""
        p = self.pool_of[r]
        return self.shared[station] if p is None else p

    def route(self, a: int, b: int) -> list[int]:
        best, back, heap = {a: 0.0}, {}, [(0.0, a)]
        while heap:
            d, u = heapq.heappop(heap)
            if u == b:
                break
            if d > best[u]:
                continue
            for v in self.next[u]:
                e = d + self.link[u, v][0]
                if e < best.get(v, 1e9):
                    best[v], back[v] = e, u
                    heapq.heappush(heap, (e, v))
        path = [b]
        while path[-1] != a:
            path.append(back[path[-1]])
        return path[::-1]


@lru_cache(maxsize=1)
def world() -> World:
    return World()


def near_coast(lat: float) -> float:
    """Stations east of this longitude are close to the Bay of Bengal."""
    k = bisect_left(COAST, (lat, 0))
    if k == 0 or k == len(COAST):
        return COAST[min(k, len(COAST) - 1)][1]
    (a, x), (b, y) = COAST[k - 1], COAST[k]
    return x + (y - x) * (lat - a) / (b - a)


def run_times(w, legs, stops, dwell, cls):
    """Normal minutes per leg, but never slower than the train's own timetable needs."""
    out = []
    for i, e in enumerate(legs):
        starts = i == 0 or dwell[i] > 0
        booked = stops[i + 1][1] - stops[i][2] - (RESTART if starts else 0)
        out.append(max(1 - RESTART if starts else 1, min(ceil(w.link[e][1] * SLOWNESS[cls]), booked)))
    return tuple(out)


def build(w: World, id, name, cls, stops, delay, rng, service=None) -> NetTrain:
    """stops = [(station number, arrive, depart), ...] from the timetable."""
    path = tuple(s for s, _, _ in stops)
    legs = list(zip(path, path[1:]))
    n = len(path)
    dwell = [d - a for _, a, d in stops]
    dwell[0] = dwell[-1] = 0
    dwell = [min(x, 30) if 0 < i < n - 1 else 0 for i, x in enumerate(dwell)]
    # Hidden bad luck. Local trains stop every few km, so each stop adds less of it.
    slip, linger = (min(1, ASSUME.slips * x) for x in ((0.06, 0.08) if cls == 4 else (0.15, 0.5)))
    extra = [int(rng.random() < slip) + (rng.randint(10, 30) if rng.random() < ASSUME.breakdown else 0) for _ in legs]
    slow = [rng.choice([1, 1, 2]) if d and rng.random() < linger else 0 for d in dwell]
    res = tuple(w.link[e][2] for e in legs)
    pools = (-1, *(w.pool(r, s) for r, s in zip(res, path[1:])))
    return NetTrain(id, name, cls, path, res,
                    run_times(w, legs, stops, dwell, cls),
                    tuple(a for _, a, _ in stops), tuple(d for _, _, d in stops), tuple(dwell),
                    stops[0][2] + delay, tuple(extra), tuple(slow),
                    pools, {p: i for i, p in enumerate(pools)},
                    service or {"kind": "Freight (simulated)", "scope": f"within {REGION.place}"})


def make_day(seed: int, weather: str = "clear", traffic: str = "normal", weekday: int | None = None) -> NetDay:
    """One day with every train that runs on that weekday. Minute 0 is midnight."""
    w = world()
    today = seed % 7 if weekday is None else weekday
    rng = random.Random(f"tn-{seed}-{weather}-{traffic}")
    limit, radius = WEATHER[weather]
    storm = Storm()
    if limit:
        # Rain can fall anywhere. A cyclone is centred near the east coast.
        coast = [i for i, (x, y) in enumerate(w.xy) if x > near_coast(y)]
        c = rng.choice(coast if weather == "cyclone" else range(len(w.xy)))
        close = {i for i, p in enumerate(w.xy) if dist(p, w.xy[c]) <= radius}
        start = rng.randint(120, 780)
        storm = Storm(weather, start, start + rng.randint(300, 600),
                      frozenset(e for e in w.link if e[0] in close and e[1] in close), *w.xy[c])

    # Every train has its own source of luck, so adding or fixing one train never changes the others.
    luck = lambda *key: random.Random(f"tn-{seed}-{weather}-{key}")

    def late(t, rng):
        """How late a train joins the network. Trains from far away are late more often."""
        local = t["cls"] == 4 and t["scope"].startswith("within")
        tail = ASSUME.outside_late if ASSUME.outside_late and t["scope"].split()[0] in ("to", "passes") else None if local else ASSUME.heavy_tail
        if tail:
            median, average = tail
            return min(600, int(median * exp(rng.gauss(0, sqrt(2 * log(average / median))))))
        often, mean = ASSUME.local_late if local else ASSUME.long_late
        if weather != "clear":
            often, mean = often * 1.3, mean * 1.3
        return min(240, int(rng.expovariate(1 / mean))) if rng.random() < often else rng.randint(0, 1 if local else 4)

    trains, delays = [], {}
    for shift, day in ((0, today), (-1440, (today - 1) % 7)):
        for t in w.services:
            if day not in t["days"]:
                continue
            path = t["path"]
            if shift and path[-1][1] + shift < 0 and path[0][2] + shift < -240:
                continue                               # yesterday's train that is already gone
            delay = delays.setdefault((t["id"], shift), late(t, luck("late", t["id"], shift)))      # one train, one delay, in all its parts
            stops = [(w.code[c], a + shift, d + shift) for c, a, d, _ in path]
            trains.append(build(w, t["id"], t["name"], t["cls"], stops, delay, luck("run", t["id"], t["part"], shift), t))
    hubs = [i for i in w.junctions if w.inside[i]]
    rng = luck("freight")
    made = 0
    while made < FREIGHT[traffic]:
        a, b = rng.sample(hubs, 2)
        if not 60 <= dist(w.xy[a], w.xy[b]) <= 330:
            continue
        made += 1
        t = rng.randint(-240, 1320)
        stops = [(a, t, t)]
        path = w.route(a, b)
        for u, v in zip(path, path[1:]):
            t += ceil(w.link[u, v][1] * SLOWNESS[5] * 1.35)       # ASSUMED 35% spare time
            stops.append((v, t, t))
        trains.append(build(w, f"F{made:03d}", "Freight (simulated)", 5, stops, 0, luck("run", made)))
    trains.sort(key=lambda x: (x.entry, x.id))
    rng, closed = luck("closures"), {}
    for r in rng.sample(range(len(w.capacity)), ASSUME.closures):
        start = rng.randint(240, 1080)
        closed[r] = (start, start + rng.randint(60, 180))
    return NetDay(w, tuple(trains), storm, f"seed {seed}, {weather}, {traffic} freight", today, closed)


_CLEAN: dict = {}


def without_luck(day: NetDay) -> NetDay:
    """The same day as a controller would forecast it: no hidden bad luck."""
    hit = _CLEAN.get(id(day))
    if hit is None or hit[0] is not day:
        if len(_CLEAN) > 8:
            _CLEAN.clear()
        trains = tuple(replace(t, extra=(0,) * len(t.extra), dwell_extra=(0,) * len(t.dwell_extra)) for t in day.trains)
        hit = _CLEAN[id(day)] = (day, replace(day, trains=trains))
    return hit[1]
