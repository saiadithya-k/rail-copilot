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
