"""The points card, the tuned rule, track failures and the guided demo."""
import json

import pytest
from fastapi.testclient import TestClient

import railcopilot.net.world as W
from railcopilot.net.baselines import IndexRule
from railcopilot.net.card import PointsCard
from railcopilot.net.sim import NetSim, audit, run_day
from railcopilot.web.server import app


@pytest.fixture(scope="module")
def failed_day():
    normal = W.ASSUME.closures
    W.ASSUME.closures = 60
    try:
        return W.make_day(9001)
    finally:
        W.ASSUME.closures = normal


@pytest.mark.parametrize("policy", [PointsCard(), IndexRule()])
def test_failed_tracks_stay_empty_and_every_train_arrives(failed_day, policy):
    assert len(failed_day.closed) == 60
    assert audit(run_day(failed_day, policy)) == []


def test_the_audit_notices_a_train_on_a_closed_track(failed_day):
    sim = run_day(failed_day, PointsCard())
    k, r, here, ahead, enter, leave = sim.log[len(sim.log) // 2]
    sim.day.closed[r] = (enter, enter + 1)
    try:
        assert any("closed track" in p for p in audit(sim))
    finally:
        sim.day.closed.clear()


def test_a_forecast_does_not_know_future_failures(failed_day):
    day = W.make_day(9001)
    object.__setattr__(day, "closed", {5: (0, 2000), 6: (1300, 1400)})
    sim = NetSim(day)
    d = sim.next_decision(600)
    while sim.t < 600 and d is not None:
        sim.apply(d, 0)
        d = sim.next_decision()
    assert set(sim.local_copy(d.res, 60).closed) == {5}


def test_points_by_hand():
    """A person must be able to work the card out: check one train against the written rules."""
    sim = NetSim(W.make_day(9002))
    d = sim.next_decision()
    k = d.options[0]
    t, late = sim.day.trains[k], sim.signed(k)
    parts = PointsCard().points(sim, k)
    assert parts[0] == 2 * max(-15, min(15, late))
    i = sim.pos[k] + (sim.status[k] == sim.RUN)
    assert parts[2] == pytest.approx(120 * t.weight / (sim.run_time(k, i, sim.t) + 2 * max(0, sim.ready[k] - sim.t) + 4))


def test_guided_demo_and_health():
    web = TestClient(app)
    assert web.get("/story").status_code == 200
    j = web.get("/api/story").json()
    s = j["story"]
    assert s["cost"][s["new"]] < s["cost"][s["old"]] and 0 < s["agent_right"] <= s["disagreements"]
    assert max(range(2), key=lambda i: sum(s["trains"][i]["points"])) == s["new"]
    assert sum(r["us"] for r in j["results"]["rows"]) == 1
    h = web.get("/api/health").json()
    assert h["status"] == "ok" and len(h["model"]) == 12 and "key" not in json.dumps(h)


def test_model_files_match_the_register():
    import hashlib
    from pathlib import Path
    folder = Path(__file__).resolve().parents[1] / "models"
    listed = json.loads((folder / "MODELS.json").read_text())
    assert "south_agent.npz" in listed
    for name, about in listed.items():
        assert hashlib.sha256((folder / name).read_bytes()).hexdigest() == about["sha256"], name


@pytest.mark.parametrize("path, name", [("/", "Simulator"), ("/live", "Live map"), ("/monitor", "Monitor"), ("/agents", "Agents"), ("/story", "Demo")])
def test_every_page_has_the_same_bar_and_says_what_is_real(path, name):
    page = TestClient(app).get(path).text
    assert page.count('id="topbar"') == 1 and page.count("aria-current=page") == 1
    assert f'aria-current=page>{name}</a>' in page
    assert "Study tool" in page or "invented trains" in page
