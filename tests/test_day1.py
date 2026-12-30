from pathlib import Path

import pandas as pd
import pytest

from railcopilot.section import Block, Section, Station
from railcopilot.timetable import extract, find_conflicts, pick_daily_trains, to_minutes

DATA = Path(__file__).resolve().parents[1] / "data" / "processed"


def make(train, direction, times, priority=3):
    """Small fake train: times = [(station, arr, dep), ...]"""
    return [{"train": train, "name": train, "type": "Exp", "priority": priority,
             "direction": direction, "seq": i, "station": s, "arr": a, "dep": d}
            for i, (s, a, d) in enumerate(times)]


def test_time_parsing():
    assert to_minutes("01:44:00") == 104
    assert to_minutes("None") is None


def test_broken_chain_is_rejected():
    a, b = Station("A", "A", 0, 0, 0, 2), Station("B", "B", 0, 0, 5, 2)
    with pytest.raises(ValueError):
        Section("bad", (a, b), (Block("B", "A", 5, 5),))


def test_midnight_keeps_counting_up():
    rows = [{"id": 1, "train_number": "1", "train_name": "T", "station_code": "A",
             "arrival": "None", "departure": "23:55:00"},
            {"id": 2, "train_number": "1", "train_name": "T", "station_code": "B",
             "arrival": "00:05:00", "departure": "None"}]
    assert extract(rows, {}, ["A", "B"]).arr.tolist() == [1435, 1445]


def test_head_on_is_found():
    t = make("1", "DN", [("A", 0, 0), ("B", 10, 10)]) + make("2", "UP", [("B", 5, 5), ("A", 15, 15)])
    assert find_conflicts(pd.DataFrame(t)).kind.tolist() == ["head-on"]


def test_crossing_at_a_station_is_fine():
    t = make("1", "DN", [("A", 0, 0), ("B", 10, 10)]) + make("2", "UP", [("B", 10, 10), ("A", 20, 20)])
    assert find_conflicts(pd.DataFrame(t)).empty


def test_conflict_across_midnight_is_found():
    t = make("1", "DN", [("A", 1435, 1435), ("B", 1445, 1445)]) + make("2", "UP", [("B", 2, 2), ("A", 12, 12)])
    assert len(find_conflicts(pd.DataFrame(t))) == 1


def test_shared_slot_keeps_the_most_important_train():
    t = (make("9", "DN", [("A", 0, 0), ("B", 10, 10)], priority=2)
         + make("1", "DN", [("A", 3, 3), ("B", 13, 13)], priority=3)
         + make("5", "DN", [("A", 30, 30), ("B", 40, 40)]))
    assert set(pick_daily_trains(pd.DataFrame(t)).train) == {"9", "5"}


def test_real_section_is_complete():
    section = Section.load(DATA / "section.json")
    daily = pd.read_csv(DATA / "timetable_daily.csv", dtype={"train": str})
    assert len(section.stations) == 11
    assert all(b.min_run_min > 0 for b in section.blocks)
    for _, g in daily.groupby("train"):
        g = g.sort_values("seq")
        assert set(g.station) == set(section.codes)
        assert (g.dep >= g.arr).all()
        assert (g.arr.values[1:] > g.dep.values[:-1]).all()   # time never goes back
