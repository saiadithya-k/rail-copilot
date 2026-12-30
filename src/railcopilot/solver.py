"""The exact answer for SMALL cases, using Google's CP-SAT solver.

The solver sees the whole future, including the hidden bad luck. No real controller
could. So its answer is a LIMIT: the best that any method could possibly do under our
rules. The gap to it shows how much room for improvement is left.
"""
from __future__ import annotations

from dataclasses import replace
from math import ceil

from ortools.sat.python import cp_model

from .safety import CLEARANCE
from .scenario import FOG_LIMIT, Day, Fog
from .sim import RESTART


def small_case(day: Day, start: int, minutes: int = 150, most: int = 8) -> Day:
    """Cut a small piece out of a day. Fog, if any, covers the whole piece, so running
    times do not depend on the clock (this keeps the solver model simple)."""
    trains = tuple(t for t in day.trains if start <= t.entry < start + minutes)[:most]
    fog = day.fog if day.fog.level == "none" else replace(day.fog, start=0, end=10_000)
    return Day(day.section, trains, fog, f"{day.label}, from minute {start}")


def solve(day: Day, seconds: float = 20, workers: int = 2) -> dict:
    m = cp_model.CpModel()
    n = len(day.section.stations)
    horizon = max(t.entry + sum(t.run) + sum(t.extra) for t in day.trains) + 900
    by_block = [[] for _ in range(n - 1)]
    by_station = [[] for _ in range(n)]
    cost = []
    for t in day.trains:
        dep = [m.new_int_var(t.entry, horizon, "") for _ in range(n - 1)]
        arr = [None] * n
        for i in range(n - 1):
            block = min(t.path[i], t.path[i + 1])
            run = t.run[i]
            if day.fog.level != "none" and day.fog.first_block <= block <= day.fog.last_block:
                run = max(run, ceil(day.section.blocks[block].km / FOG_LIMIT[day.fog.level] * 60))
            run += t.extra[i]
            arr[i + 1] = m.new_int_var(t.entry, horizon, "")
            if i == 0:
                stopped = 1                                   # every train starts from rest
            elif t.dwell[i]:
                stopped = 1
                m.add(dep[i] >= arr[i] + t.dwell[i] + t.dwell_extra[i])
                m.add(dep[i] >= t.not_before[i])
            else:
                stopped = m.new_bool_var("")                  # did it have to wait?
                m.add(dep[i] >= arr[i])
                m.add(dep[i] == arr[i]).only_enforce_if(~stopped)
            m.add(arr[i + 1] == dep[i] + run + RESTART * stopped)
            size = m.new_int_var(0, horizon, "")
            end = m.new_int_var(0, horizon + CLEARANCE, "")
            m.add(end == arr[i + 1] + CLEARANCE)
            by_block[block].append(m.new_interval_var(dep[i], size, end, ""))
        for i in range(1, n - 1):                             # a line is held from the last start
            size = m.new_int_var(0, horizon, "")
            by_station[t.path[i]].append(m.new_interval_var(dep[i - 1], size, dep[i], ""))
        late = m.new_int_var(0, horizon, "")
        m.add(late >= arr[n - 1] - t.due_exit)
        cost.append(t.weight * late)
    for intervals in by_block:
        m.add_no_overlap(intervals)
    for s in range(1, n - 1):
        m.add_cumulative(by_station[s], [1] * len(by_station[s]), day.section.stations[s].lines)
    m.minimize(sum(cost))
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = seconds
    solver.parameters.num_workers = workers
    status = solver.solve(m)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return {"status": solver.status_name(status), "cost": None, "bound": None, "seconds": solver.wall_time}
    return {"status": solver.status_name(status), "cost": int(solver.objective_value),
            "bound": int(solver.best_objective_bound), "seconds": solver.wall_time}
