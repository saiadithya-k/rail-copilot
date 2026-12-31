"""The live page: the real clock, every train where it should be, and real delays when a key is set."""
from __future__ import annotations

import threading
import time
from collections import Counter
from datetime import datetime

from fastapi import APIRouter, HTTPException

from ..net.facts import compare
from ..net.live import VERY_LATE, key, runs, snapshot
from ..net.policies import RULE
from ..net.sim import AWAY, DONE, RUN, WAIT
from ..net.world import world
from . import server as S
from .feed import IST, Feed, FeedError

router = APIRouter()
feed, lock = Feed(), threading.Lock()
TRUST = 90           # a real delay is used for this many minutes, then dropped
AHEAD = 60           # minutes to look ahead
ASK = 3              # stations asked for each press of the button
known: dict[tuple, dict] = {}        # train -> its latest real report
_shots: dict = {}


def clock() -> tuple[int, int, datetime]:
    t = datetime.now(IST)
    return t.hour * 60 + t.minute, t.weekday(), t


def day_key(t: datetime) -> int:
    return t.toordinal()


def current() -> dict:
    """Reports still young enough to use, for the train runs of today's calendar."""
    now, today = time.time(), day_key(clock()[2])
    for k in [k for k, r in known.items() if now - r["when"] > TRUST * 60]:
        del known[k]
    # Reports are stored with the date of their midnight, so they stay right when the day changes.
    return {(k[0], k[1], (k[2] - today) * 1440): r for k, r in known.items()}


def shot():
    now, weekday, _ = clock()
    reports = current()
    mark = (now, weekday, len(reports), max((r["when"] for r in reports.values()), default=0))
    if _shots.get("mark") != mark:
        sim = snapshot(now, weekday, {k: r["late"] for k, r in reports.items() if not r["cancelled"]},
                       frozenset(k for k, r in reports.items() if r["cancelled"]))
        _shots.update(mark=mark, sim=sim, reports=reports, ahead={})
    return _shots["sim"], _shots["reports"]


def name_of(k: tuple) -> str:
    return "|".join(map(str, k))


def area_of(code: str):
    w = world()
    if code not in w.code:
        raise HTTPException(404, "Unknown station")
    return w.near(w.code[code], S.AREA_KM)


@router.get("/live")
def page():
    return S.html("live")


@router.get("/api/now")
def api_now():
    with lock:
        sim, reports = shot()
        rows = []
        for k, status in enumerate(sim.status):
            if status not in (WAIT, RUN):
                continue
            t, i = sim.day.trains[k], sim.pos[k]
            real = t.service["key"] in reports
            late = reports[t.service["key"]]["late"] if real else 0
            rows.append([name_of(t.service["key"]), t.id, S.called(t), t.service["kind"], t.cls, t.path[i],
                         t.path[i + 1] if status == RUN else -1, sim.left[k], sim.arrive[k], late, int(real)])
        when = [r["when"] for r in reports.values()]
        return {"minute": clock()[0], "trains": rows, "real": sum(r[-1] for r in rows),
                "updated": round(time.time() - max(when)) if when else None, "cancelled": sum(r["cancelled"] for r in reports.values()),
                "has_key": bool(feed.key), "left": feed.left(), "limit": feed.limit}


def match(code: str, rows: list[dict]) -> int:
    """Join a station's real report to our trains, by number and booked time at that station."""
    w, (now, weekday, t0) = world(), clock()
    _s, today, by = w.code[code], day_key(t0), {}
    for t, shift in runs(weekday, now, VERY_LATE):
        for c, arr, dep, _ in t["path"]:
            if c == code:
                for number in [t["id"], *t["also"]]:
                    by.setdefault(number, []).append((dep + shift, t, shift))
    found = 0
    for r in rows:
        best, told = None, r.get("expected")
        told = told and (told[0] - today) * 1440 + told[1]          # the exact time tells yesterday's train from today's, however late
        for due, t, shift in by.get(r["number"], ()):
            off = abs((due - r["booked"] + 720) % 1440 - 720)
            far = abs(due + r["late"] - (now if told is None else told))
            if off <= 45 and far <= (420 if told is None else 90):
                best = min(best or (1e9,), (far, t["id"], t["part"], shift))
        if best:
            found += 1
            known[(best[1], best[2], today + best[3] // 1440)] = {
                "late": r["late"], "cancelled": r["cancelled"], "platform": r["platform"], "at": code, "when": time.time()}
    return found


def best_stations(code: str) -> list[str]:
    """The few stations whose boards cover the most trains near this place."""
    w, area = world(), area_of(code)
    now, weekday, _ = clock()
    sees = {}
    for t, shift in runs(weekday, now):
        for c, arr, dep, stop in t["path"]:
            if stop and w.code[c] in area and now - 10 <= dep + shift <= now + 240:
                sees.setdefault(c, set()).add(key(t, shift))
    picked, covered = [], set()
    while len(picked) < ASK and sees:
        c = max(sees, key=lambda c: (len(sees[c] - covered), c))
        if len(sees[c] - covered) < (1 if not picked else 6):
            break
        covered |= sees[c]
        picked.append(c)
    return picked


@router.post("/api/now/refresh/{code}")
def api_refresh(code: str):
    """Ask for real delays around one place. Costs up to three requests, none for answers under ten minutes old."""
    with lock:
        stations, matched, listed, problem = best_stations(code), 0, 0, None
        before = feed.usage()["used"]
        for c in stations:
            try:
                rows = feed.board(c)
            except FeedError as error:
                problem = str(error)
                break
            listed += len(rows)
            matched += match(c, rows)
        if problem and not listed:
            raise HTTPException(502, problem)
        return {"stations": [S.place(c, world().name[world().code[c]]) for c in stations], "listed": listed, "matched": matched,
                "spent": feed.usage()["used"] - before, "problem": problem}


@router.get("/api/now/ahead/{code}")
def api_ahead(code: str):
    """Play the next hour and list the choices near this place that matter."""
    with lock:
        sim, reports = shot()
        if code in _shots["ahead"]:
            return _shots["ahead"][code]
        w, area = world(), area_of(code)
        now, weekday, _ = clock()
        late = {k: r["late"] for k, r in reports.items() if not r["cancelled"]}
        sim = snapshot(now, weekday, late, frozenset(k for k, r in reports.items() if r["cancelled"]))
        policy, found, pairs = S.agent() or RULE, [], set()
        while len(found) < 6 and (d := sim.next_decision(now + AHEAD)) is not None:
            choice = RULE(sim, d)
            if w.res_name[d.res][0] in area:
                pair = frozenset(sim.day.trains[k].id for k in d.options)
                table = compare(sim, d)
                costs = [r["added_cost"] for r in table]
                if max(costs) - min(costs) >= S.MATTERS and not pair & set().union(*pairs):
                    pairs.add(pair)
                    a = S.advise(sim, d, table, policy)
                    a["at"] = sim.t
                    a["real"] = sum(sim.day.trains[k].service["key"] in reports for k in d.options)
                    found.append(a)
                    choice = a["choice"]
            sim.apply(d, choice)
        near = sum(1 for k, s in enumerate(sim.status) if s in (WAIT, RUN) and sim.day.trains[k].path[sim.pos[k]] in area)
        out = _shots["ahead"][code] = {"minute": now, "choices": found, "near": near, "stations": len(area)}
        return out


@router.get("/api/now/board/{code}")
def api_board(code: str):
    with lock:
        w, (sim, reports), (now, _, _) = world(), shot(), clock()
        if code not in w.code:
            raise HTTPException(404, "Unknown station")
        s, rows = w.code[code], []
        for k, t in enumerate(sim.day.trains):
            if s not in t.path or sim.status[k] == DONE:
                continue
            i = len(t.path) - 1 - t.path[::-1].index(s)
            if i < sim.pos[k]:
                continue
            r = reports.get(t.service["key"])
            due, late, last = t.due_dep[i], r["late"] if r else 0, i == len(t.path) - 1
            halts = i in (0, len(t.path) - 1) or t.dwell[i] > 0
            if halts and now - 2 <= due + late <= now + 180:
                rows.append([name_of(t.service["key"]), t.id, S.called(t), S.ends(t)[1], due, late, int(bool(r)), last,
                             r["platform"] if r and r["at"] == code else ""])
        return {"code": code, "minute": now, "rows": sorted(rows, key=lambda r: r[4] + r[5])[:40], "fresh": feed.fresh(code)}


@router.post("/api/now/board/{code}")
def api_board_real(code: str):
    """Real delays for one station: one request."""
    with lock:
        if code not in world().code:
            raise HTTPException(404, "Unknown station")
        try:
            rows = feed.board(code)
        except FeedError as error:
            raise HTTPException(502, str(error)) from None
        matched = match(code, rows)
    return {**api_board(code), "listed": len(rows), "matched": matched}


@router.get("/api/now/train/{name}")
def api_train(name: str):
    with lock:
        sim, reports = shot()
        for k, t in enumerate(sim.day.trains):
            if name_of(t.service["key"]) == name:
                break
        else:
            raise HTTPException(404, "This train is not on the line now")
        r, i, sv = reports.get(t.service["key"]), sim.pos[k], t.service
        late = r["late"] if r else 0
        stops = [[s, t.due_dep[j] if j < len(t.path) - 1 else t.due_arr[j], j in (0, len(t.path) - 1) or t.dwell[j] > 0,
                  j < i or (j == i and sim.status[k] != AWAY)] for j, s in enumerate(t.path)]
        return {"id": t.id, "name": S.called(t), "kind": sv["kind"], "from": S.ends(t)[0], "to": S.ends(t)[1], "late": late,
                "real": bool(r), "seen": r and [S.place(r["at"], ""), round((time.time() - r["when"]) / 60)], "stops": stops,
                "path": list(t.path)}


@router.get("/api/now/find")
def api_find(q: str):
    with lock:
        sim, reports = shot()
        words, out = q.lower().split(), []
        for k, t in enumerate(sim.day.trains):
            text = f"{t.id} {S.called(t)} {S.ends(t)[0]} {S.ends(t)[1]} {t.service['kind']}".lower()
            if words and all(x in text for x in words) and sim.status[k] != DONE:
                r = reports.get(t.service["key"])
                out.append([name_of(t.service["key"]), t.id, S.called(t), t.service["kind"], r["late"] if r else 0, int(bool(r)),
                            sim.status[k] != AWAY, t.due_dep[0]])
        return sorted(out, key=lambda r: (not r[6], r[7]))[:40]


@router.get("/api/now/kinds")
def api_kinds():
    with lock:
        sim, _ = shot()
        return dict(Counter(sim.day.trains[k].service["kind"] for k, s in enumerate(sim.status) if s in (WAIT, RUN)))


S.app.include_router(router)
