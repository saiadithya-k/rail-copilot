"""The live page: real clock, honest labels, and a feed that never overspends."""
import json
from pathlib import Path
from email.message import Message
from io import BytesIO

import pytest
from fastapi.testclient import TestClient

from railcopilot.net.live import key, runs, snapshot
from railcopilot.net.policies import RULE
from railcopilot.net.sim import RUN, WAIT
from railcopilot.net.world import world
from railcopilot.web import now as live
from railcopilot.web.feed import Feed, FeedError, minute, read_board
from railcopilot.web.server import app

ROOT = Path(__file__).resolve().parents[1]

web = TestClient(app)


def board(*rows):
    return {"success": True, "data": {"trains": [
        {"train": {"number": n}, "stop": {"arrival": t, "departure": t, "platform": "3"}, "live": {"type": kind, "delayMinutes": late}}
        for n, t, kind, late in rows]}}


class Reply(BytesIO):
    def __init__(self, body, left="400"):
        super().__init__(json.dumps(body).encode())
        self.headers = Message()
        self.headers["X-RateLimit-Remaining-Month"] = left


@pytest.fixture
def feed(monkeypatch, tmp_path):
    monkeypatch.setattr("railcopilot.web.feed.USAGE", tmp_path / "usage.json")
    monkeypatch.setenv("RAIL_API_KEY", "rg_not_a_real_key")
    f = Feed()
    f.asked = []
    monkeypatch.setattr(f, "open", lambda request, timeout: (f.asked.append(request), Reply(f.body))[1])
    f.body = board()
    monkeypatch.setattr(live, "feed", f)
    live.known.clear(); live._shots.clear()
    yield f
    live.known.clear(); live._shots.clear()


@pytest.mark.parametrize("now, weekday", [(3, 0), (615, 2), (1130, 4), (1437, 6)])
def test_the_railway_right_now_can_be_played_forward_safely(now, weekday):
    sim = snapshot(now, weekday)
    on_line = [k for k, s in enumerate(sim.status) if s in (WAIT, RUN)]
    assert len(on_line) > 60
    assert all(b <= c for b, c in zip(sim.busy, sim.capacity))
    before = len(sim.log)
    while (d := sim.next_decision(now + 60)) is not None:
        sim.apply(d, RULE(sim, d))
    assert len(sim.log) > before and all(b <= c for b, c in zip(sim.busy, sim.capacity))


def test_a_real_delay_moves_only_that_train():
    now, weekday = 615, 2
    base = snapshot(now, weekday)
    k = next(k for k, s in enumerate(base.status) if s == RUN and base.pos[k] > 12)
    name = base.day.trains[k].service["key"]
    late = snapshot(now, weekday, {name: 25})
    place = lambda sim, n: next((sim.status[i], sim.pos[i]) for i, t in enumerate(sim.day.trains) if t.service["key"] == n)
    assert place(late, name)[1] < place(base, name)[1]
    same = sum(place(late, t.service["key"]) == place(base, t.service["key"]) for t in base.day.trains)
    assert same >= len(base.day.trains) - 3
    gone = snapshot(now, weekday, cancelled=frozenset([name]))
    assert all(t.service["key"] != name for t in gone.day.trains)


def test_trains_without_a_live_report_are_not_given_one():
    rows = read_board(board(("1", "10:00", "scheduled", None), ("2", "10:05", "upcoming", 12), ("3", "10:10", "upcoming", None),
                            ("4", "10:15", "cancelled", None), ("5", "", "upcoming", 3), ("6", "10:20", "at-station", -4)))
    assert [(r["number"], r["late"], r["cancelled"]) for r in rows] == [("2", 12, False), ("4", 0, True), ("6", 0, False)]
    assert read_board({}) == read_board({"data": None}) == []
    assert minute("2026-12-30T04:35:00Z") == 605 and minute("18:05") == 1085 and minute(None) is None


def test_answers_are_reused_and_requests_are_counted(feed):
    feed.board("SA"); feed.board("SA")
    assert len(feed.asked) == 1 and feed.usage()["used"] == 1 and feed.left() == 395
    assert feed.asked[0].full_url.startswith("https://api.railradar.in/v1/stations/SA/live")


def test_it_stops_before_the_limit(feed, monkeypatch):
    monkeypatch.setenv("RAIL_API_LIMIT", "5")
    with pytest.raises(FeedError, match="used up"):
        feed.board("SA")
    assert not feed.asked


def test_the_key_never_reaches_the_browser(feed):
    feed.body = board()
    for r in (web.get("/api/now"), web.post("/api/now/refresh/SA"), web.get("/live"), web.get("/api/now/board/SA")):
        assert r.status_code == 200 and "rg_not_a_real_key" not in r.text


def test_real_delays_reach_the_right_train(feed, monkeypatch):
    from datetime import datetime
    from railcopilot.web.feed import IST
    fixed = datetime(2026, 12, 30, 10, 15, tzinfo=IST)
    monkeypatch.setattr(live, "clock", lambda: (615, 2, fixed))
    due = [(t, s, dep + s) for t, s in runs(2, 615) for c, _, dep, stop in t["path"] if c == "SA" and stop and 620 < dep + s < 700 and not t["also"]]
    t, shift, when = due[0]
    feed.body = board((t["id"], f"{when // 60:02d}:{when % 60:02d}", "upcoming", 37), ("99999", "10:30", "upcoming", 5))
    r = web.post("/api/now/board/SA").json()
    assert (r["listed"], r["matched"]) == (2, 1)
    row = next(x for x in r["rows"] if x[1] == t["id"])
    assert row[5] == 37 and row[6] == 1
    others = [x for x in r["rows"] if x[1] != t["id"]]
    assert others and all(x[6] == 0 and x[5] == 0 for x in others)
    assert live.current()[key(t, shift)]["late"] == 37


def test_the_page_says_when_no_key_is_set(feed, monkeypatch):
    monkeypatch.setattr(Feed, "key", property(lambda self: ""))
    r = web.get("/api/now").json()
    assert r["has_key"] is False and r["real"] == 0 and all(x[-1] == 0 for x in r["trains"])
    assert web.post("/api/now/refresh/SA").status_code == 502


def test_the_next_hour(feed):
    r = web.get("/api/now/ahead/MAS").json()
    assert len(r["choices"]) <= 6
    for c in r["choices"]:
        assert r["minute"] <= c["at"] <= r["minute"] + 61 and len(c["options"]) >= 2
    assert web.get("/api/now/ahead/NOWHERE").status_code == 404 and world()


def test_real_answer_for_a_very_late_train():
    """The first real answer, 31 December 2026 at 00:56: a train due at 03:20 and expected at 09:10. The app once ignored it."""
    import os
    import subprocess
    import sys
    if not (ROOT / "data/south/trains.json.gz").exists():
        pytest.skip("needs the five-state data")
    code = '''
from datetime import datetime
from railcopilot.web import now as live, server as S
from railcopilot.web.feed import IST, read_board
from railcopilot.net.live import snapshot
rows = read_board({"data": {"trains": [{"train": {"number": "12839"}, "stop": {"arrival": "03:20", "departure": None, "platform": "5"},
    "live": {"type": "upcoming", "startDate": "2026-12-29", "expectedArrivalTime": "2026-12-31T09:10:00+05:30", "delayMinutes": 350}}]}})
for minute in (56, 500):                                    # five hours after its booked end it is still on the line
    live.known.clear()
    live.clock = lambda: (minute, 3, datetime(2026, 12, 31, minute // 60, minute % 60, tzinfo=IST))
    assert live.match("MAS", rows) == 1
    (k, r), = live.current().items()
    assert k[0] == "12839" and r["late"] == 350
    sim = snapshot(minute, 3, {k: 350})
    train, = [i for i, t in enumerate(sim.day.trains) if t.service["key"] == k]
    assert sim.status[train] != 3 and sim.exit[train] is None
    if minute == 500:
        assert S.world().stations[sim.day.trains[train].path[sim.pos[train]]]["lat"] < 14.2      # close to Chennai
'''
    run = subprocess.run([sys.executable, "-W", "ignore", "-c", code], cwd=ROOT, env={**os.environ, "RAIL_REGION": "south"}, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr[-1500:]
