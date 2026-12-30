"""Find out why real delays do or do not work. Uses at most ONE RailRadar request and never prints the key.

The answer is shown in the window and saved in data/live_check.txt.
"""
import json
import os
import platform
import re
import socket
import ssl
import sys
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from railcopilot.explain import load_env                       # noqa: E402
from railcopilot.web.feed import read_board                    # noqa: E402

lines = []


def say(text):
    print(text)
    lines.append(text)


def finish(text):
    say("\nRESULT: " + text)
    (ROOT / "data" / "live_check.txt").write_text("\n".join(lines), encoding="utf-8")
    sys.exit()


say(f"Checked {datetime.now():%d %b %Y %H:%M}, Python {platform.python_version()}, {platform.system()}")
load_env()
key = os.environ.get("RAIL_API_KEY", "").strip()
if not key:
    finish("No key. Open .env and paste your RailRadar key after RAIL_API_KEY=")
kind = re.match(r"[a-z]+_(?:[a-z]+_)?", key)
say(f"Key: {len(key)} characters, starts with '{kind[0] if kind else 'something other than rr_live_'}'")
if re.search(r"[\s\"'<>]", key):
    finish("The key contains a space, quote or bracket. Paste only the key itself.")
host = "api.railradar.in"
try:
    say(f"Address of {host}: found ({socket.gethostbyname(host)})")
except OSError as e:
    finish(f"This computer cannot find {host} ({e}). Check the internet connection, or a VPN or DNS filter.")
request = urllib.request.Request(f"https://{host}/v1/stations/MAS/live?hours=4&includeIntermediate=true",
                                 headers={"Authorization": f"Bearer {key}", "Accept": "application/json", "User-Agent": "rail-copilot student project"})
try:
    with urllib.request.urlopen(request, timeout=30) as reply:
        body = json.load(reply)
        say("Limits: " + (", ".join(f"{k}={v}" for k, v in reply.headers.items() if "limit" in k.lower()) or "none reported"))
except urllib.error.HTTPError as e:
    text = e.read()[:500].decode(errors="replace").replace(key, "KEY")
    say(f"Answer {e.code}: {text}")
    finish({401: "RailRadar does not accept this key. Make a new one on railradar.in and paste it into .env.",
            403: "RailRadar refuses this request. The key may be blocked, or the plan may not include station boards.",
            429: "Too many requests, or this month's requests are used up."}.get(e.code, f"RailRadar answered with error {e.code}."))
except ssl.SSLError as e:
    finish(f"The secure connection failed ({e}). An antivirus or network filter may be in the way.")
except (OSError, ValueError) as e:
    finish(f"RailRadar could not be reached: {type(e).__name__}: {str(e).replace(key, 'KEY')}")
data = body.get("data") if isinstance(body, dict) else None
trains = data.get("trains") if isinstance(data, dict) else None
say(f"Top fields: {sorted(body) if isinstance(body, dict) else type(body).__name__}; data fields: {sorted(data) if isinstance(data, dict) else type(data).__name__}")
if not trains:
    finish("The key works, but the answer lists no trains in the place the app expects.")
rows = read_board(body)
say(f"Trains listed at Chennai Central: {len(trains)}. With a live report the app can use: {len(rows)}")
say("First entry, to compare field names: " + json.dumps(trains[0])[:1500])
finish("Real delays work." if rows else "The key works, but the app could not read any delay from the answer.")
