"""Pick one clear example for the two-minute guided demo, from a day the agent never saw, and save both futures.

Chosen by a fixed rule, so it is an illustration and not proof: among all choices of the day where the agent and the old rule disagree,
two passenger trains are involved and the forecast gap is at least 60 weighted minutes, take the first in daytime where both trains are ready,
equally important, and the agent was right. Equal importance keeps the example about one thing: lateness.
The story also counts how often the agent was right in such cases, so nobody mistakes one good example for the average.
"""
import json
from pathlib import Path

from railcopilot.net.card import PointsCard
from railcopilot.net.policies import RULE, RLPolicy, option_costs
from railcopilot.net.sim import RUN, NetSim, play
from railcopilot.net.world import make_day, world
from railcopilot.web.names import place
from railcopilot.web.server import called

OUT = Path(__file__).resolve().parents[1] / "results" / "story.json"
AHEAD, SEED = 90, 702


def future(sim, d, choice):
    """Play the next hour and a half after one choice, and return what every nearby train did."""
    c = sim.local_copy(d.res, AHEAD)
    c.keep_log = True
    c.apply(d, choice)
    play(c, RULE, sim.t + AHEAD)
    return c


if __name__ == "__main__":
    w, agent, card = world(), RLPolicy(), PointsCard()
    sim, seen, right, story = NetSim(make_day(SEED)), 0, 0, None
    while (d := sim.next_decision()) is not None:
        old, new = RULE(sim, d), agent(sim, d)
        trains = [sim.day.trains[k] for k in d.options]
        if old != new and len(d.options) == 2 and all(t.cls < 5 for t in trains):
            cost = option_costs(sim, d)
            if abs(cost[old] - cost[new]) >= 60:
                seen += 1
                right += cost[new] < cost[old]
                if story is None and all(d.ready) and trains[0].weight == trains[1].weight and cost[new] < cost[old] and 420 <= sim.t <= 1100 and card(sim, d) == new:
                    a, b = future(sim, d, old), future(sim, d, new)
                    late = lambda c: {k: c.lateness(k) for k in c.members}
                    la, lb = late(a), late(b)
                    moved = sorted((k for k in la if la[k] != lb[k]), key=lambda k: -abs(la[k] - lb[k]) * sim.day.trains[k].weight)[:6]
                    keep = list(dict.fromkeys([*d.options, *moved]))
                    u, v = w.res_name[d.res]
                    where = lambda s: place(w.stations[s]["code"], w.name[s])
                    line = {}
                    for name, c in (("old", a), ("new", b)):
                        line[name] = {str(k): [[here, ahead, enter, leave] for q, _, here, ahead, enter, leave in c.log if q == k] for k in keep}
                    places = {s for x in line.values() for legs in x.values() for leg in legs for s in leg[:2]} | {u, v}
                    story = {"minute": sim.t, "from": where(u), "to": where(v), "link": [u, v], "old": old, "new": new, "cost": cost, "ahead": AHEAD,
                             "trains": [{"k": k, "id": t.id, "name": called(t), "importance": t.weight, "behind": sim.signed(k), "due": max(0, sim.ready[k] - sim.t), "ready": r,
                                         "minutes": sim.run_time(k, sim.pos[k] + (sim.status[k] == RUN), sim.t), "points": [round(x, 1) for x in card.points(sim, k)]}
                                        for k, t, r in zip(d.options, trains, d.ready)],
                             "effect": [{"k": k, "id": sim.day.trains[k].id, "name": called(sim.day.trains[k]), "old": la[k], "new": lb[k], "weight": sim.day.trains[k].weight} for k in keep],
                             "legs": line, "places": {str(s): [*w.xy[s], where(s)] for s in places}}
        sim.apply(d, new)
    story |= {"day": SEED, "disagreements": seen, "agent_right": right}
    OUT.write_text(json.dumps(story, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print({k: v for k, v in story.items() if k not in ("legs", "places")})
