from collections import Counter
from dataclasses import replace

import pytest

from railcopilot.explain import Rules, check, template
from railcopilot.net.facts import compare, make_facts
from railcopilot.net.policies import RULE, CoPilot, RLPolicy, option_costs
from railcopilot.net.sim import NetSim, audit, results, run_day
from railcopilot.net.world import make_day, without_luck, world
from railcopilot.policies import fcfs, priority
from railcopilot.safety import UnsafeMove

W = world()


def test_network_is_connected():
    seen, todo = {0}, [0]
    while todo:
        for v in W.next[todo.pop()]:
            if v not in seen:
                seen.add(v)
                todo.append(v)
    assert len(seen) == len(W.stations) > 500


def test_known_routes():
    c = W.code
    assert W.link[c["MAS"], W.route(c["MAS"], c["AJJ"])[1]]
    lines = lambda a, b: {W.link[e][2] in W.single for e in zip(W.route(c[a], c[b]), W.route(c[a], c[b])[1:])}
    assert lines("TPJ", "MDU") == {False}         # double line
    assert lines("KRR", "DG") == {True}           # single line


def test_timetable_has_no_impossible_jumps():
    for t in W.services:
        for a, b in zip(t["path"], t["path"][1:]):
            assert 0 <= b[1] - a[2] < 300, t["id"]


def test_no_train_is_lost():
    """Every active train that touches the state is in the simulation, alone or joined."""
    import csv
    from railcopilot.net.world import DATA
    with open(DATA / "every_train.csv", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    placed = {n for t in W.services for n in [t["id"], *t["also"]]}
    assert len(rows) > 2700
    for r in rows:
        assert r["status"] in ("included", "included, joined") or r["note"], r
        assert (r["number"] in placed) == r["status"].startswith("included"), r


@pytest.mark.parametrize("number", ["12637", "20627", "20643", "12621", "16127", "12245", "56136", "40001"])
def test_well_known_trains_are_here(number):
    """Pandian, two Vande Bharats, Tamil Nadu Exp, Guruvayur, Howrah Duronto (no stop), Nilgiri, a local."""
    assert any(number == t["id"] or number in t["also"] for t in W.services)


def test_trains_run_only_on_their_days():
    from railcopilot.net.world import make_day
    for weekday in range(7):
        for t in make_day(1, weekday=weekday).trains:
            if t.cls < 5 and "days" in t.service:
                assert (weekday if t.counted or t.due_dep[0] >= 0 else (weekday - 1) % 7) in t.service["days"]


def test_same_seed_same_day():
    assert make_day(3, "rain", "heavy").trains == make_day(3, "rain", "heavy").trains


def test_trains_alone_keep_their_timetable():
    day = without_luck(make_day(0))
    for t in day.trains[::12]:
        alone = replace(day, trains=(replace(t, entry=t.due_dep[0]),))
        assert max(late for _, _, late in run_day(alone, priority).points) <= 5, t.id


@pytest.mark.parametrize("weather", ["clear", "rain", "cyclone"])
@pytest.mark.parametrize("policy", [fcfs, priority, RULE, RLPolicy()], ids=["fcfs", "priority", "patient", "rl"])
def test_whole_state_has_no_safety_violations(weather, policy):
    for seed in (0, 1):
        sim = run_day(make_day(seed, weather, "heavy"), policy)
        assert audit(sim) == []
        assert None not in sim.exit


def test_random_choices_never_cause_a_deadlock():
    import random
    rng = random.Random(0)
    for seed in range(6):
        sim = run_day(make_day(seed, "cyclone", "heavy"), lambda s, d: rng.randrange(len(d.options)))
        assert audit(sim) == []


def test_occupied_track_is_refused():
    sim = NetSim(make_day(0, "clear", "heavy"))
    d = sim.next_decision()
    k = d.options[d.ready.index(True)]
    sim.busy[d.res] = sim.capacity[d.res]
    with pytest.raises(UnsafeMove):
        sim.dispatch(k)


def test_auditor_notices_a_bad_log():
    sim = run_day(make_day(0), priority)
    track = Counter(e[1] for e in sim.log if e[1] in W.single).most_common(1)[0][0]
    i, j = [n for n, e in enumerate(sim.log) if e[1] == track][:2]
    sim.log[j] = (*sim.log[j][:4], *sim.log[i][4:])
    assert audit(sim)


def test_what_if_does_not_change_the_live_day():
    a, b = NetSim(make_day(2, "rain", "heavy")), NetSim(make_day(2, "rain", "heavy"))
    for _ in range(300):
        da, db = a.next_decision(), b.next_decision()
        assert da == db
        option_costs(a, da)
        a.apply(da, RULE(a, da)); b.apply(db, RULE(b, db))
    assert a.cost() == b.cost() and a.pos == b.pos


def test_explanations_pass_the_fact_checker():
    book, sim, seen = Rules(), NetSim(make_day(4, "rain", "heavy")), 0
    while (d := sim.next_decision()) is not None and seen < 150:
        table = compare(sim, d)
        choice = RULE(sim, d)
        f = make_facts(sim, d, choice, table)
        rules = book.for_facts(f)
        assert check(template(f, rules), f, rules) == []
        assert f["single_line"] or rules[0]["id"] == "GR 8.01(1)(b)"
        sim.apply(d, choice)
        seen += 1
