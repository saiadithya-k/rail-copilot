"""Web server for the control room (FastAPI).

The browser draws the map and moves the trains. This file runs the railway: it plays the
simulation forward, stops when a choice in your area matters, and answers questions.
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import secrets
import sys
import threading
from collections import Counter, OrderedDict
from contextvars import ContextVar
from dataclasses import replace
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from ..explain import Rules, explain, warm_up
from ..net.facts import compare, make_facts
from ..net.policies import MARGIN, RULE, WEIGHTS, RLPolicy
from ..net.region import REGION
from ..net.sim import AWAY, DONE, RUN, WAIT, NetSim, play
from ..net.world import DATA, Storm, make_day, world
from .. import __version__ as VERSION
from .names import BOARD, CITIES, SOUTH_CITIES, place, title

HERE = Path(__file__).parent
RESULTS = Path(__file__).resolve().parents[3] / "results"
AREA_KM = 70
MATTERS = 15         # weighted late minutes between best and worst option before we ask you
app = FastAPI(title="Rail co-pilot")
ON_WEB = REGION.sample or sys.platform == "emscripten"        # inside a visitor's browser: no language model, no real delays
if not ON_WEB:
    threading.Thread(target=warm_up, daemon=True).start()


def ends(t):
    """Readable start and end of the whole trip."""
    sv, w = t.service, world()
    if "a" not in sv:                                     # simulated freight
        return tuple(place(w.stations[s]["code"], w.name[s]) for s in (t.path[0], t.path[-1]))
    return place(sv["a"], sv["from"]), place(sv["b"], sv["to"])


def called(t):
    sv = t.service
    return title(t.name, sv["kind"], sv["a"], sv["b"], sv["from"], sv["to"]) if "a" in sv else "Freight train (simulated)"
lock = threading.Lock()


@app.get("/api/health")
def api_health():
    """Is the program ready, and which model and railway does it run?"""
    ready = WEIGHTS.exists()
    return {"status": "ok" if ready else "no trained agent", "version": VERSION, "region": REGION.key, "trains": len(world().services),
            "model": hashlib.sha256(WEIGHTS.read_bytes()).hexdigest()[:12] if ready else None}


@lru_cache(maxsize=1)
def agent():
    return RLPolicy() if WEIGHTS.exists() else None


@lru_cache(maxsize=1)
def book():
    return Rules()


def advise(sim, d, table, policy):
    """The co-pilot's recommendation for one choice, with its reasons."""
    w, rule, proposal = world(), RULE(sim, d), policy(sim, d)
    gain = table[rule]["added_cost"] - table[proposal]["added_cost"]
    override = proposal != rule and gain >= MARGIN
    choice = proposal if override else rule
    facts = make_facts(sim, d, choice, table)
    note = explain(facts, book(), use_llm=False)
    least = min(r["added_cost"] for r in table)
    u, v = w.res_name[d.res]
    return {"choice": choice, "override": override, "gain": gain, "facts": facts, "link": [u, v],
            "agrees": proposal == rule, "proposal": sim.day.trains[d.options[proposal]].id,
            "text": note.text, "text_source": note.source,
            "rules": [{k: r[k] for k in ("id", "title", "text", "source", "url")} for r in note.rules],
            "options": [{"k": r["k"], "train": r["train"], "name": called(sim.day.trains[r["k"]]),
                         "kind": sim.day.trains[r["k"]].service["kind"], "goes_now": r["goes_now"],
                         "late_now": sim.lateness(r["k"]), "late_then": r["late"][r["train"]],
                         "extra": r["added_cost"] - least} for r in table]}


@lru_cache(maxsize=4)
def same_day(*settings):
    """A day never changes once made, so visitors with the same settings can share it."""
    return make_day(*settings)


class Room:
    """One running day."""
    def __init__(self):
        self.new("ED", 1, "clear", "normal", None, 7 * 60)

    def new(self, area, seed, weather, traffic, weekday, start):
        self.settings = dict(area=area, day=seed, weather=weather, traffic=traffic, weekday=weekday)
        self.sim = NetSim(same_day(seed, weather, traffic, weekday))
        self.policy = agent() or RULE
        self.ask = "important"
        self.d = self.advice = None
        self.tally = Counter()
        self.samples = []            # (minute, {train: minutes late}) every ten minutes, for the monitor page
        self.move_area(area)
        self.run_to(start, quiet=True)

    def move_area(self, code):
        w = world()
        if code not in w.code:
            raise HTTPException(404, "Unknown station")
        self.hub, self.area = code, w.near(w.code[code], AREA_KM)
        self.settings["area"] = code

    def run_to(self, until, quiet=False):
        """Play forward in steps of ten minutes, and note how late every train is after each step."""
        while True:
            stop = min(until, (self.sim.t // 10 + 1) * 10)
            self.play_to(stop, quiet)
            if self.d is None and (not self.samples or self.sim.t >= self.samples[-1][0] + 10):
                late = {k: self.sim.lateness(k) for k, s in enumerate(self.sim.status) if s in (WAIT, RUN)}
                self.samples = [*self.samples, (self.sim.t, late)][-19:]
            if stop >= until or self.d is not None or self.sim.over:
                return

    def play_to(self, until, quiet):
        """Stop early at a choice that needs you."""
        sim, w = self.sim, world()
        while self.d is None and not sim.over:
            d = sim.next_decision(until)
            if d is None:
                break
            if not quiet and self.ask != "never" and w.res_name[d.res][0] in self.area:
                table = compare(sim, d)
                costs = [r["added_cost"] for r in table]
                if self.ask == "every" or max(costs) - min(costs) >= MATTERS:
                    self.d, self.advice = d, advise(self.sim, d, table, self.policy)
                    break
            sim.apply(d, self.policy(sim, d))
            self.tally["agent"] += 1

    def decide(self, choice):
        if self.d is None:
            raise HTTPException(409, "There is no open decision")
        if not 0 <= choice < len(self.d.options):
            raise HTTPException(422, "No such option")
        self.tally["accepted" if choice == self.advice["choice"] else "changed"] += 1
        self.sim.apply(self.d, choice)
        self.d = self.advice = None

    # ---------- what the browser needs to draw ----------
    def frame(self):
        sim, _w = self.sim, world()
        rows, late = [], [0, 0, 0]
        for k, status in enumerate(sim.status):
            if status not in (WAIT, RUN):
                continue
            t, i = sim.day.trains[k], sim.pos[k]
            m = sim.lateness(k)
            late[0 if m < 5 else 1 if m < 30 else 2] += 1
            if status == RUN:
                leave = max(sim.arrive[k] - t.extra[i], sim.t)       # expected, without hidden luck
                rows.append([k, t.path[i], t.path[i + 1], sim.left[k], leave, m])
            else:
                rows.append([k, t.path[i], -1, 0, 0, m])
        storm = sim.day.storm
        return {"t": sim.t, "over": sim.over, "trains": rows, "late": late, "decision": self.advice,
                "done": sum(s == DONE and sim.day.trains[k].counted for k, s in enumerate(sim.status)),
                "tally": dict(self.tally), "storm_on": storm.kind != "clear" and storm.start <= sim.t < storm.end}

    def day_info(self):
        sim = self.sim
        _w, storm = world(), sim.day.storm
        load = [0] * 96                                               # trains on the line, every 15 minutes
        for t in sim.day.trains:
            for q in range(max(0, t.due_dep[0] // 15), min(95, t.due_arr[-1] // 15) + 1):
                load[q] += 1
        return {**self.settings, "ask": self.ask, "weekday": sim.day.weekday, "load": load,
                "total": sum(t.counted for t in sim.day.trains), "area_stations": sorted(self.area),
                "storm": None if storm.kind == "clear" else {"kind": storm.kind, "start": storm.start, "end": storm.end,
                                                              "lon": storm.lon, "lat": storm.lat},
                "roster": [[t.id, called(t), t.service["kind"], t.cls, t.path[-1], *ends(t), t.counted] for t in sim.day.trains]}


VISITORS = 8                                 # days kept in memory on the public website; the longest unused goes first
rooms: OrderedDict[str, Room] = OrderedDict()
visitor: ContextVar[str] = ContextVar("visitor", default="")


def get() -> Room:
    """The visitor's own day. On your own computer there is one day, shared by all windows."""
    me = visitor.get()
    if me not in rooms:
        fresh = Room()
        while len(rooms) >= VISITORS:
            rooms.popitem(last=False)
        rooms[me] = fresh
    rooms.move_to_end(me)
    return rooms[me]


class OwnDay:
    """Public website only: a random cookie, so visitors do not move each other's trains. It holds nothing personal."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        found = re.search(r"(?:^|;\s*)day=([0-9a-f]{32})(?:;|$)", dict(scope["headers"]).get(b"cookie", b"").decode("latin-1"))
        me = found[1] if found else secrets.token_hex(16)
        visitor.set(me)

        async def reply(message):
            if message["type"] == "http.response.start" and not found:
                message["headers"] = [*message["headers"], (b"set-cookie", f"day={me}; Path=/; HttpOnly; SameSite=Lax".encode())]
            await send(message)
        await self.app(scope, receive, reply)


if REGION.sample:
    app.add_middleware(OwnDay)


def html(name: str) -> HTMLResponse:
    """A page. The public demo says clearly that its trains are invented."""
    text = (HERE / "static" / f"{name}.html").read_text(encoding="utf-8")
    if REGION.sample:
        text = re.sub(r"<body(?: class=\"([\w ]+)\")?>", lambda m: f'<body class="{m[1] or ""} is-sample on-web">\n<p id="sample">Demo with invented trains. '
                      '<a href="https://github.com/saiadithya-k/rail-copilot" target="_blank" rel="noopener">See the full project</a></p>', text, count=1)
    return HTMLResponse(text)


@app.get("/story")
def story_page():
    return html("story")


@app.get("/api/story")
def api_story():
    """The guided demo: one decision from an unseen day with both futures, and the measured result."""
    try:
        return {name: json.loads((RESULTS / f"{file}.json").read_text(encoding="utf-8")) for name, file in (("story", "story"), ("results", "headline"))}
    except OSError:
        raise HTTPException(404, "Run scripts/make_story.py first") from None


class Start(BaseModel):
    area: str = "ED"
    day: int = 1
    weather: str = "clear"
    traffic: str = "normal"
    weekday: int | None = None
    start: int = 420


class Advance(BaseModel):
    to: int


class Choice(BaseModel):
    choice: int


class Settings(BaseModel):
    area: str | None = None
    ask: str | None = None


class WhatIf(BaseModel):
    weather: str = "none"
    hold: int | None = None
    minutes: int = 20


@app.get("/api/world")
def api_world():
    w = world()
    stations = []
    for i, s in enumerate(w.stations):
        english, tamil = BOARD.get(s["code"], (place(s["code"], s["name"]), ""))
        stations.append([s["code"], english, tamil, round(s["lon"], 5), round(s["lat"], 5), len(w.next[i]) >= 3, s["inside"]])
    return {"stations": stations, "links": [[w.code[l["a"]], w.code[l["b"]], l["tracks"], l["km"]] for l in w.links],
            "land": json.loads((DATA / "land.json").read_text()), "cities": [w.code[c] for c in (CITIES if REGION.key == "tamilnadu" else SOUTH_CITIES) if c in w.code],
            "region": {"key": REGION.key, "title": REGION.title, "place": REGION.place, "labels": REGION.labels, "freight": REGION.freight, "sample": REGION.sample, "web": ON_WEB},
            "km": round(sum(l["km"] for l in w.links)), "area_km": AREA_KM}


@app.get("/api/day")
def api_day():
    with lock:
        return {**get().day_info(), **get().frame()}


@app.post("/api/start")
def api_start(s: Start):
    if s.weather not in ("clear", "rain", "cyclone") or s.traffic not in ("normal", "heavy"):
        raise HTTPException(422, "Unknown weather or traffic")
    with lock:
        get().new(s.area, s.day, s.weather, s.traffic, s.weekday, max(0, min(1380, s.start)))
        return {**get().day_info(), **get().frame()}


@app.post("/api/advance")
def api_advance(a: Advance):
    with lock:
        r = get()
        r.run_to(min(a.to, r.sim.t + 180))
        return r.frame()


@app.post("/api/decide")
def api_decide(c: Choice):
    with lock:
        get().decide(c.choice)
        return get().frame()


@app.post("/api/settings")
def api_settings(s: Settings):
    with lock:
        r = get()
        if s.ask in ("important", "every", "never"):
            r.ask = s.ask
        if s.area:
            r.move_area(s.area)
        if r.d is not None and (r.ask == "never" or world().res_name[r.d.res][0] not in r.area):
            r.sim.apply(r.d, r.advice["choice"])
            r.d = r.advice = None
        return {**r.day_info(), **r.frame()}


@app.post("/api/explain")
def api_explain():
    """Ask the LLM for wording. The text is shown only if it passes the fact check."""
    with lock:
        r = get()
        if r.advice is None:
            raise HTTPException(409, "There is no open decision")
        facts = r.advice["facts"]
    note = explain(facts, book(), use_llm=True)              # slow, so outside the lock
    return {"text": note.text, "text_source": note.source, "problems": note.problems}


@app.post("/api/whatif")
def api_whatif(q: WhatIf):
    with lock:
        r = get()
        sim, w = r.sim, world()
        res = r.d.res if r.d else w.link[w.code[r.hub], w.next[w.code[r.hub]][0]][2]

        def outcome(change):
            trial = sim.local_copy(res, 180)
            if change and q.weather != "none":
                links = frozenset(x for x in w.link if x[0] in r.area and x[1] in r.area)
                trial.day = replace(trial.day, storm=Storm(q.weather, sim.t, sim.t + 180, links, *w.xy[w.code[r.hub]]))
            if change and q.hold is not None and q.hold in trial.members and trial.status[q.hold] == WAIT:
                go = sim.t + max(1, q.minutes)
                trial.ready[q.hold] = go
                trial.heap = sorted([h for h in trial.heap if not (h[1] == 1 and h[2] == q.hold)] + [(go, 1, q.hold)])
            if r.d:
                trial.dirty.add(res)
            play(trial, RULE, sim.t + 180)
            return trial

        a, b = outcome(False), outcome(True)
        change = sorted(((b.lateness(k) - a.lateness(k), k) for k in a.members), reverse=True)
        pick = [c for c in change if c[0] > 0][:6] + [c for c in change[::-1] if c[0] < 0][:3]
        return {"before": a.cost(), "after": b.cost(), "trains": len(a.members), "later": sum(c > 4 for c, _ in change),
                "worst": [[sim.day.trains[k].id, sim.day.trains[k].service["kind"], c, a.lateness(k), b.lateness(k)] for c, k in pick]}


@app.get("/api/station/{code}")
def api_station(code: str):
    """The board at one station: what leaves or passes in the next three hours."""
    with lock:
        w, sim = world(), get().sim
        if code not in w.code:
            raise HTTPException(404, "Unknown station")
        s, rows = w.code[code], []
        for k, t in enumerate(sim.day.trains):
            if sim.status[k] == DONE or s not in t.path:
                continue
            i = len(t.path) - 1 - t.path[::-1].index(s)
            if i < sim.pos[k] or (i == sim.pos[k] and sim.status[k] == RUN):
                continue
            m, due = sim.lateness(k), t.due_dep[i]
            if not sim.t - 5 <= due + m <= sim.t + 180:
                continue
            halts = i in (0, len(t.path) - 1) or t.dwell[i] > 0
            rows.append([k, t.id, called(t), t.service["kind"], due, m, ends(t)[1], halts, i == len(t.path) - 1])
        return {"code": code, "rows": sorted(rows, key=lambda r: r[4] + r[5])[:60]}


@app.get("/api/live/{k}")
def api_live(k: int):
    """One train on this day: every station with booked, actual or expected time."""
    with lock:
        _w, sim = world(), get().sim
        if not 0 <= k < len(sim.day.trains):
            raise HTTPException(404, "Unknown train")
        t, i, m = sim.day.trains[k], sim.pos[k], sim.lateness(k)
        actual = {}
        for kk, _, a, b, enter, leave in sim.log:
            if kk == k and (leave <= sim.t):
                actual[b] = leave
        stops = []
        for j, s in enumerate(t.path):
            gone = j < i or (j == i and sim.status[k] != AWAY) or sim.status[k] == DONE
            halts = j in (0, len(t.path) - 1) or t.dwell[j] > 0
            stops.append([s, t.due_arr[j], t.due_dep[j], halts, gone, actual.get(s) if gone else t.due_arr[j] + m])
        note = {AWAY: "not started", WAIT: "at a station", RUN: "running", DONE: "finished"}[sim.status[k]]
        sv = t.service
        return {"k": k, "id": t.id, "name": called(t), "kind": sv["kind"], "scope": sv["scope"], "from": ends(t)[0], "to": ends(t)[1], "days": sv.get("days"), "also": sv.get("also", []), "status": note,
                "late": m, "pos": i, "stops": stops}


@lru_cache(maxsize=1)
def register():
    with open(DATA / "every_train.csv", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    scope = {}
    for t in world().services:
        for number in [t["id"], *t["also"]]:
            scope.setdefault(number, t["scope"])
    return [[r["number"], title(r["name"], r["kind"], r["from_code"], r["to_code"], r["from"], r["to"]), r["kind"],
             place(r["from_code"], r["from"]), place(r["to_code"], r["to"]), r["days"], r["status"], r["note"],
             scope.get(r["number"], ""), r["source"], r["name"]] for r in rows]


@app.get("/api/register")
def api_register():
    """Every train that touches the state, including the ones left out and why."""
    return register()


@app.get("/api/chart")
def api_chart(a: str, b: str):
    """Time and distance between two stations: past runs and the expected next two hours."""
    with lock:
        w, sim = world(), get().sim
        if a not in w.code or b not in w.code or a == b:
            raise HTTPException(404, "Choose two different stations")
        path = w.route(w.code[a], w.code[b])
        if len(path) > 70:
            raise HTTPException(422, "Choose stations that are closer together")
        km, at = [0.0], {path[0]: 0}
        for n, (u, v) in enumerate(zip(path, path[1:])):
            km.append(km[-1] + w.link[u, v][0])
            at[v] = n + 1
        near = lambda u, v: u in at and v in at and abs(at[u] - at[v]) == 1
        lines = {}
        for k, _, u, v, enter, leave in reversed(sim.log):
            if enter < sim.t - 240:
                break
            if near(u, v) and leave > sim.t - 120:
                end = min(leave, sim.t)
                share = (end - enter) / max(1, leave - enter)
                lines.setdefault(k, []).append([enter, at[u], end, round(at[u] + (at[v] - at[u]) * share, 3), 0])
        middle = path[len(path) // 2]
        trial = sim.local_copy(w.link[middle, w.next[middle][0]][2], 120)
        trial.keep_log = True
        for k in trial.members:
            if trial.status[k] == RUN:
                t, i = sim.day.trains[k], sim.pos[k]
                u, v = t.path[i], t.path[i + 1]
                if near(u, v):
                    share = min(1, (sim.t - sim.left[k]) / max(1, trial.arrive[k] - sim.left[k]))
                    lines.setdefault(k, []).append([sim.t, round(at[u] + (at[v] - at[u]) * share, 3), trial.arrive[k], at[v], 1])
        play(trial, RULE, sim.t + 120)
        for k, _, u, v, enter, leave in trial.log:
            if near(u, v):
                lines.setdefault(k, []).append([enter, at[u], leave, at[v], 1])
        return {"t": sim.t, "stations": path, "km": [round(x, 1) for x in km],
                "single": [w.link[u, v][2] in w.single for u, v in zip(path, path[1:])],
                "lines": [[sim.day.trains[k].id, sim.day.trains[k].cls, sorted(v)] for k, v in lines.items()]}


@app.get("/api/results")
def api_results():
    out, full = {}, "south" if REGION.sample else REGION.key          # the demo shows the results of the full project
    for name in ("summary", "tamilnadu_summary"):
        path = RESULTS / (f"{full}_summary.csv" if name == "summary" else f"{name}.csv")
        if path.exists():
            with open(path, encoding="utf-8", newline="") as f:
                out[name] = list(csv.DictReader(f))
    path = RESULTS / f"{full}_coverage.json"
    if path.exists():
        out["coverage"] = json.loads(path.read_text(encoding="utf-8"))
    return out


@app.get("/")
def home():
    return html("index")


from . import agents, monitor, now  # noqa: E402,F401  (these pages add themselves to the app; they need the functions above)

app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
