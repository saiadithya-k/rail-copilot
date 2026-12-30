"""Real delays from RailRadar, an independent service (not Indian Railways).

One question about a big station returns every train due there in the next hours, so a few
questions cover hundreds of trains. The free plan allows 500 a month, so this file counts
them, remembers answers for ten minutes, and only asks when someone presses the button.
The key is read from the .env file and is never sent to the browser or written to a log.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ..explain import load_env
from ..net.region import REGION

IST = timezone(timedelta(hours=5, minutes=30))
USAGE = Path(__file__).resolve().parents[3] / "data" / "live_usage.json"
KEEP = 600            # seconds an answer stays good
RESERVE = 5           # requests never spent
PROBLEM = {401: "RailRadar did not accept the key. Check RAIL_API_KEY in the .env file.",
           403: "RailRadar refused this key. Check it on their website.",
           404: "RailRadar does not know this station.",
           429: "The RailRadar limit is reached. Wait a minute, or until next month if the monthly limit is used up."}


class FeedError(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):       # a redirect could carry the key to another website
        return None


class Feed:
    def __init__(self):
        self.answers: dict[str, tuple[float, list]] = {}
        self.open = urllib.request.build_opener(_NoRedirect).open

    @property
    def key(self) -> str:
        load_env()
        if REGION.sample:                  # invented trains have no real delays
            return ""
        value = os.environ.get("RAIL_API_KEY", "").strip()
        return "" if "paste" in value.lower() else value

    @property
    def limit(self) -> int:
        return int(os.environ.get("RAIL_API_LIMIT") or 500)

    def usage(self) -> dict:
        month = datetime.now(IST).strftime("%Y-%m")
        try:
            saved = json.loads(USAGE.read_text())
        except (OSError, ValueError):
            saved = {}
        return saved if saved.get("month") == month else {"month": month, "used": 0}

    def left(self) -> int:
        u = self.usage()
        return max(0, min(self.limit - u["used"], u.get("left", self.limit)) - RESERVE)

    def today(self) -> int:
        u = self.usage()
        return u.get("today", 0) if u.get("day") == datetime.now(IST).day else 0

    def _count(self, headers) -> None:
        u = self.usage()
        u["today"], u["day"] = self.today() + 1, datetime.now(IST).day
        u["used"] += 1
        told = headers.get("X-RateLimit-Remaining-Month") if headers else None
        u["left"] = int(told) if told and told.isdigit() else max(0, u.get("left", self.limit) - 1)
        USAGE.write_text(json.dumps(u))

    def fresh(self, code: str) -> bool:
        return code in self.answers and time.time() - self.answers[code][0] < KEEP

    def board(self, code: str) -> list[dict]:
        """Trains at one station with their real delay. Uses one request unless the answer is still fresh."""
        if self.fresh(code):
            return self.answers[code][1]
        if not self.key:
            raise FeedError("No RailRadar key is set.")
        if self.left() <= 0:
            raise FeedError("This month's RailRadar requests are used up.")
        if not re.fullmatch(r"[A-Z0-9]{1,10}", code):
            raise FeedError("Unknown station code.")
        base = os.environ.get("RAIL_API_URL") or "https://api.railradar.in/v1"
        request = urllib.request.Request(f"{base.rstrip('/')}/stations/{code}/live?hours=4&includeIntermediate=true",
                                         headers={"Authorization": f"Bearer {self.key}", "Accept": "application/json",
                                                  "User-Agent": "rail-copilot student project"})
        try:
            with self.open(request, timeout=20) as reply:
                self._count(reply.headers)
                body = json.load(reply)
        except urllib.error.HTTPError as error:
            if error.code not in (401, 403):
                self._count(error.headers)
            raise FeedError(PROBLEM.get(error.code, f"RailRadar answered with error {error.code}.")) from None
        except ValueError:
            raise FeedError("RailRadar sent an answer this program cannot read.") from None
        except OSError as error:
            reason = getattr(error, "reason", error)
            raise FeedError(f"RailRadar could not be reached ({type(reason).__name__}). Check the internet connection, a VPN or an antivirus filter.") from None
        rows = read_board(body)
        self.answers[code] = (time.time(), rows)
        return rows


def minute(text) -> int | None:
    """'18:05' or a full date and time -> minutes after midnight, Indian time."""
    text = str(text or "")
    if "T" in text:
        try:
            when = datetime.fromisoformat(text.replace("Z", "+00:00"))
            when = when.astimezone(IST) if when.tzinfo else when
            return when.hour * 60 + when.minute
        except ValueError:
            return None
    m = re.match(r"(\d{1,2}):(\d{2})", text)
    return int(m[1]) * 60 + int(m[2]) if m else None


def moment(text) -> tuple[int, int] | None:
    """(day number, minute) in Indian time, from a time such as 2026-12-31T09:10:00+05:30."""
    try:
        t = datetime.fromisoformat(text).astimezone(IST)
    except (TypeError, ValueError):
        return None
    return t.toordinal(), t.hour * 60 + t.minute


def read_board(body: dict) -> list[dict]:
    """Keep only what we use. Trains without a live report are left out, never guessed."""
    out = []
    for entry in ((body or {}).get("data") or {}).get("trains") or []:
        train, stop, now = entry.get("train") or {}, entry.get("stop") or {}, entry.get("live") or {}
        kind, late = now.get("type"), now.get("delayMinutes")
        booked = minute(stop.get("departure"))
        booked = minute(stop.get("arrival")) if booked is None else booked
        if not train.get("number") or booked is None or kind in (None, "scheduled"):
            continue
        if kind != "cancelled" and not isinstance(late, (int, float)):
            continue
        times = [now.get(k) for k in ("expectedDepartureTime", "expectedArrivalTime", "actualDepartureTime", "actualArrivalTime")]
        out.append({"expected": next((e for e in map(moment, times) if e), None), "number": str(train["number"]), "booked": booked, "late": max(0, round(late or 0)),
                    "cancelled": kind == "cancelled", "platform": str(stop.get("platform") or "")})
    return out
