"""The monitor page adds up, keeps unknown apart from on time, and follows the simulated day."""
import time

from fastapi.testclient import TestClient

from railcopilot.web import now as live
from railcopilot.web.server import app

web = TestClient(app)


def test_the_simulated_day_adds_up():
    web.post("/api/start", json={"area": "MDU", "day": 5, "weather": "rain", "start": 900})
    web.post("/api/settings", json={"ask": "never"})
    r = web.get("/api/monitor/day").json()
    assert r["good"] + r["late"] + r["very"] == r["known"] == r["total"] > 100
    for part in ("states", "kinds"):
        assert sum(g["trains"] for g in r[part]) == r["total"] and sum(g["very"] for g in r[part]) == r["very"]
    late = [a for a in r["alerts"] if a["type"] == "late"]
    assert len(late) == min(60, r["very"]) and all(a["late"] >= 30 for a in late)
    assert [a["rank"] for a in r["alerts"]] == sorted((a["rank"] for a in r["alerts"]), reverse=True)
    t, some, bad, n = r["history"][-1]
    assert (t, some, bad, n) == (r["minute"], r["late"] + r["very"], r["very"], r["total"])
    assert len(r["history"]) >= 18 and 0 <= r["ended_ok"] <= r["ended"]


def test_a_waiting_choice_is_first_and_can_be_accepted():
    r = web.post("/api/start", json={"area": "MDU", "day": 3, "start": 420}).json()
    web.post("/api/settings", json={"ask": "every"})
    for _ in range(40):
        r = web.post("/api/advance", json={"to": r["t"] + 5}).json()
        if r["decision"]:
            break
    m = web.get("/api/monitor/day").json()
    assert m["waiting"] and m["alerts"][0]["type"] == "choice"
    assert web.post("/api/decide", json={"choice": m["alerts"][0]["choice"]}).status_code == 200
    web.post("/api/settings", json={"ask": "never"})
    assert not web.get("/api/monitor/day").json()["waiting"]


def test_right_now_never_calls_an_unknown_train_on_time():
    live.known.clear(); live._shots.clear()
    r = web.get("/api/monitor/now").json()
    assert r["total"] > 0 and r["known"] == r["good"] == 0 and r["alerts"] == [] and all(s["mean"] is None for s in r["states"])
    sim, _ = live.shot()
    on = [t.service["key"] for k, t in enumerate(sim.day.trains) if sim.status[k] == live.RUN and sim.pos[k] > 1][:2]
    today = live.day_key(live.clock()[2])
    for k, late in zip(on, (45, 2)):
        live.known[(k[0], k[1], today + k[2] // 1440)] = {"late": late, "cancelled": False, "platform": "", "at": "MAS", "when": time.time()}
    r = web.get("/api/monitor/now").json()
    live.known.clear(); live._shots.clear()
    assert (r["known"], r["good"], r["very"], len(r["alerts"])) == (2, 1, 1, 1)


def test_pages_and_unknown_source():
    assert "Network monitor" in web.get("/monitor").text and web.get("/api/monitor/other").status_code == 404
