import pytest
import json
from pathlib import Path
from fastapi.testclient import TestClient

from railcopilot.web.names import BOARD, CITIES, SOUTH_CITIES, CITIES, title
from railcopilot.web.server import app

web = TestClient(app)


def test_page_and_map_load():
    assert "Control room" in web.get("/").text
    w = web.get("/api/world").json()
    assert len(w["stations"]) > 550 and len(w["cities"]) == len(CITIES)


def test_every_board_name_is_a_real_station():
    south = json.loads((Path(__file__).parents[1] / "data" / "south" / "network.json").read_text())
    codes = {s["code"] for s in south["stations"]}
    assert not [c for c in [*BOARD, *CITIES, *SOUTH_CITIES] if c not in codes]


def test_a_day_runs_and_asks():
    r = web.post("/api/start", json={"area": "MDU", "day": 3, "weather": "rain", "start": 420}).json()
    assert r["t"] >= 420 and r["trains"] and r["area"] == "MDU"
    web.post("/api/settings", json={"ask": "every"})
    for _ in range(40):
        r = web.post("/api/advance", json={"to": r["t"] + 5}).json()
        if r["decision"]:
            break
    d = r["decision"]
    assert d and len(d["options"]) >= 2 and d["text"]
    assert web.post("/api/decide", json={"choice": 99}).status_code == 422
    assert web.post("/api/decide", json={"choice": d["choice"]}).status_code == 200


def test_what_if_leaves_the_day_alone():
    before = web.get("/api/day").json()["trains"]
    r = web.post("/api/whatif", json={"weather": "cyclone"}).json()
    assert r["after"] >= r["before"]
    assert web.get("/api/day").json()["trains"] == before


def test_station_train_chart_and_register():
    assert web.get("/api/station/MDU").json()["rows"]
    assert web.get("/api/station/NOPE").status_code == 404
    assert web.get("/api/live/0").json()["stops"]
    assert web.get("/api/chart?a=MDU&b=DG").json()["lines"]
    assert len(web.get("/api/register").json()) > 2700


@pytest.mark.parametrize("raw,kind,want", [
    ("Chennai Egmore Madurai Jn PANDIAN EXPRESS", "Superfast", "Pandian Express"),
    ("MS NCJ VB EXP", "Vande Bharat", "Chennai Egmore to Nagercoil Vande Bharat")])
def test_names_are_readable(raw, kind, want):
    assert title(raw, kind, "MS", "NCJ" if "NCJ" in raw else "MDU", "", "") == want


def test_app_starts_without_the_heavy_libraries():
    """Windows can block their DLLs, so the control room must never import them."""
    import subprocess
    import sys
    code = ("import sys\n"
            "for name in ('torch', 'sklearn', 'scipy', 'pandas', 'matplotlib', 'shapely', 'ortools'): sys.modules[name] = None\n"
            "from railcopilot.web import server\n"
            "server.agent(); server.book(); server.Room()")
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
