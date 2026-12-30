"""The public demo: invented trains, a private day for each visitor, no outside services.

The region is chosen when Python starts, so these checks run in a process of their own.
"""
import os
import subprocess
import sys

import pytest

CHECKS = {
"trains are invented": """
from railcopilot.net.world import world
assert all(t["source"] == "Invented for the demo" and t["id"][0] == "S" for t in world().services)
assert all(r[9] == "Invented for the demo" for r in one.get("/api/register").json())
""",
"visitors do not disturb each other": """
start = two.get("/api/day").json()["t"]
one.post("/api/settings", json={"ask": "never"})
assert one.post("/api/advance", json={"to": start + 60}).json()["t"] > start
one.post("/api/settings", json={"area": "MDU"})
d = two.get("/api/day").json()
assert d["t"] == start and d["area"] == "ED" and d["ask"] == "important"
""",
"old visitors make room for new ones": """
for _ in range(S.VISITORS + 3):
    assert TestClient(S.app).get("/api/day").status_code == 200
assert len(S.rooms) == S.VISITORS
""",
"keys are never used": """
os.environ["RAIL_API_KEY"] = "not-a-real-key"
n = one.get("/api/now").json()
assert not n["has_key"] and n["trains"]
""",
"every page says the trains are invented": """
for page in ("/", "/monitor", "/live", "/agents"):
    r = one.get(page)
    assert r.status_code == 200 and "Demo with invented trains" in r.text
assert one.get("/api/monitor/day").json()["total"] > 0
assert one.get("/api/results").json()["summary"]
""",
"a strange cookie gets a new day": """
r = TestClient(S.app).get("/api/day", headers={"cookie": "day=../../etc"})
assert "day=" in r.headers["set-cookie"] and "etc" not in r.headers["set-cookie"]
""",
}


@pytest.mark.parametrize("name", CHECKS)
def test_public(name):
    head = "import os\nfrom fastapi.testclient import TestClient\nfrom railcopilot.web import server as S\none, two = TestClient(S.app), TestClient(S.app)\n"
    run = subprocess.run([sys.executable, "-c", head + CHECKS[name]], env={**os.environ, "RAIL_REGION": "sample"}, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr[-1500:]
