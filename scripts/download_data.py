"""Download the public timetable (about 100 MB). Optional: clean files are included."""
from pathlib import Path
from urllib.request import urlretrieve

# Pinned to one exact version so everyone gets the same data. Licence: CC0.
COMMIT = "e0c538a1e41ae5eace454d2818902e1065608e16"
BASE = f"https://raw.githubusercontent.com/datameet/railways/{COMMIT}"
RAW = Path(__file__).resolve().parents[1] / "data" / "raw"

if __name__ == "__main__":
    RAW.mkdir(parents=True, exist_ok=True)
    for name in ("stations.json", "trains.json", "schedules.json"):
        target = RAW / name
        if target.exists():
            print(f"already here: {name}")
            continue
        print(f"downloading {name} ...")
        partial = target.with_suffix(".part")
        urlretrieve(f"{BASE}/{name}", partial)
        partial.replace(target)   # only keep complete files
    print("done")
