"""Replace guesses with measurements: the average delay of real trains, from RailRadar's delay reports.

Asks about a random sample of long-distance trains, one request each, and writes only our own summary numbers. Run it on your
own computer, because it needs your key:   double-click collect_real_delays.bat

What it answers: how late do trains join the modelled railway, and how much delay do they gain inside it?
"""
import argparse
import json
import random
import statistics as st
import time
from pathlib import Path

from railcopilot.net.world import world
from railcopilot.web.feed import Feed, FeedError

OUT = Path(__file__).resolve().parents[1] / "data" / "real_delays.json"


def patient(feed, number, tries=8):
    """Ask once. If the connection drops, wait half a minute and try again."""
    for n in range(tries):
        try:
            return feed.train_history(number)
        except FeedError as error:
            if "could not be reached" not in str(error) or n == tries - 1:
                raise
            print("    no connection, trying again in 30 seconds")
            time.sleep(30)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--trains", type=int, default=60)
    a = ap.parse_args()
    feed, w = Feed(), world()
    if not feed.key:
        raise SystemExit("No key found. Put it in the RAIL_API_KEY line of the .env file first.")
    done = json.loads(OUT.read_text()) if OUT.exists() else {}
    pool = sorted({t["id"]: t for t in w.services if t["cls"] <= 3}.values(), key=lambda t: t["id"])
    random.Random(1).shuffle(pool)
    print(f"You have {feed.left()} requests left this month. This uses up to {a.trains}.")
    for t in pool:
        if len(done) >= a.trains:
            break
        if t["id"] in done:
            continue
        try:
            data = patient(feed, t["id"])
        except FeedError as error:
            if "does not know" in str(error):
                continue
            print("Stopped:", error)
            OUT.with_suffix(".txt").write_text(f"stopped after {len(done)} trains: {error}")
            break
        inside = {c for c, *_ in t["path"]}
        late = [s.get("arrivalDelayMinutes", s.get("departureDelayMinutes")) for s in (data or {}).get("route", []) if s.get("stationCode") in inside]
        late = [x for x in late if isinstance(x, (int, float))]
        if late:
            done[t["id"]] = {"class": t["cls"], "inside": late, "joins": late[0], "leaves": late[-1], "punctual_pct": (data.get("summary") or {}).get("punctualityPercentage")}
            OUT.write_text(json.dumps(done))
            print(f"{len(done):3} {t['id']}: joins {late[0]} min late, leaves {late[-1]} min late")
        else:
            print("    no history for", t["id"])
        time.sleep(2.2)                               # the free plan allows 30 questions a minute
    else:
        print("Every train on the list was tried.")
    if done:
        for name in ("joins", "leaves"):
            x = sorted(d[name] for d in done.values())
            print(f"{name:6}: average {st.mean(x):.0f}, middle {st.median(x):.0f}, worst tenth above {x[int(.9 * len(x))]} minutes, {len(x)} trains")
        print(f"Saved in {OUT}. Send this window's text to your project helper, or run scripts/robustness.py with these numbers.")
