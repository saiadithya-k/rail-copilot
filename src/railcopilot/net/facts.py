"""Facts for the explanation, in the same shape as version 1, so the same writer and the
same fact checker work for the whole state."""
from __future__ import annotations

from ..explain import CLASS_NAME, clock
from .policies import HORIZON, RULE
from .sim import RUN, play


def compare(sim, d, horizon: int = HORIZON) -> list[dict]:
    out = []
    for i, k in enumerate(d.options):
        trial = sim.local_copy(d.res, horizon)
        before = trial.cost()
        trial.apply(d, i)
        play(trial, RULE, sim.t + horizon)
        out.append({"option": i, "k": k, "train": sim.day.trains[k].id, "goes_now": d.ready[i],
                    "added_cost": trial.cost() - before,
                    "late": {sim.day.trains[o].id: trial.lateness(o) for o in d.options}})
    return out


def start_of(sim, k) -> int:
    return sim.day.trains[k].path[sim.pos[k] + (sim.status[k] == RUN)]


def make_facts(sim, d, choice, table) -> dict:
    w = sim.day.world
    rival = min((r for r in table if r["option"] != choice), key=lambda r: r["added_cost"])
    k, o = d.options[choice], rival["k"]
    a, b, me = sim.day.trains[k], sim.day.trains[o], table[choice]
    u, v = w.res_name[d.res]
    if start_of(sim, k) != u:
        u, v = v, u
    return {"time": clock(sim.t), "track": f"{w.name[u]} to {w.name[v]}",
            "recommended": {"train": a.id, "type": CLASS_NAME[a.cls],
                            "action": "goes now" if d.ready[choice] else "is awaited, others hold"},
            "alternative": {"train": b.id, "type": CLASS_NAME[b.cls]},
            "opposite_directions": start_of(sim, k) != start_of(sim, o),
            "late_minutes_if_followed": {i: me["late"][i] for i in (a.id, b.id)},
            "late_minutes_if_alternative": {i: rival["late"][i] for i in (a.id, b.id)},
            "weighted_delay_if_followed": me["added_cost"], "weighted_delay_if_alternative": rival["added_cost"],
            "difference": rival["added_cost"] - me["added_cost"], "fog_on_track": False,
            "single_line": d.res in w.single}
