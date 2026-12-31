"""The browser demo must answer exactly like the normal server, and the invented one must not carry the real timetable."""
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = """
import json, sys
{setup}
out = [ask("GET", "/api/day"), ask("GET", "/api/world")]
ask("POST", "/api/settings", body={{"ask": "every", "area": "TPJ"}})
for to in range(430, 700, 10):
    r = ask("POST", "/api/advance", body={{"to": to}})
    if json.loads(r[1])["decision"]:
        ask("POST", "/api/decide", body={{"choice": json.loads(r[1])["decision"]["choice"]}})
out += [r, ask("POST", "/api/whatif", body={{"weather": "rain"}}), ask("GET", "/api/chart", {{"a": "TPJ", "b": "DG"}}), ask("GET", "/api/station/MDU"),
        ask("GET", "/api/live/40"), ask("GET", "/api/live/99999"), ask("GET", "/api/register"), ask("GET", "/api/results"), ask("GET", "/api/monitor/day"),
        ask("GET", "/api/now/kinds"), ask("GET", "/api/now/find", {{"q": "salem"}}), ask("GET", "/api/now/ahead/VM"), ask("POST", "/api/decide", body={{}}),
        ask("POST", "/api/start", body={{"day": 5, "weather": "cyclone"}}), ask("GET", "/api/nothing")]
print(json.dumps([[s, json.loads(t) if s == 200 else None] for s, t in out]))
"""
SERVER = """
from fastapi.testclient import TestClient
from railcopilot.web.server import app
c = TestClient(app)
def ask(method, path, query=None, body=None):
    r = c.request(method, path, params=query, json=body)
    return r.status_code, r.text
"""
BROWSER = """
sys.path.insert(0, "web_demo")
import shim
from railcopilot.web.server import app
def ask(method, path, query=None, body=None):
    return shim.call(app, method, path, json.dumps(query or {}), json.dumps(body or {}))
"""


def answers(setup):
    run = subprocess.run([sys.executable, "-c", SCRIPT.format(setup=setup)], cwd=ROOT, env={**os.environ, "RAIL_REGION": "sample"}, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr[-1500:]
    return json.loads(run.stdout)


def test_same_answers_as_the_server():
    server, browser = answers(SERVER), answers(BROWSER)
    assert [s for s, _ in server] == [s for s, _ in browser]
    assert server == browser


def test_real_timetable_is_not_inside(tmp_path):
    subprocess.run([sys.executable, "scripts/build_web_demo.py", "--region", "sample", "--out", tmp_path / "site"], cwd=ROOT, check=True, capture_output=True)
    names = zipfile.ZipFile(next((tmp_path / "site").glob("*/app.zip"))).namelist()
    assert "data/sample/trains.json.gz" in names
    assert not [n for n in names if n.startswith(("data/south", "data/tamilnadu", "data/raw")) or ".env" in n]


def test_real_delays_on_the_website():
    """The visitor's key goes only to RailRadar, a wrong key gives a clear message, and the normal server refuses keys from pages."""
    script = """
import json, sys, types
from datetime import datetime, timedelta
sys.path.insert(0, "web_demo")
import shim
from railcopilot.web import feed, server
from railcopilot.web.server import app
from railcopilot.web import agents, now
from railcopilot.net.live import runs
from railcopilot.net.world import world
feed.USAGE = __import__("pathlib").Path(sys.argv[1]) / "usage.json"
ask = lambda m, p, b=None: shim.call(app, m, p, "", json.dumps(b or {}))
assert ask("POST", "/api/key", {"key": "rg_test_key_1"})[0] == 404          # a computer keeps its key in .env
server.ON_WEB = True
seen = []
class X:
    status, responseText = 200, ""
    @staticmethod
    def new(): return X()
    def open(self, method, url, wait): self.url = url
    def setRequestHeader(self, name, value): seen.append((self.url, name, value))
    def getResponseHeader(self, name): return "321"
    def send(self):
        if "bad" in seen[-1][2]: self.status = 401; return
        code = self.url.split("/stations/")[1].split("/")[0]
        minute, weekday, t = now.clock()
        rows = []
        for s, shift in runs(weekday, minute):
            for c, a, d, stop in s["path"]:
                if c == code and stop and minute <= d + shift <= minute + 200 and len(rows) < 20:
                    when = t.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(minutes=d + shift + 12)
                    rows.append({"train": {"number": s["id"]}, "stop": {"departure": f"{d % 1440 // 60:02}:{d % 60:02}"}, "live": {"type": "expected", "delayMinutes": 12, "expectedDepartureTime": when.isoformat()}})
        self.responseText = json.dumps({"data": {"trains": rows}})
sys.modules["js"] = types.SimpleNamespace(XMLHttpRequest=X)
now.feed.open = feed.browser_open
assert ask("POST", "/api/key", {"key": "x"})[0] == 422
assert json.loads(ask("POST", "/api/key", {"key": "rg_bad_key_1"})[1])["has_key"]
s, text = ask("POST", "/api/now/refresh/MAS")
assert s == 502 and "did not accept" in text
assert ask("POST", "/api/key", {"key": "rg_good_key_1", "left": 400})[0] == 200
s, text = ask("POST", "/api/now/refresh/MAS")
assert s == 200 and json.loads(text)["matched"] > 0, text
assert json.loads(ask("GET", "/api/now")[1])["left"] == 316
s, text = ask("POST", "/api/team/mode", {"ask": True})
assert s == 200 and json.loads(text)["practice"] is False
assert all(u.startswith("https://api.railradar.in/v1/stations/") and "key" not in u for u, _, _ in seen)
assert not json.loads(ask("POST", "/api/key", {"key": ""})[1])["has_key"]
"""
    import tempfile
    with tempfile.TemporaryDirectory() as folder:
        env = {k: v for k, v in os.environ.items() if not k.startswith("RAIL_API")}
        run = subprocess.run([sys.executable, "-c", script, folder], cwd=ROOT, env={**env, "RAIL_REGION": "south"}, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr[-1500:]
