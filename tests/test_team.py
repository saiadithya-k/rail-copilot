"""The master and the zone agents. They need the five-state railway, so each check runs in a process of its own."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not (ROOT / "data/south/trains.json.gz").exists() or not (ROOT / "models/south_team.npz").exists(), reason="needs the five-state data and the trained team")
HEAD = """
import numpy as np
from collections import Counter
from railcopilot.net.zones import *
from railcopilot.net.team import *
from railcopilot.net.sim import NetSim, audit, play, run_day
from railcopilot.net.world import make_day, world
z, w = zone_of(), world()
"""
WEB = """
from fastapi.testclient import TestClient
from railcopilot.web import agents as A, now as live, server as S
c = TestClient(S.app)
live.clock = lambda: (600, 2, __import__("datetime").datetime(2026, 12, 30, 10, 0))
def patrol():
    for _ in range(400):
        r = c.get("/api/team").json()
        if r["patrol"] == 100:
            return r
"""
CHECKS = {
"zones are the official ones": """
for code, zone in dict(MAS="SR", MAQ="SR", SBC="SWR", UBL="SWR", SC="SCR", RC="SCR", BZA="SCOR", GTL="SCOR", VSKP="SCOR", TPTY="SCOR").items():
    assert ZONES[z[w.code[code]]].key == zone, code
assert 10 <= len(borders()) <= 20
""",
"a zone agent cannot see over its border": """
sim, seen = NetSim(make_day(2)), 0
while seen < 40:
    d = sim.next_decision()
    zone, x, facts = look(sim, d)
    for row, k in zip(x, d.options):
        t, i = sim.day.trains[k], place(sim, k)
        if z[t.path[i + 1]] != zone:
            seen += 1
            assert not row[list(AHEAD)].any()
            assert facts is not None                      # the master always joins at a border
    sim.apply(d, 0)
""",
"the master stays out of local choices": """
team, alone, sim, n = Team(), Team(use_master=False), NetSim(make_day(3)), Counter()
while n["all"] < 4000 and (d := sim.next_decision()) is not None:
    a, b = team(sim, d), alone(sim, d)
    n["all"] += 1; n["master"] += team.why["master"]
    assert team.why["master"] or a == b
    sim.apply(d, a)
assert 0 < n["master"] < n["all"] / 4
""",
"a full day is safe": """
sim = run_day(make_day(1, "rain", "heavy"), Team())
assert audit(sim) == [] and all(x is not None for x in sim.exit)
""",
"the page plans, explains and obeys": WEB + """
r = patrol()
assert r["practice"] and r["plan"] and sum(x["trains"] for x in r["zones"]) == len(r["trains"]) > 200
assert r["count"]["master"] > 0
for a in r["plan"]:
    assert 600 <= a["at"] <= 660 and ZONES[a["zone"]].title and len(a["options"]) >= 2
assert all(a["unsure"] == (a["options"][a["choice"]]["extra"] >= A.ASK_HUMAN) for a in r["plan"])
a = max(r["plan"], key=lambda a: max(o["extra"] for o in a["options"]))
other = next(o["train"] for i, o in enumerate(a["options"]) if i != a["choice"])
assert c.post("/api/team/order", json={"key": a["key"], "train": other}).status_code == 200
b = next(x for x in patrol()["plan"] if x["key"] == a["key"])
assert b["ordered"] and not b["unsure"] and b["options"][b["choice"]]["train"] == other
assert c.post("/api/team/order", json={"key": a["key"], "train": "nonsense"}).status_code == 422
""",
"questions are shared out over the month": WEB + """
import os, tempfile, pathlib
from railcopilot.web import feed as F
F.USAGE = pathlib.Path(tempfile.mkdtemp()) / "u.json"
os.environ["RAIL_API_KEY"] = "rr_live_test"
asked = []
def board(code):
    asked.append(code); live.feed._count({}); live.feed.answers[code] = (__import__("time").time(), []); return []
live.feed.board = board
r = c.post("/api/team/mode", json={"watch": True}).json()
assert r["watch"] and not r["practice"] and len(asked) == 1            # one question, then a pause
for _ in range(5): c.get("/api/team")
assert len(asked) == 1
for _ in range(400):
    A.desk.last_asked = 0; live.feed.answers.clear()
    A.desk.automatic()
assert 1 < len(asked) <= 260 and not A.desk.watch                      # two days left in December: at most half of the month's rest today
""",
"without a key the team says so": WEB + """
live.feed.__class__.key = property(lambda self: "")
assert c.post("/api/team/mode", json={"watch": True}).status_code == 409
assert c.post("/api/team/mode", json={"ask": True}).status_code == 409
""",
}


@pytest.mark.parametrize("name", CHECKS)
def test_team(name):
    run = subprocess.run([sys.executable, "-W", "ignore", "-c", HEAD + CHECKS[name]], cwd=ROOT, env={**os.environ, "RAIL_REGION": "south", "RAIL_API_KEY": "paste"}, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr[-1500:]
