"""Turn the public timetable into a clean table for our section.

One row = one train at one station. Times are minutes after midnight, and they
keep counting past 1440 when a train runs over midnight, so time never goes back.
"""
from __future__ import annotations

from collections import defaultdict

import pandas as pd

DAY = 1440  # minutes in a day

# Smaller number = more important. A simplified version of the published order of
# precedence. Freight (class 5) is added as SIMULATED traffic on Day 2.
PRIORITY = {"Raj": 1, "Shtb": 1, "Drnt": 1, "SF": 2, "GR": 2,
            "Mail": 3, "Exp": 3, "SKr": 3, "Pass": 4}


def to_minutes(text: str | None) -> int | None:
    """'01:44:00' -> 104. The dataset writes missing times as the word 'None'."""
    if text in (None, "None", ""):
        return None
    hours, minutes, _ = text.split(":")
    return int(hours) * 60 + int(minutes)


def extract(schedules: list[dict], train_types: dict[str, str], route: list[str]) -> pd.DataFrame:
    """Keep every train that visits ALL our stations, in order, in either direction."""
    by_train: dict[str, list[dict]] = defaultdict(list)
    for row in schedules:
        by_train[row["train_number"]].append(row)

    out = []
    for train, rows in by_train.items():
        rows.sort(key=lambda r: r["id"])
        codes = [r["station_code"] for r in rows]
        if route[0] not in codes or route[-1] not in codes:
            continue
        i, j = codes.index(route[0]), codes.index(route[-1])
        direction = "DN" if i < j else "UP"   # our own label: DN = first -> last station
        part = rows[min(i, j): max(i, j) + 1]
        expected = route if direction == "DN" else route[::-1]
        if [r["station_code"] for r in part] != expected:
            continue                          # took another path or skips a station

        clock = None
        for seq, row in enumerate(part):
            arr, dep = to_minutes(row["arrival"]), to_minutes(row["departure"])
            arr = dep if arr is None else arr   # train starts here
            dep = arr if dep is None else dep   # train ends here
            if clock is not None:
                while arr < clock:              # crossed midnight
                    arr += DAY
            while dep < arr:
                dep += DAY
            clock = dep
            kind = train_types.get(train, "Exp")
            out.append({"train": train, "name": row["train_name"].strip(), "type": kind,
                        "priority": PRIORITY.get(kind, 3), "direction": direction,
                        "seq": seq, "station": row["station_code"], "arr": arr, "dep": dep})
    return pd.DataFrame(out)


def pick_daily_trains(table: pd.DataFrame, same_slot_min: int = 10) -> pd.DataFrame:
    """Choose one train per time slot.

    The data has no running days, so weekly trains that share a slot look as if
    they all run every day. Two trains entering the same way within a few minutes
    cannot both use the first single-line block, so we treat them as ONE slot and
    keep the most important (then the lowest train number, so it is repeatable).
    """
    entry = table[table.seq == 0].sort_values(["direction", "dep", "train"])
    keep = []
    for _, group in entry.groupby("direction"):
        slot: list = []
        for row in group.itertuples():
            if slot and row.dep - slot[0].dep >= same_slot_min:
                keep.append(min(slot, key=lambda r: (r.priority, r.train)).train)
                slot = []
            slot.append(row)
        keep.append(min(slot, key=lambda r: (r.priority, r.train)).train)
    return table[table.train.isin(keep)].reset_index(drop=True)


def block_occupancy(table: pd.DataFrame) -> pd.DataFrame:
    """One row per train per block: when it enters and when it leaves."""
    rows = []
    for (train, direction), g in table.sort_values("seq").groupby(["train", "direction"]):
        g = g.to_dict("records")
        for here, there in zip(g, g[1:]):
            a, b = here["station"], there["station"]
            block = f"{a}-{b}" if direction == "DN" else f"{b}-{a}"
            rows.append({"train": train, "direction": direction, "block": block,
                         "enter": here["dep"], "leave": there["arr"]})
    return pd.DataFrame(rows)


def find_conflicts(table: pd.DataFrame) -> pd.DataFrame:
    """Every pair of trains the plan puts in one single-line block at the same time."""
    found = []
    for block, g in block_occupancy(table).groupby("block"):
        trains = g.to_dict("records")
        for i, x in enumerate(trains):
            for y in trains[i + 1:]:
                # The plan repeats daily, so also compare with yesterday and tomorrow.
                for shift in (-DAY, 0, DAY):
                    start = max(x["enter"], y["enter"] + shift)
                    end = min(x["leave"], y["leave"] + shift)
                    if start < end:
                        kind = "following" if x["direction"] == y["direction"] else "head-on"
                        found.append({"block": block, "train_1": x["train"], "train_2": y["train"],
                                      "kind": kind, "from": start % DAY, "overlap_min": end - start})
                        break
    return pd.DataFrame(found, columns=["block", "train_1", "train_2", "kind", "from", "overlap_min"])
