"""Build the network with EVERY train that touches the chosen states.

    python scripts/build_network.py --region south        five states (default)
    python scripts/build_network.py --region tamilnadu    Tamil Nadu only

Two community copies of the railway timetable are joined:
  A. RailGrid India snapshot (December 2026), all stops and running days
  B. Indian Railways GTFS by P. Radha Krishna (August 2026), taken from NTES
A train is included if it starts, ends, stops or only passes through these states. The result comes with an audit file that names every train and says what
happened to it, so nothing disappears silently.
"""
import argparse
import csv
import gzip
import io
import json
import zipfile
from collections import Counter, defaultdict
from math import asin, ceil, cos, radians, sin, sqrt
from pathlib import Path

import networkx as nx
from shapely.geometry import Point, box, shape
from shapely.ops import unary_union
from shapely.prepared import prep

from railcopilot.net.region import REGIONS

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
DAY = 1440
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

# Number of tracks, from the routes table of the Southern Railway zone article (read Dec 2026).
# Anything not listed is taken as single line.
FOUR = [("MAS", "KOTR"), ("KOTR", "PVM"), ("PVM", "ABU"), ("ABU", "AJJ"), ("MS", "TBM"),
        ("TBM", "CGL"),      # three lines; the middle one works both ways, so we allow two trains each way
        # Railway Ministry project list (PIB 2227509): Beach-Attipattu 4th line, Beach-Egmore 4th line.
        ("MSB", "RPM"), ("RPM", "WST"), ("WST", "KOK"), ("KOK", "AIP"), ("MSB", "MSF"), ("MSF", "MPK"), ("MPK", "MS"),
        ("BBQ", "MASS")]
TWO = [("AJJ", "KPD"), ("KPD", "JTJ"), ("MAS", "GPD"), ("GPD", "AKM"), ("AJJ", "TRT"), ("JTJ", "SA"), ("SA", "ED"), ("ED", "IGU"),
       ("IGU", "SHI"), ("SHI", "PLMD"), ("PLMD", "CBF"), ("CBF", "CBE"), ("CBE", "PTJ"), ("PTJ", "WRA"), ("CGL", "VM"), ("VM", "VRI"), ("VRI", "ALU"), ("ALU", "TPJ"), ("TPJ", "DG"),
       ("DG", "MDU"), ("MDU", "VPT"), ("VPT", "MEJ"), ("MEJ", "TN"), ("MEJ", "TEN"), ("TPJ", "TJ"), ("TEN", "NCJ"),
       ("NCJ", "CAPE"), ("NCJ", "NJT"), ("SA", "MTDM"), ("KOK", "BBQ"),
       # Not in that table, added from general knowledge: Bengaluru main line and Chennai MRTS.
       ("JTJ", "PU"), ("MSB", "MPKT"), ("MPKT", "VLCY"), ("VLCY", "STMM")]
# Not a real track: trains that skip stops jump from Irugur to Coimbatore; the line goes by Coimbatore North.
NOT_REAL = [("IGU", "CBE")]
# Gooty Fort stands next to Gooty, but skipping trains made it look 44 km from its neighbour.
SOUTH_NOT_REAL, SOUTH_REAL = [("TU", "GYF")], [("GY", "GYF")]

# The other four states. Sources (read Dec 2026): section tables of the Secunderabad, Hyderabad, Guntakal,
# Vijayawada, Waltair, Guntur and Southern Railway pages, and commissioning reports for Gadag-Hotgi (Mar 2026),
# Yelahanka-Penukonda (2022), Arsikere-Tumakuru (2022), Penukonda-Dharmavaram (Feb 2026), Nandyal-Gazulapalli (Nov 2026).
# "Double & Triple" is taken as double. Lines still being doubled, or not confirmed, are taken as single.
SOUTH_FOUR = [("BZA", "MTMI")]
SOUTH_TWO = [
    # Kerala
    ("WRA", "PGT"), ("PGT", "SRR"), ("SRR", "CLT"), ("CLT", "CAN"), ("CAN", "MAJN"), ("MAJN", "MAQ"), ("SRR", "TCR"), ("TCR", "ERN"),
    ("ERN", "ERS"), ("ERS", "KTYM"), ("KTYM", "CNGR"), ("CNGR", "KYJ"), ("KYJ", "QLN"), ("QLN", "TVC"), ("AMPA", "KYJ"),
    # Karnataka
    ("JTJ", "BWT"), ("BWT", "KJM"), ("KJM", "SBC"), ("SBC", "KGI"), ("KGI", "MYS"), ("SBC", "YPR"), ("YPR", "TK"), ("TK", "ASK"), ("ASK", "RRB"),
    ("RRB", "JRU"), ("JRU", "DVG"), ("DVG", "HVR"), ("HVR", "UBL"), ("UBL", "DWR"), ("DWR", "LD"), ("UBL", "GDG"), ("GDG", "HPT"),
    ("HPT", "BAY"), ("BAY", "GTL"), ("GDG", "BJP"), ("BJP", "TVL"), ("YPR", "YNK"), ("YNK", "HUP"), ("HUP", "PKD"), ("PKD", "DMM"),
    # Telangana and the Mumbai line
    ("WADI", "RC"), ("RC", "GTL"), ("KLBG", "WADI"), ("KLBG", "DUD"), ("WADI", "VKB"), ("VKB", "SC"), ("SC", "KZJ"), ("KZJ", "MKDI"), ("KZJ", "KMT"), ("KMT", "MTMI"),
    ("KCG", "MBNR"),
    ("SC", "BMT"), ("BMT", "HYB"), ("SC", "STPD"), ("STPD", "KCG"), ("BMT", "FNB"), ("FNB", "HFZ"), ("STPD", "MJF"), ("MJF", "BMO"), ("BMO", "MED"),
    # Andhra Pradesh
    ("AKM", "GDR"), ("GTL", "GY"), ("GY", "HX"), ("HX", "RU"), ("RU", "AJJ"), ("GTL", "DMM"), ("GY", "DMM"), ("GTL", "DHNE"), ("DHNE", "NDL"), ("NDL", "GZL"),
    ("DMT", "NLPD"), ("NLPD", "GNT"), ("GNT", "BZA"), ("GNT", "TEL"), ("BZA", "TEL"), ("TEL", "OGL"), ("OGL", "NLR"), ("NLR", "GDR"), ("GDR", "RU"), ("RU", "TPTY"),
    ("BZA", "EE"), ("EE", "RJY"), ("RJY", "SLO"), ("SLO", "DVD"), ("DVD", "VSKP"), ("VSKP", "VZM"), ("VZM", "CHE"), ("CHE", "PSA"), ("PSA", "IPM"),
    ("BZA", "GDV"), ("GDV", "BVRT"), ("BVRT", "NDD"), ("BVRT", "NS"), ("GDV", "MTM"), ("SLO", "CCT")]


def km(p, q):
    a, b, c, d = map(radians, (*p, *q))
    return 12742 * asin(sqrt(sin((d - b) / 2) ** 2 + cos(b) * cos(d) * sin((c - a) / 2) ** 2))


def minutes(text):
    if not text:
        return None
    h, m = text.split(":")[:2]
    return int(h) * 60 + int(m)


def kind_of(name, label, train_type=""):
    """(what to call it, priority class). 1 = most important ... 5 = goods."""
    text = f" {name} {label} {train_type} ".upper().replace("VANDEBHARAT", "VANDE BHARAT")
    has = lambda *words: any(w in text for w in words)
    if has("VANDE BHARAT", " VB EXP", " VB "):
        return "Vande Bharat", 1
    if has("RAJDHANI", "SHATABDI", "DURONTO", "DURANTO", "TEJAS") and not has("JAN SHATABDI", "JANSHATABDI"):
        return "Rajdhani, Shatabdi, Duronto, Tejas", 1
    if has("PARCEL", "CARGO", "PCET", "MILK"):
        return "Parcel", 5
    if has("HILL TRAIN", "UAM", "NMR"):
        return "Nilgiri mountain railway", 4
    if has("AMRIT BHARAT"):
        return "Amrit Bharat", 2
    if has("MEMU", "DEMU", "DMU", "PASSENGER", " PASS ", "ORDINARY") and not has("EXPRESS SPL", "EXP SPL"):
        return "Passenger and MEMU", 4
    if has("EMU", "MMTS", "SUBURBAN", "SUB URBAN", "LOCAL"):
        return "Suburban", 4
    if has("SPECIAL", " SPL", "ON DEMAND", "TOURIST"):
        return "Special", 3
    if has("SUPER FAST", "SUPERFAST", "HUMSAFAR", "GARIB RATH", "JAN SHATABDI", "SAMPARK", " SF ", "DOUBLE DECKER"):
        return "Superfast", 2
    return "Mail and express", 3


def load_sources():
    """Return station positions, names, and trains = {number: details with absolute stop times}."""
    read = lambda n: json.load(gzip.open(RAW / n, "rt", encoding="utf-8"))
    where, name, halt = {}, {}, set()
    for s in json.loads((RAW / "railgrid_stations.json").read_text(encoding="utf-8")):
        name[s["station_code"]] = s["station_name"]
        if s["longitude"]:
            where[s["station_code"]] = (s["longitude"], s["latitude"])
        if s["station_type"] == "HALT":
            halt.add(s["station_code"])
    info, routes, trains, stopped = {t["train_number"]: t for t in read("railgrid_trains.json.gz")}, read("railgrid_routes.json.gz"), {}, {}
    for number, t in info.items():
        stops = []
        for r in routes.get(number, []):
            arr, dep = minutes(r["arr"]), minutes(r["dep"])
            if arr is None and dep is None:
                continue
            base, base2 = (r["day"] or 0) * DAY, (r["dep_day"] if r["dep_day"] is not None else r["day"] or 0) * DAY
            stops.append([r["code"], None if arr is None else arr + base, None if dep is None else dep + base2])
        row = {"id": number, "name": t["train_name"], "label": t["source_classification"] or "", "tt": t["train_type"] or "",
               "days": [DAYS.index(d) for d in t["operating_days"]], "stops": stops, "source": "RailGrid Dec 2026",
               "from": t["origin_name"], "to": t["destination_name"], "a": t["origin_code"], "b": t["destination_code"]}
        (trains if t["train_status"] == "ACTIVE" else stopped)[number] = row
    z = zipfile.ZipFile(RAW / "gtfs.zip")
    table = lambda n: csv.DictReader(io.TextIOWrapper(z.open(n), encoding="utf-8-sig"))
    for r in table("stops.txt"):
        name.setdefault(r["stop_id"], r["stop_name"])
        if r["stop_lat"] and r["stop_id"] not in where:
            where[r["stop_id"]] = (float(r["stop_lon"]), float(r["stop_lat"]))
    label = {r["route_id"]: r["route_long_name"] for r in table("routes.txt")}
    trips = {r["trip_id"]: r for r in table("trips.txt")}
    short = [d[:3] for d in DAYS]
    cal = lambda service: [short.index(d) for d in service.split("_")[0].split("-")]    # "Mon-Sun_2026..." = these days
    extra = defaultdict(list)
    for r in table("stop_times.txt"):
        if r["trip_id"][:5] not in trains:
            extra[r["trip_id"]].append(r)
    for trip, rs in extra.items():
        rs.sort(key=lambda r: int(r["stop_sequence"]))
        number = trip[:5]
        stops = [[r["stop_id"], minutes(r["arrival_time"]), minutes(r["departure_time"])] for r in rs]
        trains[number] = {"id": number, "name": label[trips[trip]["route_id"]], "label": "", "tt": "", "stops": stops,
                          "days": cal(trips[trip]["service_id"]), "source": "NTES copy Aug 2026",
                          "from": name.get(stops[0][0], ""), "to": name.get(stops[-1][0], ""), "a": stops[0][0], "b": stops[-1][0]}
        stopped.pop(number, None)
    return where, name, halt, trains, stopped


def clean(stops, where):
    """Fix small time errors, drop stops with no position or an impossible position."""
    out, clock, wrong_days = [], None, 0
    for code, arr, dep in stops:
        arr, dep = dep if arr is None else arr, arr if dep is None else dep
        arr, dep = arr - wrong_days, dep - wrong_days
        if code not in where or (out and out[-1][0] == code):
            continue
        while clock is not None and arr < clock:        # a little back = an error, a lot = midnight
            arr = clock if clock - arr < 180 else arr + DAY
        if clock is not None and arr - clock >= DAY and km(where[out[-1][0]], where[code]) < 1500:
            wrong_days += DAY                           # the source added a day too many at midnight
            arr, dep = arr - DAY, dep - DAY
        while dep < arr:
            dep = arr if arr - dep < 180 else dep + DAY
        clock = dep
        out.append([code, arr, dep])
    speed = lambda x, y: km(where[x[0]], where[y[0]]) / max(1, y[1] - x[2] + 1) * 60
    i = 1
    while i < len(out) - 1:
        a, b, c = out[i - 1:i + 2]
        far = km(where[a[0]], where[b[0]]) > 25 and km(where[b[0]], where[c[0]]) > 25
        if far and speed(a, b) > 170 and speed(b, c) > 170 and speed(a, c) < 150:
            out.pop(i)
        else:
            i += 1
    return out


def main(region):
    out_dir = ROOT / "data" / region.key
    four, two = (FOUR, TWO) if region.key == "tamilnadu" else (FOUR + SOUTH_FOUR, TWO + SOUTH_TWO)
    where, name, halt, trains, stopped = load_sources()
    borders = {next(iter(f["properties"].values())): shape(f["geometry"]).buffer(0)
               for f in json.loads((RAW / "states.geojson").read_text(encoding="utf-8"))["features"]
               if any(x in str(f["properties"]) for x in region.states)}
    land = unary_union(list(borders.values()))
    if region.key == "tamilnadu":
        land = land.intersection(box(76.2, 8, 80.5, 13.7))      # not the parts of Puducherry in other states
    inside = prep(land.buffer(0.01))
    core = {c for c, p in where.items() if inside.contains(Point(p))}
    audit = {}
    note = lambda t, status, why="": audit.__setitem__(t["id"], (t, status, why))

    # 1. A graph of all India, from neighbouring stops of every train.
    g = nx.Graph()
    for t in trains.values():
        t["stops"] = clean(t["stops"], where)
        for x, y in zip(t["stops"], t["stops"][1:]):
            g.add_edge(x[0], y[0], km=max(0.1, km(where[x[0]], where[y[0]])))
    for a, b, d in sorted(g.edges(data=True), key=lambda e: -e[2]["km"]):
        g.remove_edge(a, b)                             # keep a link only if no other way is nearly as short
        # Short links are real unless another way is almost equal. Long ones (express jumps) must
        # be the only sensible way, because stations are rarely more than 35 km apart.
        limit = d["km"] * 1.12 + 1.0 if d["km"] < 20 else d["km"] * 1.5 + 5 if d["km"] < 35 else d["km"] * 2.2 + 40
        found = nx.single_source_dijkstra_path_length(g, a, cutoff=limit, weight="km").get(b)
        if found is None:
            g.add_edge(a, b, **d)

    g.remove_edges_from(NOT_REAL)
    if region.key == "south":
        g.remove_edges_from(SOUTH_NOT_REAL)
        for a, b in SOUTH_REAL:
            g.add_edge(a, b, km=max(0.1, km(where[a], where[b])))

    # 2. Put every train on the graph and keep the part in the state, plus one station beyond the border.
    memo = {}

    def way(a, b):
        if (a, b) not in memo:
            try:
                memo[a, b] = nx.bidirectional_dijkstra(g, a, b, weight="km")
            except nx.NetworkXNoPath:
                memo[a, b] = (0, [a, b])
        return memo[a, b]

    pieces = []
    for t in trains.values():
        if len(t["stops"]) < 2:
            if any(s[0] in core for s in t["stops"]):
                note(t, "not used", "fewer than two usable stops in the source")
            continue
        stops = t["stops"]
        for x, y in zip(stops, stops[1:]):              # impossible speed in the source: allow a real running time
            length = way(x[0], y[0])[0]
            if length > 8 and length / max(1, y[1] - x[2]) * 60 > 135:
                stay = y[2] - y[1]
                y[1] = x[2] + ceil(length / 80 * 60)
                y[2] = max(y[2], y[1] + min(stay, 5))
                t["repaired"] = True
            elif y[1] < x[2]:                           # an earlier repair pushed this train later
                y[1] = x[2] + max(1, ceil(length / 80 * 60))
                y[2] = max(y[2], y[1])
        full = [stops[0] + [True]]
        for (a, _, dep), (b, arr, dep2) in zip(stops, stops[1:]):
            total, path = way(a, b)
            gone = 0
            for x, y in zip(path, path[1:-1]):
                gone += g[x][y]["km"]
                m = round(dep + (arr - dep) * gone / max(total, 0.1))
                full.append([y, m, m, False])           # passes without stopping: estimated time
            full.append([b, arr, dep2, True])
        t["stops_in_state"] = sum(s[0] in core for s in stops)
        i = 0
        while i < len(full):
            if full[i][0] not in core:
                i += 1
                continue
            j = i
            while j + 1 < len(full) and full[j + 1][0] in core:
                j += 1
            part = full[max(0, i - 1): j + 2]
            length = sum(km(where[a[0]], where[b[0]]) for a, b in zip(part, part[1:]))
            if len(part) >= 2:
                # A stop of more than 90 minutes: the train is parked in a yard, off the running lines.
                cuts = [0, *[n for n in range(1, len(part) - 1) if part[n][2] - part[n][1] > 90], len(part) - 1]
                for x, y in zip(cuts, cuts[1:]):
                    leg = [list(q) for q in part[x:y + 1]]
                    leg[0][1], leg[-1][2] = leg[0][2], leg[-1][1]
                    pieces.append((t, leg, length))
            i = j + 1
    touched = defaultdict(list)
    for t, part, length in pieces:
        touched[t["id"]].append((part, length))
    pieces = []
    for number, parts in touched.items():
        t = trains[number]
        if t["stops_in_state"] == 0 and sum(l for _, l in parts) < 15:
            continue                                    # only brushes the border on our estimated path
        for n, (part, length) in enumerate(parts):
            pieces.append((t, part, n))

    # 3. Trains that run joined together (or are listed under two numbers) make ONE movement.
    pieces.sort(key=lambda p: (kind_of(p[0]["name"], p[0]["label"], p[0]["tt"])[1], p[0]["id"][0] == "0", -len(p[0]["days"]), p[0]["id"]))
    kept, by_link = [], defaultdict(list)
    for t, part, n in pieces:
        shift = part[0][2] // DAY
        path = [[c, a - shift * DAY, d - shift * DAY, stop] for c, a, d, stop in part]
        days = {(d + shift) % 7 for d in t["days"]}
        links = [((a[0], b[0]), a[2]) for a, b in zip(path, path[1:])]
        twins = Counter()
        for link, when in links:
            for other, w in by_link[link]:
                gap = abs(when - w) % DAY
                twins[other] += min(gap, DAY - gap) <= 2
        for other, same in twins.most_common(3):
            mate = kept[other]
            if same >= 0.8 * len(links) and days <= set(mate["days"]):
                mate["also"].append(t["id"])
                if n == 0:
                    note(t, "included, joined", f"runs together with {mate['id']} in the state")
                break
        else:
            kind, cls = kind_of(t["name"], t["label"], t["tt"])
            starts, ends = t["a"] in core, t["b"] in core
            scope = (f"within {region.place}" if starts and ends else f"from {region.place}" if starts else
                     f"to {region.place}" if ends else "passes through")
            for link, when in links:
                by_link[link].append((len(kept), when))
            kept.append({"id": t["id"], "part": n, "name": t["name"], "kind": kind, "cls": cls, "scope": scope,
                         "from": t["from"], "to": t["to"], "a": t["a"], "b": t["b"], "days": sorted(days), "also": [], "source": t["source"], "path": path})
            note(t, "included", "times corrected, the source had an impossible speed" if t.get("repaired") else
                 "" if t["stops_in_state"] else "passes through without stopping")
    for t in stopped.values():
        if any(s[0] in core for s in t["stops"]):
            note(t, "not used", "listed as withdrawn or renumbered in 2026")

    # 4. The network that these trains use.
    used = nx.Graph()
    for t in kept:
        for a, b in zip(t["path"], t["path"][1:]):
            used.add_edge(a[0], b[0], km=km(where[a[0]], where[b[0]]), tracks=1)
    for pairs, n in ((two, 2), (four, 4)):
        for a, b in pairs:
            if a not in used or b not in used:
                print("route end not in the data:", a, b)
                continue
            path = nx.shortest_path(used, a, b, weight="km")
            detour = nx.path_weight(used, path, "km") / km(where[a], where[b])
            if detour > 1.35:
                print("check route", a, b, round(detour, 2), path)
            for x, y in zip(path, path[1:]):
                used[x][y]["tracks"] = max(n, used[x][y]["tracks"])
    for a, b, d in used.edges(data=True):               # a border link continues like the line behind it
        if (a in core) != (b in core):
            home = a if a in core else b
            d["tracks"] = max([d["tracks"], *(e["tracks"] for x, y, e in used.edges(home, data=True) if x in core and y in core and used.degree(home) == 2)])

    fastest, hill = {}, set()
    for t in kept:
        for a, b in zip(t["path"], t["path"][1:]):
            e = frozenset((a[0], b[0]))
            fastest[e] = min(fastest.get(e, 999), max(1, b[1] - a[2]))
            if t["kind"].startswith("Nilgiri"):
                hill.add(e)
    links = []
    for a, b, d in used.edges(data=True):
        e = frozenset((a, b))
        quick, slow = ceil(d["km"] / 130 * 60), ceil(d["km"] / 70 * 60)
        links.append({"a": a, "b": b, "km": round(d["km"], 1), "tracks": d["tracks"],
                      "min_run": fastest[e] if e in hill else max(quick, min(fastest[e], slow), 1)})
    division = {s["station_code"]: s.get("railway_division_name") for s in json.loads((RAW / "railgrid_stations.json").read_text(encoding="utf-8"))}
    stations = [{"code": c, "name": " ".join(name[c].replace("JN", "Jn").split()).title(), "lon": where[c][0], "lat": where[c][1],
                 "inside": c in core, "division": division.get(c), "state": min(borders, key=lambda n: borders[n].distance(Point(where[c]))) if c in core else "", "halt": c in halt or " HALT" in name[c].upper()} for c in sorted(used)]
    out_dir.mkdir(parents=True, exist_ok=True)
    shapes = [p for p in getattr(land.simplify(0.012), "geoms", [land]) if p.area > 0.02]
    (out_dir / "network.json").write_text(json.dumps({"stations": stations, "links": links, "outline": [
        [[round(x, 3), round(y, 3)] for x, y in p.exterior.coords] for p in shapes]}))
    with gzip.open(out_dir / "trains.json.gz", "wt", encoding="utf-8") as f:
        json.dump(sorted(kept, key=lambda t: (t["id"], t["part"])), f)
    with open(out_dir / "every_train.csv", "w", newline="", encoding="utf-8") as f:
        out = csv.writer(f)
        out.writerow(["number", "name", "kind", "from", "to", "days", "status", "note", "source", "from_code", "to_code"])
        for number in sorted(audit):
            t, status, why = audit[number]
            out.writerow([number, t["name"], kind_of(t["name"], t["label"], t["tt"])[0], t["from"], t["to"],
                          " ".join(DAYS[d][:3] for d in t["days"]), status, why, t["source"], t["a"], t["b"]])

    size = Counter()
    for l in links:
        size[l["tracks"]] += l["km"]
    print("stations", len(stations), "inside", sum(s["inside"] for s in stations), "links", len(links), "km by tracks", {k: round(v) for k, v in size.items()})
    print("audit", Counter(s for _, s, _ in audit.values()), Counter(w.split(" with ")[0] for _, _, w in audit.values()))
    print("movements", len(kept), "per day", [sum(d in t["days"] for t in kept) for d in range(7)])
    print("kinds", Counter(t["kind"] for t in kept)); print("scope", Counter(t["scope"] for t in kept))
    print("parts", nx.number_connected_components(used), [len(c) for c in nx.connected_components(used)][:6], "junctions", sum(used.degree(c) > 2 for c in used))
    print("long links", sorted(((l["km"], l["a"], l["b"]) for l in links), reverse=True)[:30])
    print("no stop", [(t["id"], t["name"]) for t, s, w in audit.values() if "without stopping" in w][:40])
    print("core stations unused", sorted(core - set(used))[:60])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--region", choices=REGIONS, default="south")
    main(REGIONS[ap.parse_args().region])
