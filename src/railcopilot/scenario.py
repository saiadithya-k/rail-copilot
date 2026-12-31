"""Make one simulated day: real timetable + SIMULATED delays, fog and freight trains.

All the luck of the day (late arrivals, slow runs) is drawn here, BEFORE anyone makes
a decision. So every dispatching method faces exactly the same day. That is what makes
the comparison fair.
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from math import ceil
from pathlib import Path

from .section import Section

DATA = Path(__file__).resolve().parents[2] / "data" / "processed"

WEIGHT = {1: 5, 2: 4, 3: 3, 4: 2, 5: 1}                    # cost of one late minute, by class
SLOWNESS = {1: 1.0, 2: 1.0, 3: 1.05, 4: 1.25, 5: 1.6}      # ASSUMED running time vs the fastest train
FOG_LIMIT = {"none": None, "light": 75, "dense": 60}       # km/h: with / without a fog device
FREIGHT = {"normal": 4, "heavy": 12}                       # SIMULATED freight trains per day


@dataclass(frozen=True)
class Train:
    id: str
    name: str
    cls: int                     # 1 = most important ... 5 = freight
    dn: bool                     # True: first -> last station
    path: tuple[int, ...]        # station numbers in the order this train visits them
    entry: int                   # minute it really turns up (delay included)
    planned_entry: int
    due_exit: int                # timetable time at the last station
    run: tuple[int, ...]         # normal running time on each leg
    extra: tuple[int, ...]       # hidden bad luck on each leg
    dwell: tuple[int, ...]       # planned stop at each station, 0 = runs through
    dwell_extra: tuple[int, ...]
    not_before: tuple[int, ...]  # a passenger stop may not depart early
    rest: tuple[int, ...]        # minutes still needed from each station on a clear road

    @property
    def weight(self) -> int:
        return WEIGHT[self.cls]


@dataclass(frozen=True)
class Fog:
    level: str = "none"
    start: int = 0
    end: int = 0
    first_block: int = 0
    last_block: int = -1

    def covers(self, block: int, t: int) -> bool:
        return (self.level != "none" and self.start <= t < self.end
                and self.first_block <= block <= self.last_block)


@dataclass(frozen=True)
class Day:
    section: Section
    trains: tuple[Train, ...]
    fog: Fog
    label: str = ""


def make_train(section: Section, id: str, name: str, cls: int, dn: bool, planned_entry: int,
               due_exit: int | None = None, delay: int = 0, dwell=None, not_before=None,
               extra=None, dwell_extra=None) -> Train:
    n = len(section.stations)
    path = tuple(range(n)) if dn else tuple(range(n - 1, -1, -1))
    legs = [min(a, b) for a, b in zip(path, path[1:])]
    run = tuple(ceil(section.blocks[b].min_run_min * SLOWNESS[cls]) for b in legs)
    dwell = tuple(dwell or [0] * n)
    rest = [0] * n
    for i in range(n - 2, -1, -1):
        rest[i] = run[i] + rest[i + 1] + (dwell[i + 1] if i + 1 < n - 1 else 0)
    if due_exit is None:                       # freight has no timetable: allow 50% spare time
        due_exit = planned_entry + ceil(rest[0] * 1.5)
    return Train(id, name, cls, dn, path, planned_entry + delay, planned_entry, due_exit, run,
                 tuple(extra or [0] * (n - 1)), dwell, tuple(dwell_extra or [0] * n),
                 tuple(not_before or [0] * n), tuple(rest))


def load_timetable() -> tuple[Section, pd.DataFrame]:  # noqa: F821
    import pandas as pd                      # only version 1 needs it
    return (Section.load(DATA / "section.json"),
            pd.read_csv(DATA / "timetable_daily.csv", dtype={"train": str}))


_CACHE: dict = {}


def make_day(seed: int, fog: str = "none", traffic: str = "normal") -> Day:
    """Same seed + same settings = exactly the same day, every time."""
    if not _CACHE:
        section, table = load_timetable()
        _CACHE["section"] = section
        _CACHE["trains"] = [g.sort_values("seq").to_dict("records") for _, g in table.groupby("train")]
    section = _CACHE["section"]
    n = len(section.stations)
    rng = random.Random(f"{seed}-{fog}-{traffic}")

    def bad_luck():
        extra = [rng.choice([0, 0, 0, 1, 1, 2]) + (rng.randint(10, 30) if rng.random() < 0.01 else 0)
                 for _ in range(n - 1)]
        return extra, [rng.choice([0, 0, 1, 2]) for _ in range(n)]

    def late(mean):
        if rng.random() < 0.55:
            return rng.randint(0, 5)
        return min(180, int(rng.expovariate(1 / mean)))

    weather = Fog()
    if fog != "none":                          # night and morning fog over part of the line
        length = rng.randint(5, 10)
        first = rng.randint(0, (n - 1) - length)
        weather = Fog(fog, rng.randint(0, 120), rng.randint(480, 660), first, first + length - 1)

    trains = []
    for rows in _CACHE["trains"]:
        dwell = [r["dep"] - r["arr"] for r in rows]
        dwell[0] = dwell[-1] = 0
        extra, dwell_extra = bad_luck()
        trains.append(make_train(
            section, rows[0]["train"], rows[0]["name"], int(rows[0]["priority"]),
            rows[0]["direction"] == "DN", rows[0]["dep"], rows[-1]["arr"],
            delay=late(25 if fog == "none" else 45), dwell=dwell,
            not_before=[r["dep"] if d else 0 for r, d in zip(rows, dwell)],
            extra=extra, dwell_extra=dwell_extra))
    for i in range(FREIGHT[traffic]):
        extra, dwell_extra = bad_luck()
        trains.append(make_train(section, f"F{i + 1:02d}", "Freight (simulated)", 5, i % 2 == 0,
                                 rng.randint(0, 1320), extra=extra, dwell_extra=dwell_extra))
    trains.sort(key=lambda x: (x.entry, x.id))
    return Day(section, tuple(trains), weather, f"seed {seed}, {fog} fog, {traffic} traffic")
