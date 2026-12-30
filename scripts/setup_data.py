"""Get the timetable copies and build both railways (five states, and Tamil Nadu alone). Run once after cloning.

The timetable data has no confirmed open licence, so it is not stored in this repository.
This script fetches it from the public projects that publish it, at one fixed version each.
"""
import runpy
import sys
from pathlib import Path
from urllib.request import urlretrieve

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
GRID = "https://raw.githubusercontent.com/134shubhamyadav/railgrid-india/9db5000ce5b71f363344e0bf630a61680cdc813d/data/processed"
FILES = {
    "railgrid_stations.json": f"{GRID}/stations.json",
    "railgrid_trains.json.gz": f"{GRID}/trains.json.gz",
    "railgrid_routes.json.gz": f"{GRID}/routes.json.gz",
    "gtfs.zip": "https://raw.githubusercontent.com/Neo2308/indianrailways-gtfs/b340b7048e99c18330ad333e8210d61161ac7a43/gtfs/gtfs.zip",
    "states.geojson": "https://raw.githubusercontent.com/datameet/maps/b3fbbde595310b397a55d718e0958ce249a4fa1f/docs/data/geojson/states.geojson",
}

if __name__ == "__main__":
    RAW.mkdir(parents=True, exist_ok=True)
    for name, url in FILES.items():
        target = RAW / name
        if target.exists():
            print("already here:", name)
            continue
        print("downloading:", name)
        part = target.with_name(name + ".part")
        try:
            urlretrieve(url, part)
        except OSError as error:
            sys.exit(f"Could not download {name}: {error}. Check your internet connection and run this again.")
        part.replace(target)
    for region in ("south", "tamilnadu"):
        for script in ("build_network.py", "build_land.py"):
            print("running:", script, region)
            sys.argv = [script, "--region", region]
            runpy.run_path(str(ROOT / "scripts" / script), run_name="__main__")
    print("Ready. Start the control room with:  python -m railcopilot.web")
