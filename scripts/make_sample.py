"""Build the sample railway for the public demo: real towns, INVENTED trains.

The real timetable copies have no confirmed licence, so the public website does not use them.
Town positions below are approximate and typed by hand. Stops between towns, track counts,
train numbers, times and running days are all made up. Same seed, same railway.

    python scripts/make_sample.py
"""
import csv
import gzip
import json
import os
import random
import shutil
import sys
from math import asin, ceil, cos, radians, sin, sqrt
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "sample"
TOWNS = {  # code: name, longitude, latitude
    "MAS": ("Chennai Central", 80.275, 13.082), "MS": ("Chennai Egmore", 80.261, 13.073), "TBM": ("Tambaram", 80.118, 12.925),
    "CGL": ("Chengalpattu", 79.980, 12.690), "VM": ("Villupuram", 79.500, 11.940), "AJJ": ("Arakkonam", 79.670, 13.080),
    "KPD": ("Katpadi", 79.138, 12.970), "JTJ": ("Jolarpettai", 78.573, 12.560), "SA": ("Salem", 78.115, 11.670),
    "ED": ("Erode", 77.727, 11.330), "TUP": ("Tiruppur", 77.340, 11.110), "CBE": ("Coimbatore", 76.967, 10.997),
    "KRR": ("Karur", 78.080, 10.960), "TPJ": ("Tiruchchirappalli", 78.686, 10.794), "DG": ("Dindigul", 77.980, 10.360),
    "MDU": ("Madurai", 78.112, 9.920), "VPT": ("Virudhunagar", 77.957, 9.585), "MEJ": ("Vanchi Maniyachchi", 77.900, 8.870),
    "TN": ("Thoothukudi", 78.140, 8.800), "TEN": ("Tirunelveli", 77.710, 8.730), "NCJ": ("Nagercoil", 77.440, 8.175),
    "TJ": ("Thanjavur", 79.138, 10.780), "KMU": ("Kumbakonam", 79.390, 10.955), "MV": ("Mayiladuthurai", 79.650, 11.100),
    "CDM": ("Chidambaram", 79.695, 11.395), "CUPJ": ("Cuddalore Port", 79.760, 11.715), "TVR": ("Tiruvarur", 79.635, 10.770),
    "NGT": ("Nagapattinam", 79.845, 10.765), "VRI": ("Vriddhachalam", 79.330, 11.530), "PDKT": ("Pudukkottai", 78.810, 10.385),
    "KKDI": ("Karaikkudi", 78.780, 10.070), "MNM": ("Manamadurai", 78.470, 9.690), "RMD": ("Ramanathapuram", 78.835, 9.365),
    "PDY": ("Puducherry", 79.828, 11.925), "TNM": ("Tiruvannamalai", 79.070, 12.235),
}
MORE = {
    "Kerala": """TVC Thiruvananthapuram 76.950 8.487; QLN Kollam 76.595 8.886; KYJ Kayamkulam 76.505 9.175; KTYM Kottayam 76.530 9.595; ALLP Alappuzha 76.322 9.485;
        ERS Ernakulam 76.290 9.970; TCR Thrissur 76.208 10.515; SRR Shoranur 76.272 10.760; PGT Palakkad 76.640 10.800; CLT Kozhikode 75.780 11.247; CAN Kannur 75.370 11.870; KGQ Kasaragod 74.985 12.490""",
    "Karnataka": """SBC Bengaluru 77.570 12.978; MYS Mysuru 76.645 12.316; TK Tumakuru 77.100 13.340; ASK Arsikere 76.255 13.313; HAS Hassan 76.100 13.005; SMET Shivamogga 75.570 13.930;
        DVG Davanagere 75.920 14.465; UBL Hubballi 75.148 15.350; BGM Belagavi 74.510 15.850; GDG Gadag 75.630 15.420; HPT Hosapete 76.390 15.270; BAY Ballari 76.920 15.145; BJP Vijayapura 75.730 16.830;
        KLBG Kalaburagi 76.825 17.315; WADI Wadi 76.985 17.050; RC Raichur 77.345 16.195; BIDR Bidar 77.530 17.910; MAQ Mangaluru 74.850 12.865; UD Udupi 74.770 13.350; KAWR Karwar 74.190 14.830""",
    "Andhra Pradesh": """GDR Gudur 79.850 14.145; NLR Nellore 79.985 14.455; OGL Ongole 80.050 15.500; TEL Tenali 80.640 16.240; BZA Vijayawada 80.620 16.518; GNT Guntur 80.440 16.300;
        RU Renigunta 79.505 13.645; TPTY Tirupati 79.420 13.628; HX Kadapa 78.820 14.475; GTL Guntakal 77.370 15.170; ATP Anantapur 77.600 14.685; DMM Dharmavaram 77.710 14.420; NDL Nandyal 78.480 15.485;
        KRNT Kurnool 78.040 15.820; EE Eluru 81.100 16.710; RJY Rajahmundry 81.775 16.985; CCT Kakinada 82.235 16.950; VSKP Visakhapatnam 83.280 17.720; VZM Vizianagaram 83.410 18.115;
        CHE Srikakulam 83.900 18.400; PSA Palasa 84.420 18.770; MTM Machilipatnam 81.130 16.180""",
    "Telangana": """SC Secunderabad 78.500 17.434; HYB Hyderabad 78.468 17.392; KZJ Kazipet 79.520 17.975; WL Warangal 79.600 17.970; KMT Khammam 80.140 17.250; PDPL Peddapalli 79.385 18.615;
        MBNR Mahbubnagar 77.985 16.745; NZB Nizamabad 78.100 18.670; KRMR Karimnagar 79.130 18.440; NLDA Nalgonda 79.270 17.050""",
}
STATE = {c: "Puducherry" if c == "PDY" else "Tamil Nadu" for c in TOWNS}
for state, text in MORE.items():
    for item in text.split(";"):
        code, name, x, y = item.split()
        TOWNS[code], STATE[code] = (name, float(x), float(y)), state
LINES = [  # towns in order, tracks
    # Tamil Nadu
    ("MAS AJJ", 4), ("AJJ KPD JTJ SA ED TUP CBE", 2), ("MS TBM CGL", 4), ("CGL VM VRI TPJ DG MDU VPT MEJ TEN", 2),
    ("AJJ CGL", 1), ("KPD TNM VM", 1), ("VM PDY", 1), ("VM CUPJ CDM MV KMU TJ TPJ", 1), ("TJ TVR NGT", 1), ("MV TVR", 1),
    ("ED KRR TPJ", 1), ("KRR DG", 1), ("SA VRI", 1), ("TPJ PDKT KKDI MNM VPT", 1), ("MDU MNM RMD", 1), ("MEJ TN", 1), ("TEN NCJ", 1),
    ("MAS MS", 2), ("SA KRR", 1),
    # Kerala
    ("CBE PGT SRR TCR ERS KTYM KYJ QLN TVC", 2), ("ERS ALLP KYJ", 1), ("TVC NCJ", 1), ("SRR CLT CAN KGQ MAQ", 2), ("QLN TEN", 1),
    # Karnataka
    ("JTJ SBC", 2), ("SBC MYS", 2), ("SBC TK ASK DVG UBL BGM", 2), ("MYS HAS ASK", 1), ("HAS MAQ", 1), ("ASK SMET", 1), ("UBL GDG HPT BAY GTL", 2),
    ("GDG BJP", 1), ("MAQ UD KAWR", 1), ("SA SBC", 1), ("BJP KLBG", 1),
    # Andhra Pradesh
    ("MAS GDR NLR OGL TEL BZA EE RJY VSKP VZM CHE PSA", 2), ("TEL GNT BZA", 2), ("RJY CCT", 1), ("BZA MTM", 1), ("GDR RU TPTY", 2), ("AJJ RU HX GTL", 2),
    ("KPD TPTY", 1), ("GTL ATP DMM SBC", 2), ("GNT NDL GTL", 1),
    # Telangana
    ("BZA KMT WL KZJ SC HYB", 2), ("KZJ PDPL", 2), ("PDPL KRMR NZB SC", 1), ("SC MBNR KRNT GTL", 1), ("GNT NLDA SC", 1), ("GTL RC WADI KLBG", 2), ("WADI SC", 2), ("KLBG BIDR SC", 1),
]
TRUNK = ["MAS CBE", "MAS TEN", "MS MDU", "MS TPJ", "MS NCJ", "MS TN", "MS RMD", "MS TJ", "CBE NCJ", "CBE NGT", "CBE MDU", "MAS SBC", "MAS TVC", "MAS MAQ", "MAS SC", "MAS BZA", "MAS VSKP",
         "MAS TPTY", "MAS UBL", "SBC SC", "SBC TVC", "SBC MAQ", "SBC UBL", "SBC BGM", "SBC BZA", "SBC TPTY", "SBC MDU", "SBC CBE", "MYS MAS", "MYS SC", "MYS TPJ", "SBC BJP", "SBC KLBG", "SBC KAWR",
         "TVC MAQ", "TVC SC", "ERS SBC", "ERS PSA", "TVC MDU", "CLT CBE", "SC VSKP", "SC BZA", "SC TPTY", "SC GNT", "HYB CCT", "SC MTM", "SC NZB", "SC UBL", "SC KLBG", "PDPL BZA", "PSA BZA", "VSKP TPTY",
         "GTL BZA", "HYB MAS", "TPTY RMD", "BGM SC", "UBL MAQ", "VSKP SBC"]
LOCAL = ["TPJ TJ", "TJ NGT", "TPJ KKDI", "MDU RMD", "TEN NCJ", "TEN TN", "VM PDY", "VM KPD", "SA VRI", "ED TPJ", "MDU DG", "VM MV", "ED CBE", "AJJ KPD", "CGL VM", "VPT KKDI", "JTJ SA",
         "TVC QLN", "QLN KTYM", "KYJ ALLP", "ALLP ERS", "ERS TCR", "SRR PGT", "SRR CLT", "CLT CAN", "CAN MAQ", "TVC NCJ", "QLN TEN", "PGT CBE",
         "SBC MYS", "SBC TK", "TK ASK", "ASK DVG", "DVG UBL", "UBL BGM", "MYS HAS", "SMET ASK", "UBL GDG", "HPT GTL", "GDG BJP", "MAQ UD", "SBC JTJ", "DMM SBC",
         "GDR MAS", "NLR OGL", "OGL BZA", "BZA GNT", "BZA RJY", "RJY VSKP", "VSKP PSA", "RJY CCT", "BZA MTM", "RU HX", "HX GTL", "GTL ATP", "GNT NDL", "TPTY KPD", "GDR TPTY",
         "SC KZJ", "KZJ KMT", "KMT BZA", "KZJ PDPL", "PDPL NZB", "NZB SC", "SC MBNR", "MBNR GTL", "NLDA SC", "GTL WADI", "WADI SC", "SC BIDR"]
SUBURB = ["MAS AJJ", "MS CGL", "MS TBM"]


def km(p, q):
    a, b, c, d = map(radians, (*p, *q))
    return 1.08 * 12742 * asin(sqrt(sin((d - b) / 2) ** 2 + cos(b) * cos(d) * sin((c - a) / 2) ** 2))      # tracks bend a little


def network(rng):
    stations = [{"code": c, "name": n, "lon": x, "lat": y, "inside": True, "state": STATE[c], "halt": False}
                for c, (n, x, y) in TOWNS.items()]
    at, links, n = {c: (x, y) for c, (_, x, y) in TOWNS.items()}, [], 0
    for line, tracks in LINES:
        towns = line.split()
        for a, b in zip(towns, towns[1:]):
            (x, y), (u, v) = at[a], at[b]
            total = km((x, y), (u, v))
            parts, last = max(1, round(total / (6 if tracks == 4 else 9))), a
            bend, wide = rng.uniform(-.04, .04) * min(1, total / 80), ((u - x) ** 2 + (v - y) ** 2) ** .5 or 1
            for i in range(1, parts + 1):
                if i == parts:
                    here = b
                else:
                    n, f = n + 1, i / parts
                    here, off = f"Z{n:03d}", bend * 4 * f * (1 - f)
                    at[here] = (round(x + (u - x) * f - (v - y) / wide * off, 5), round(y + (v - y) * f + (u - x) / wide * off, 5))
                    stations.append({"code": here, "name": f"{TOWNS[a][0]} to {TOWNS[b][0]} stop {i}", "lon": at[here][0], "lat": at[here][1],
                                     "inside": True, "state": STATE[a if f < .5 else b], "halt": False})
                long = round(km(at[last], at[here]), 1)
                links.append({"a": last, "b": here, "km": long, "tracks": tracks, "min_run": max(1, ceil(long / 110 * 60))})
                last = here
    return {"stations": stations, "links": links, "outline": []}


def timetable(rng, w, slowness):
    services, number = [], 100

    def add(pair, kind, cls, start, stop_at, days=range(7)):
        nonlocal number
        number += 1
        a, b = pair
        route, t, path = w.route(w.code[a], w.code[b]), start, []
        for i, s in enumerate(route):
            code, end = w.stations[s]["code"], i in (0, len(route) - 1)
            if i:
                t += ceil(w.link[route[i - 1], s][1] * slowness[cls] * 1.12) + (len(w.next[s]) >= 3)
            stop = not end and stop_at(code)
            wait = 0 if not stop else 1 if cls == 4 else 4
            path.append([code, t, t + wait, bool(end or stop)])
            t += wait + (2 if stop else 0)
        services.append({"id": f"S{number}", "part": 1, "name": "SAMPLE", "kind": kind, "cls": cls, "scope": f"within {w_place}", "from": w.name[route[0]],
                         "to": w.name[route[-1]], "a": a, "b": b, "days": list(days), "also": [], "source": "Invented for the demo", "path": path})

    town = lambda c: c in TOWNS
    big = set("KPD JTJ SA ED TPJ DG MDU VM VPT TJ TEN CBE PGT SRR ERS KYJ QLN TCR CLT CAN SBC ASK UBL DVG GTL RC WADI RU GDR NLR OGL BZA GNT RJY VSKP KZJ SC".split())
    for pair in TRUNK:
        for a, b in (pair.split(), pair.split()[::-1]):
            for n in range(2):
                fast = rng.random() < .55
                add((a, b), "Superfast" if fast else "Mail and express", 2 if fast else 3, rng.randrange(1440), lambda c, f=fast: c in big if f else town(c),
                    range(7) if n < 1 or rng.random() < .5 else sorted(rng.sample(range(7), 4)))
    for pair in ("MAS CBE", "MS TEN", "MAS MYS", "SBC UBL", "TVC KGQ", "SC VSKP", "SC TPTY", "SBC SC", "MAS BZA"):
        for a, b, start in ((*pair.split(), 350 + 25 * len(services) % 90), (*pair.split()[::-1], 860 + 17 * len(services) % 120)):
            add((a, b), "Premium day train", 1, start, lambda c: c in big, range(6))
    for pair in LOCAL:
        for a, b in (pair.split(), pair.split()[::-1]):
            for n in range(2):
                add((a, b), "Passenger and MEMU", 4, 300 + 480 * n + rng.randrange(420), lambda c: True)
    for pair in SUBURB:
        for a, b in (pair.split(), pair.split()[::-1]):
            for start in range(270 + rng.randrange(20), 1380, 45):
                add((a, b), "Suburban", 4, start + rng.randrange(8), lambda c: True)
    return services


def write(services):
    raw = json.dumps(services, separators=(",", ":")).encode()
    (OUT / "trains.json.gz").write_bytes(gzip.compress(raw, 9, mtime=0))


if __name__ == "__main__":
    os.environ["RAIL_REGION"] = "sample"
    rng = random.Random(2026)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "network.json").write_text(json.dumps(network(rng), separators=(",", ":")), encoding="utf-8")
    write([])
    shutil.copy(ROOT / "data/south/land.json", OUT / "land.json")
    sys.path.insert(0, str(ROOT / "src"))
    from railcopilot.net.region import REGION
    from railcopilot.net.world import world
    from railcopilot.scenario import SLOWNESS
    w, w_place = world(), REGION.place
    services = timetable(rng, w, SLOWNESS)
    write(services)
    with open(OUT / "every_train.csv", "w", newline="", encoding="utf-8") as f:
        out = csv.writer(f)
        out.writerow("number,name,kind,from,to,days,status,note,source,from_code,to_code".split(","))
        for s in services:
            days = "Daily" if len(s["days"]) == 7 else " ".join("Mon Tue Wed Thu Fri Sat Sun".split()[d] for d in s["days"])
            out.writerow([s["id"], s["name"], s["kind"], s["from"], s["to"], days, "included", "", s["source"], s["a"], s["b"]])
    print(len(w.stations), "stations,", round(sum(l["km"] for l in w.links)), "km,", len(services), "invented trains")
