import pytest

from railcopilot.policies import Lookahead, fcfs, forecast, priority
from railcopilot.safety import UnsafeMove, audit, check_move, would_deadlock
from railcopilot.scenario import Day, Fog, load_timetable, make_day, make_train
from railcopilot.sim import Sim, run_day
from railcopilot.solver import small_case, solve

SECTION, _ = load_timetable()


def day(*trains, fog=Fog()):
    return Day(SECTION, tuple(sorted(trains, key=lambda t: t.entry)), fog)


def test_same_seed_same_day():
    assert make_day(3, "light", "heavy") == make_day(3, "light", "heavy")
    assert make_day(3) != make_day(4)


def test_one_train_alone_runs_on_time():
    t = make_train(SECTION, "A", "A", 2, True, 100)
    sim = run_day(day(t), fcfs)
    assert sim.exit[0] == 100 + sum(t.run) + 2        # +2 for starting from rest


def test_fog_slows_a_train():
    t = make_train(SECTION, "A", "A", 2, True, 100)
    exits = [run_day(day(t, fog=Fog(level, 0, 999, 0, 9)), fcfs).exit[0] for level in ("none", "light", "dense")]
    assert exits[0] < exits[1] < exits[2]


@pytest.mark.parametrize("fog", ["none", "light", "dense"])
@pytest.mark.parametrize("policy", [fcfs, priority, Lookahead(horizon=60)])
def test_no_safety_violations(fog, policy):
    for seed in range(3):
        sim = run_day(make_day(seed, fog, "heavy"), policy)
        assert audit(sim.day, sim.log) == []


def test_head_on_move_is_refused():
    a = make_train(SECTION, "A", "A", 2, True, 0)
    sim = Sim(day(a))
    sim._advance() if sim.status[0] != sim.WAIT else None
    sim.status[0], sim.ready[0] = sim.WAIT, 0
    sim.in_block[0] = 0                               # pretend the block is occupied
    assert "occupied" in check_move(sim, 0)
    with pytest.raises(UnsafeMove):
        sim.dispatch(0)


def test_deadlock_is_seen_before_it_happens():
    """Station 1 has 2 lines, both full of trains going one way. Two more trains going
    the other way fill station 2. Letting them in would lock everybody."""
    down = [make_train(SECTION, f"D{i}", "D", 3, True, 0) for i in range(2)]
    up = [make_train(SECTION, f"U{i}", "U", 3, False, 0) for i in range(3)]
    sim = Sim(day(*down, *up))
    small = 1
    big = 2
    sim.lines[big] = 2
    ids = {t.id: k for k, t in enumerate(sim.day.trains)}
    for name in ("D0", "D1"):                         # two trains at station 1, going down
        k = ids[name]
        sim.status[k], sim.pos[k] = sim.WAIT, small
        sim.on_line.append(k); sim.used[small] += 1
    k = ids["U0"]                                     # one train at station 2, going up
    sim.status[k], sim.pos[k] = sim.WAIT, sim.last - big
    sim.on_line.append(k); sim.used[big] += 1
    k = ids["U1"]                                     # another wants to enter station 2
    sim.status[k], sim.pos[k] = sim.WAIT, sim.last - big - 1
    sim.on_line.append(k); sim.used[big + 1] += 1
    assert would_deadlock(sim, k)


def test_auditor_notices_a_bad_log():
    sim = run_day(make_day(0), fcfs)
    bad = [dict(e) for e in sim.log]
    bad[1] = {**bad[1], "block": bad[0]["block"], "enter": bad[0]["enter"], "leave": bad[0]["leave"]}
    assert audit(sim.day, bad)


def test_forecast_does_not_know_the_bad_luck():
    sim = Sim(make_day(1, "none", "heavy"))
    for _ in range(20):
        d = sim.next_decision()
        sim.apply(d, priority(sim, d))
    assert all(sum(t.extra) == 0 and sum(t.dwell_extra) == 0 for t in forecast(sim).day.trains)


def test_what_if_does_not_change_the_live_day():
    a, b = Sim(make_day(2, "light", "heavy")), Sim(make_day(2, "light", "heavy"))
    for _ in range(40):
        da, db = a.next_decision(), b.next_decision()
        Lookahead(60).scores(a, da)
        a.apply(da, priority(a, da)); b.apply(db, priority(b, db))
    assert (a.t, a.pos, a.used, a.cost()) == (b.t, b.pos, b.used, b.cost())


@pytest.mark.parametrize("seed", range(6))
def test_nobody_beats_the_exact_solver(seed):
    case = small_case(make_day(seed, ["none", "light", "dense"][seed % 3], "heavy"), 240 + 120 * seed, most=5)
    best = solve(case, seconds=20)
    assert best["status"] == "OPTIMAL"
    assert best["cost"] <= min(run_day(case, p).cost() for p in (fcfs, priority, Lookahead()))
