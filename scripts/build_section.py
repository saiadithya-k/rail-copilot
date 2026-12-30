"""Raw timetable -> clean section, daily trains, conflict list."""
import json
from math import asin, ceil, cos, radians, sin, sqrt
from pathlib import Path

from railcopilot.section import Block, Section, Station
from railcopilot.timetable import block_occupancy, extract, find_conflicts, pick_daily_trains

ROOT = Path(__file__).resolve().parents[1]
RAW, OUT = ROOT / "data" / "raw", ROOT / "data" / "processed"

ROUTE = ["ORAI", "BHUA", "AIT", "PRN", "ERC", "MOTH", "NDK", "CGN", "PIC", "GRM", "JHS"]

# ASSUMED: the public data has no track layouts. Lines = main line + loop lines.
LINES = {"ORAI": 4, "AIT": 3, "MOTH": 3, "CGN": 3, "JHS": 8}
DEFAULT_LINES = 2

# ASSUMED speed limit. Timetable minutes are rounded, so on short blocks the fastest
# train can look quicker than it really is. This limit stops that.
MAX_SPEED_KMPH = 100


def distance_km(p, q):
    """Straight-line distance between two (lon, lat) points on the Earth."""
    lon1, lat1, lon2, lat2 = map(radians, (*p, *q))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371 * asin(sqrt(h))


def read(name):
    return json.loads((RAW / name).read_text(encoding="utf-8"))


def main():
    places = {f["properties"]["code"]: f for f in read("stations.json")["features"]}
    types = {f["properties"]["number"]: f["properties"]["type"] for f in read("trains.json")["features"]}
    table = extract(read("schedules.json"), types, ROUTE)

    # Fastest scheduled run over each block, by any train, in either direction.
    occ = block_occupancy(table)
    fastest = (occ.leave - occ.enter).groupby(occ.block).min()

    stations, blocks, km = [], [], 0.0
    for i, code in enumerate(ROUTE):
        point = places[code]["geometry"]["coordinates"]
        if i:
            prev = ROUTE[i - 1]
            step = distance_km(places[prev]["geometry"]["coordinates"], point)
            km += step
            limit = ceil(step / MAX_SPEED_KMPH * 60)
            run = max(int(fastest[f"{prev}-{code}"]), limit)
            blocks.append(Block(prev, code, round(step, 1), run))
        stations.append(Station(code, places[code]["properties"]["name"], point[1], point[0],
                                round(km, 1), LINES.get(code, DEFAULT_LINES)))
    section = Section("Orai-Jhansi (historic single line)", tuple(stations), tuple(blocks))

    daily = pick_daily_trains(table)
    conflicts = find_conflicts(daily)

    OUT.mkdir(parents=True, exist_ok=True)
    section.save(OUT / "section.json")
    table.to_csv(OUT / "timetable_all.csv", index=False)
    daily.to_csv(OUT / "timetable_daily.csv", index=False)
    conflicts.to_csv(OUT / "conflicts.csv", index=False)
    print(f"stations {len(stations)}, length {km:.1f} km")
    print(f"trains in data {table.train.nunique()}, daily slots kept {daily.train.nunique()}")
    print(f"conflicts in the raw daily plan: {len(conflicts)} {conflicts.kind.value_counts().to_dict()}")


if __name__ == "__main__":
    main()
