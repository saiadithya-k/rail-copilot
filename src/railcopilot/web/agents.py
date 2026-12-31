"""The agents page: a master agent and four zone agents at work on the real clock.

Every few minutes the team plays the next hour, starting from where the trains are now. Zone agents make the choices in
their own zone. The master settles choices with trains that are about to cross a border, and decides which station to ask
for real delays, because the free plan allows only 500 questions a month. When the what-if check strongly disagrees with the team, it hands the choice to a person.
A person can also overrule any other choice.

The work is done in small slices each time the page asks for news. So nothing runs, and no request is spent, while nobody is watching.
"""
from __future__ import annotations

import calendar
import random
import re
import time
from collections import Counter, deque

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..net.facts import compare
from ..net.live import key, runs, snapshot
from ..net.policies import option_costs
from ..net.sim import RUN, WAIT
from ..net.team import TEAM, Team, next_border
from ..net.world import world
from ..net.zones import DIVISION, ZONES, borders, divisions, zone_of
from . import now as live
from . import server as S
from .feed import FeedError

router = APIRouter()
AHEAD, SLICE, AGAIN = 60, 1.2, 5          # minutes ahead; seconds of work for each question from the page; minutes between patrols
LATE, VERY_LATE = 5, 30
ASK_HUMAN = 60                            # weighted late minutes: when the what-if check disagrees this much, a person should decide
PACE = 10                                 # at least this many minutes between two automatic questions to RailRadar


class Desk:
    """Everything the team knows and has decided."""
    def __init__(self):
        self.team = Team() if TEAM.exists() else None
        self.practice = not live.feed.key
        self.watch, self.last_asked, self.note = False, 0.0, ""
        self.log, self.orders = deque(maxlen=80), {}
        self.plan, self.fresh, self.start = [], [], None
        self.sim = self.now = None
        self.done, self.tally, self.count = True, Counter(), Counter()

    # ---------- what the agents know ----------
    def delays(self):
        """Real reports, or invented delays in practice mode (the same ones all day)."""
        if not self.practice:
            reports = live.current()
            return ({k: r["late"] for k, r in reports.items() if not r["cancelled"]}, frozenset(k for k, r in reports.items() if r["cancelled"]))
        now, weekday, t = live.clock()
        out = {}
        for s, shift in runs(weekday, now):
            rng = random.Random(f"practice-{live.day_key(t) + shift // 1440}-{s['id']}")
            if rng.random() < .35:
                out[key(s, shift)] = min(150, int(rng.expovariate(1 / 22)) + 3)
        return out, frozenset()

    def begin(self):
        """A new patrol: put every train where it is now, then look one hour ahead."""
        now, weekday, _ = live.clock()
        late, gone = self.delays()
        self.known = late
        self.now = snapshot(now, weekday, late, gone)
        self.sim = snapshot(now, weekday, late, gone)
        self.start, self.fresh, self.done, self.count = now, [], False, Counter()
        self.pairs = set()

    def work(self, seconds=SLICE):
        minute = live.clock()[0]
        if self.start is None or (self.done and (minute - self.start) % 1440 >= AGAIN):
            self.begin()
        stop = time.monotonic() + seconds
        world()
        while not self.done and time.monotonic() < stop:
            sim = self.sim
            d = sim.next_decision(self.start + AHEAD)
            if d is None:
                self.done, self.plan = True, self.fresh
                break
            pick = self.team(sim, d)
            why = self.team.why
            self.count[ZONES[why["zone"]].key] += 1
            self.count["master"] += why["master"]
            self.count["changed"] += why["pick"] != why["zone_pick"]
            trains = frozenset(sim.day.trains[k].id for k in d.options)
            order = self.orders.get((d.res, trains))
            if order is not None:
                pick = next((i for i, k in enumerate(d.options) if sim.day.trains[k].id == order), pick)
            if (d.res, trains) not in self.pairs and self.matters(sim, d):
                self.pairs.add((d.res, trains))
                pick = self.write(sim, d, why, order)
            sim.apply(d, pick)

    @staticmethod
    def matters(sim, d):
        costs = option_costs(sim, d)
        return max(costs) - min(costs) >= S.MATTERS

    def write(self, sim, d, why, order):
        """Note one choice that matters, with the reasons."""
        w, table = world(), compare(sim, d)
        a = S.advise(sim, d, table, self.team)
        if order is not None:
            a["choice"] = next((i for i, o in enumerate(a["options"]) if o["train"] == order), a["choice"])
        u, _ = w.res_name[d.res]
        crossing = []
        for k in d.options:
            t = sim.day.trains[k]
            j = next_border(t, sim.pos[k])
            if j >= 0:
                crossing.append([t.id, ZONES[zone_of()[t.path[j + 1]]].title])
        a.update(unsure=order is None and a["options"][a["choice"]]["extra"] >= ASK_HUMAN, at=sim.t, zone=why["zone"], division=DIVISION[divisions()[u]][1], ordered=order is not None, crossing=crossing if why["master"] else [],
                 master="" if not why["master"] else "changed" if why["pick"] != why["zone_pick"] else "agreed",
                 zone_pick=a["options"][why["zone_pick"]]["train"], res=d.res, real=sum(sim.day.trains[k].service["key"] in self.known for k in d.options))
        a["key"] = f"{d.res}|" + "|".join(sorted(o["train"] for o in a["options"]))
        self.fresh.append(a)
        if a["key"] not in {x["key"] for x in self.log if x["day"] == live.clock()[1]}:
            self.log.appendleft({"key": a["key"], "day": live.clock()[1], "minute": self.start, "at": sim.t, "zone": why["zone"], "master": a["master"], "send": a["options"][a["choice"]]["train"],
                                 "wait": a["options"][a["choice"]]["goes_now"] is False, "over": [o["train"] for i, o in enumerate(a["options"]) if i != a["choice"]],
                                 "link": a["link"], "unsure": a["unsure"], "gain": max(o["extra"] for o in a["options"]) - a["options"][a["choice"]]["extra"]})
        return a["choice"]

    # ---------- the master spends the questions ----------
    def allowance(self):
        """Questions the master may still ask today, if the month's rest is shared out evenly."""
        t = live.clock()[2]
        days = calendar.monthrange(t.year, t.month)[1] - t.day + 1
        return max(0, -(-(live.feed.left() + live.feed.today()) // days) - live.feed.today())

    def next_station(self):
        """The main station that would tell us most: many trains soon, no fresh report, and a zone in trouble."""
        now, weekday, _ = live.clock()
        w, known = world(), live.current()
        hubs = {hub: i for i, _, hub in DIVISION.values() if hub in w.code}
        new = Counter()
        for t, shift in runs(weekday, now):
            if key(t, shift) not in known:
                for c, _, dep, stop in t["path"]:
                    if stop and c in hubs and now - 10 <= dep + shift <= now + 240:
                        new[c] += 5 / t["cls"] if t["kind"] != "Suburban" else .1
        for c in list(new):
            if live.feed.fresh(c):
                del new[c]
        trouble = Counter(a["zone"] for a in self.plan)
        return max(new, key=lambda c: new[c] * (1 + .15 * trouble[hubs[c]]), default=None)

    def ask(self):
        code = self.next_station()
        if code is None:
            self.note = "Every main station was asked in the last ten minutes."
            return
        self.last_asked = time.time()
        name = S.place(code, "")
        try:
            rows = live.feed.board(code)
        except FeedError as error:
            self.watch, self.note = False, str(error)
            return
        found = live.match(code, rows)
        self.note = f"Asked {name}: {len(rows)} live reports, {found} matched to our trains."
        self.start = None                          # look again with the new facts

    def automatic(self):
        if self.watch and not self.practice and live.feed.key and time.time() - self.last_asked >= PACE * 60:
            if self.allowance() > 0:
                self.ask()
            else:
                self.watch, self.note = False, "Today's share of the free requests is used. The master continues tomorrow, or press Ask now."


desk: Desk | None = None


def get() -> Desk:
    global desk
    if desk is None:
        desk = Desk()
    if desk.team is None:
        raise HTTPException(503, "The agent team is not trained for this railway")
    return desk


def picture(d: Desk) -> dict:
    sim, z, dv = d.now, zone_of(), divisions()
    codes = list(DIVISION)
    zones = [{"trains": 0, "known": 0, "late": 0, "very": 0, "sum": 0} for _ in ZONES]
    parts = {c: {"trains": 0, "late": 0} for c in codes}
    trains, crossing = [], []
    for k, status in enumerate(sim.status):
        if status not in (WAIT, RUN):
            continue
        t, i = sim.day.trains[k], sim.pos[k]
        s = t.path[i]
        known = t.service["key"] in d.known
        late = d.known.get(t.service["key"], 0)
        g, p = zones[z[s]], parts[dv[s]]
        g["trains"] += 1; g["known"] += known; g["late"] += late >= LATE; g["very"] += late >= VERY_LATE; g["sum"] += late
        p["trains"] += 1; p["late"] += late >= LATE
        trains.append([t.id, s, t.path[i + 1] if status == RUN else -1, sim.left[k], sim.arrive[k], late, int(known)])
        j = next_border(t, i)
        if j >= 0 and t.due_dep[j] + late <= d.start + AHEAD:
            crossing.append([max(d.start, t.due_dep[j] + late), t.id, S.called(t), z[t.path[j]], z[t.path[j + 1]], t.path[j], late])
    return {"zones": zones, "divisions": [[c, DIVISION[c][0], DIVISION[c][1], parts[c]["trains"], parts[c]["late"]] for c in codes], "trains": trains, "crossing": sorted(crossing)[:40]}


@router.get("/agents")
def page():
    return S.html("agents")


@router.get("/api/team/map")
def api_map():
    return {"zone": list(zone_of()), "borders": borders(), "zones": [{"key": z.key, "title": z.title, "base": z.base} for z in ZONES]}


@router.get("/api/team")
def api_team():
    with live.lock:
        d = get()
        d.automatic()
        d.work()
        minute, weekday, _ = live.clock()
        return {"minute": minute, "weekday": weekday, "from": d.start, "patrol": 100 if d.done else min(99, round(100 * (d.sim.t - d.start) / AHEAD)), "practice": d.practice,
                "watch": d.watch, "note": d.note, "has_key": bool(live.feed.key), "left": live.feed.left(), "today": live.feed.today(), "allowance": d.allowance() if live.feed.key else 0,
                "next": S.place(d.next_station() or "", "") if live.feed.key and not d.practice else "", "count": dict(d.count),
                "plan": d.plan if d.done else (d.plan or d.fresh), "log": list(d.log), **picture(d)}


class Mode(BaseModel):
    practice: bool | None = None
    watch: bool | None = None
    ask: bool = False


@router.post("/api/team/mode")
def api_mode(m: Mode):
    with live.lock:
        d = get()
        if m.practice is not None and m.practice != d.practice:
            d.practice, d.start, d.plan, d.watch = m.practice, None, [], False
            d.log.clear(); d.orders.clear()
        if m.watch is not None:
            if m.watch and not live.feed.key:
                raise HTTPException(409, "No RailRadar key is set.")
            d.watch, d.practice = m.watch, d.practice and not m.watch
            d.start = None
        if m.ask:
            if not live.feed.key:
                raise HTTPException(409, "No RailRadar key is set.")
            d.practice = False
            d.ask()
    return api_team()


class Key(BaseModel):
    key: str
    left: int | None = None


@router.post("/api/key")
def api_key(k: Key):
    """The website only. On a computer the key stays in the .env file, so no page can change it."""
    global desk
    if not S.ON_WEB or S.REGION.sample:
        raise HTTPException(404, "Not found")
    if k.key and not re.fullmatch(r"[\w.\-]{8,200}", k.key.strip()):
        raise HTTPException(422, "That does not look like a RailRadar key.")
    with live.lock:
        live.feed.use(k.key, k.left)
        live.known.clear()
        desk = None                                # the team starts again, now with real delays (or practice)
    return {"has_key": bool(live.feed.key), "left": live.feed.left()}


class Order(BaseModel):
    key: str
    train: str


@router.post("/api/team/order")
def api_order(o: Order):
    """A person decides. The team follows and plans the hour again."""
    with live.lock:
        d = get()
        res, *trains = o.key.split("|")
        if o.train not in trains or not res.isdigit():
            raise HTTPException(422, "No such option")
        d.orders[int(res), frozenset(trains)] = o.train
        d.start = None
    return api_team()


S.app.include_router(router)
