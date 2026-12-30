"""The five-state railway. It runs in its own process because the region is chosen once, at the start."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not (ROOT / "data/south/trains.json.gz").exists(), reason="run scripts/setup_data.py first")

CODE = """
import csv, json
from railcopilot.net.policies import RULE, WEIGHTS, RLPolicy
from railcopilot.net.sim import audit, results, run_day
from railcopilot.net.world import DATA, make_day, world
w = world()
rows = list(csv.DictReader(open(DATA / "every_train.csv", encoding="utf-8")))
placed = {n for t in w.services for n in [t["id"], *t["also"]]}
sim = run_day(make_day(3, "cyclone", "heavy"), RLPolicy() if WEIGHTS.exists() else RULE)
print(json.dumps({"rows": len(rows), "lost": [r["number"] for r in rows if r["status"].startswith("included") and r["number"] not in placed],
    "problems": audit(sim), "unfinished": sum(x is None for x in sim.exit), "ids": sorted(placed),
    "tracks": {f'{l["a"]}-{l["b"]}': l["tracks"] for l in w.links}}))
"""


@pytest.fixture(scope="module")
def south():
    done = subprocess.run([sys.executable, "-c", CODE], capture_output=True, text=True, env={**os.environ, "RAIL_REGION": "south"})
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_no_train_is_lost(south):
    assert south["rows"] > 4500 and not south["lost"]


def test_well_known_trains_of_each_state_are_there(south):
    """Kerala Exp, Venad, Vande Bharats, Godavari, Charminar, Rani Chennamma, Matsyagandha, Pandian."""
    assert not {"12626", "16302", "20634", "20707", "12728", "12760", "16589", "12620", "12637"} - set(south["ids"])


def test_a_heavy_cyclone_day_is_safe(south):
    assert not south["problems"] and south["unfinished"] == 0


def test_tamil_nadu_trains_are_all_in_the_larger_network(south):
    import gzip
    with gzip.open(ROOT / "data/tamilnadu/trains.json.gz", "rt", encoding="utf-8") as f:
        ids = {n for t in json.load(f) for n in [t["id"], *t["also"]]}
    assert not ids - set(south["ids"])
