"""The monitor page, for the person who watches the whole network instead of deciding each choice.

It answers four questions: what needs attention, how is each state doing, where is the
trouble, and is it getting better or worse? Source "day" is the simulated day. Source "now"
is the real clock: there, only trains with a real report count as on time or late.
"""
from __future__ import annotations

from collections import defaultdict
from functools import lru_cache

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from ..net.sim import DONE, RUN, WAIT
from ..net.world import dist, world
from . import now as live
from . import server as S
from .names import CITIES, SOUTH_CITIES

router = APIRouter()
LATE, VERY_LATE = 5, 30


@lru_cache(maxsize=1)
def places():
    """For each station: its state and the nearest well-known city."""
    w = world()
    cities = [w.code[c] for c in (CITIES if S.REGION.key == "tamilnadu" else SOUTH_CITIES) if c in w.code]
    return [(s.get("state") or "Across the border", min(cities, key=lambda c: dist(w.xy[c], w.xy[i]))) for i, s in enumerate(w.stations)]


def label(i: int) -> str:
    w = world()
    return S.place(w.stations[i]["code"], w.name[i])


def on_line(sim, late_of):
    """One row for each train on the line now. late is None when it is not known."""
    for k, status in enumerate(sim.status):
        if status in (WAIT, RUN):
            t, here = sim.day.trains[k], sim.day.trains[k].path[sim.pos[k]]
            state, city = places()[here]
            yield {"k": k, "id": t.id, "name": S.called(t), "kind": t.service["kind"], "weight": t.weight, "here": here,
                   "state": state, "city": city, "late": late_of(k), "standing": status == WAIT}


def group(rows, field, order=None):
    out = defaultdict(lambda: {"trains": 0, "known": 0, "good": 0, "very": 0, "sum": 0})
    for r in rows:
        g = out[r[field]]
        g["trains"] += 1
        if r["late"] is not None:
            g["known"] += 1
            g["good"] += r["late"] < LATE
            g["very"] += r["late"] >= VERY_LATE
            g["sum"] += r["late"]
    rows = [{"name": n, **{k: v for k, v in g.items() if k != "sum"}, "mean": round(g["sum"] / g["known"], 1) if g["known"] else None}
            for n, g in out.items()]
    return sorted(rows, key=order or (lambda g: -g["trains"]))


def spots(rows):
    """Cities with the most late trains around them, by weighted late minutes."""
    out = defaultdict(lambda: {"late": 0, "cost": 0, "worst": None, "state": ""})
    for r in rows:
        if r["late"] is not None and r["late"] >= LATE:
            g = out[r["city"]]
            g["late"] += 1
            g["cost"] += r["late"] * r["weight"]
            g["state"] = places()[r["city"]][0]
            if g["worst"] is None or r["late"] > g["worst"][1]:
                g["worst"] = [r["id"], r["late"]]
    top = sorted(out.items(), key=lambda x: -x[1]["cost"])[:8]
    return [{"code": world().stations[c]["code"], "name": label(c), **g} for c, g in top]


def train_alert(r, before, link):
    trend = None if before is None else r["late"] - before
    return {"key": f"late-{r['id']}", "type": "late", "state": r["state"], "id": r["id"], "title": r["name"], "kind": r["kind"], "late": r["late"],
            "text": f"{'Standing at' if r['standing'] else 'Running near'} {label(r['here'])}", "trend": trend, "link": link, "rank": r["late"] * r["weight"]}


@router.get("/monitor")
def page():
    return FileResponse(S.HERE / "static" / "monitor.html")


@router.get("/api/monitor/{source}")
def api_monitor(source: str):
    if source == "day":
        with S.lock:
            return simulated(S.get())
    if source == "now":
        with live.lock:
            return real()
    raise HTTPException(404, "Choose day or now")


def simulated(room):
    sim, w = room.sim, world()
    rows = list(on_line(sim, sim.lateness))
    past = next((late for t, late in reversed(room.samples) if t <= sim.t - 30), {})
    alerts = []
    if room.advice:
        a = room.advice
        u, v = a["link"]
        alerts.append({"key": f"choice-{sim.t}", "type": "choice", "state": places()[u][0], "title": f"A choice is waiting between {label(u)} and {label(v)}",
                       "text": f"Advice: {'send' if a['options'][a['choice']]['goes_now'] else 'wait for'} {a['options'][a['choice']]['train']}. The clock has stopped.",
                       "link": "/", "choice": a["choice"], "rank": 10 ** 9})
    storm = sim.day.storm
    if storm.kind != "clear" and storm.start <= sim.t < storm.end:
        near = min(range(len(w.xy)), key=lambda i: dist(w.xy[i], (storm.lon, storm.lat)))
        alerts.append({"key": f"storm-{storm.start}", "type": "storm", "state": places()[near][0], "title": f"{'Cyclone' if storm.kind == 'cyclone' else 'Heavy rain'} around {label(places()[near][1])}",
                       "text": f"Trains are limited to {S.WEATHER[storm.kind][0]} km/h until {storm.end // 60 % 24:02d}:{storm.end % 60:02d}.", "link": "/", "rank": 10 ** 8})
    alerts += sorted((train_alert(r, past.get(r["k"]), f"/?train={r['id']}") for r in rows if r["late"] >= VERY_LATE), key=lambda a: -a["rank"])
    history = []
    for t, late in room.samples:
        v = list(late.values())
        history.append([t, sum(x >= LATE for x in v), sum(x >= VERY_LATE for x in v), len(v)])
    if history and history[-1][0] < sim.t:
        history.append([sim.t, sum(r["late"] >= LATE for r in rows), sum(r["late"] >= VERY_LATE for r in rows), len(rows)])
    ended = [sim.exit[k] - t.due_arr[-1] for k, t in enumerate(sim.day.trains) if sim.status[k] == DONE and t.counted and t.cls < 5]
    return {"source": "day", "minute": sim.t, "weekday": sim.day.weekday, "over": sim.over, "waiting": bool(room.advice), "total": len(rows), "known": len(rows),
            **counts(rows), "states": group(rows, "state"), "kinds": group(rows, "kind"), "spots": spots(rows), "alerts": alerts[:60],
            "history": history, "ended": len(ended), "ended_ok": sum(x <= 15 for x in ended), "tally": dict(room.tally), "total_day": sum(t.counted for t in sim.day.trains)}


def real():
    sim, reports = live.shot()
    minute, weekday, _ = live.clock()
    key = lambda k: sim.day.trains[k].service["key"]
    rows = list(on_line(sim, lambda k: reports[key(k)]["late"] if key(k) in reports else None))
    alerts = []
    for r in rows:
        if r["late"] is not None and r["late"] >= VERY_LATE:
            alerts.append(train_alert(r, None, "/live?train=" + live.name_of(key(r["k"]))))
    names = {(s["id"], s["part"]): s for s in world().services} if any(r["cancelled"] for r in reports.values()) else {}
    for k, r in reports.items():
        if r["cancelled"] and (k[0], k[1]) in names:
            sv = names[k[0], k[1]]
            alerts.append({"key": f"cancelled-{k}", "type": "cancelled", "state": places()[world().code[r["at"]]][0], "id": sv["id"], "title": S.title(sv["name"], sv["kind"], sv["a"], sv["b"], sv["from"], sv["to"]),
                           "text": "Reported as cancelled", "link": "/live", "rank": 10 ** 7})
    alerts.sort(key=lambda a: -a["rank"])
    when = [r["when"] for r in reports.values()]
    return {"source": "now", "minute": minute, "weekday": weekday, "over": False, "waiting": False, "total": len(rows), "known": sum(r["late"] is not None for r in rows),
            **counts(rows), "states": group(rows, "state"), "kinds": group(rows, "kind"), "spots": spots(rows), "alerts": alerts[:60], "history": [],
            "updated": round((live.time.time() - max(when)) / 60) if when else None, "has_key": bool(live.feed.key), "left": live.feed.left()}


def counts(rows):
    late = [r["late"] for r in rows if r["late"] is not None]
    return {"good": sum(x < LATE for x in late), "late": sum(LATE <= x < VERY_LATE for x in late), "very": sum(x >= VERY_LATE for x in late)}


S.app.include_router(router)
