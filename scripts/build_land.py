"""Shapes for the map background: the chosen states and their neighbours, simplified.
Boundaries: DataMeet India community (CC BY 4.0). For illustration only."""
import argparse
import json
from pathlib import Path

from shapely.geometry import box, shape
from shapely.ops import unary_union

from railcopilot.net.region import REGIONS

ap = argparse.ArgumentParser()
ap.add_argument("--region", choices=REGIONS, default="south")
region = REGIONS[ap.parse_args().region]
ROOT = Path(__file__).resolve().parents[1]
fs = json.loads((ROOT / "data/raw/states.geojson").read_text(encoding="utf-8"))["features"]
view = box(*region.view)
state, near = [], []
for f in fs:
    g = shape(f["geometry"]).buffer(0).intersection(view)
    if not g.is_empty:
        (state if any(x in str(f["properties"]) for x in region.states if x != "Puducherry" or region.key == "south") else near).append(g)


def rings(g, tol):
    g = g.simplify(tol)
    return [[[round(x, 3), round(y, 3)] for x, y in p.exterior.coords] for p in getattr(g, "geoms", [g]) if p.area > 0.0015]


land = {"state": rings(unary_union(state), 0.004), "near": [r for g in near for r in rings(g, 0.012)]}
(ROOT / f"data/{region.key}/land.json").write_text(json.dumps(land))
print({k: (len(v), sum(map(len, v))) for k, v in land.items()})
