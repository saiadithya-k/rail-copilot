"""Second step after train_team.py: keep a retrained zone agent only if whole validation days get better, then train the master on top.

On 40 validation days the retrained South Western (-0.3%) and South Coast (-0.6%) agents helped, the South Central one did not (+0.4%),
and the Southern one never improved. So two are new and two are the five-state agent, with the view over the border removed.
"""
import pickle
from pathlib import Path

import torch
import train_team as T
from railcopilot.net.policies import LAYERS, MODEL, save_weights
from railcopilot.net.team import TEAM, save_team

NEW = ("SWR", "SCOR")

if __name__ == "__main__":
    torch.set_num_threads(1); torch.manual_seed(0)
    start = torch.load(MODEL.with_name("south_agent.pt"), weights_only=True)
    got = pickle.loads((Path(__file__).resolve().parents[1] / "data/lessons/round0.pkl").read_bytes())
    zone_data, master_data = ([(*r, i) for i, day in enumerate(got) for r in day[n]] for n in (0, 1))
    first = T.fresh(start)
    T.learn(first, zone_data, master_data, .3)
    save_weights(T.weights(first["one"]), MODEL.with_name("south_agent_more.npz"))
    final, fit = T.fresh(start), T.fit
    for k in NEW:
        final[k].load_state_dict(first[k].state_dict())
    T.fit = lambda agent, X, M, C, keep, extra=None, **k: fit(agent, X, M, C, keep, extra, **k) if extra is not None else (0, 0)      # only the master learns now
    print("master, cost of a choice on days kept aside:", T.learn(final, zone_data, master_data, 0)["master"])
    save_team({k: T.weights(a) for k, a in final.items() if k != "one"}, TEAM)
