"""Train the master agent and the four zone agents by learning from 'what if' copies.

Everybody starts from the five-state agent. In each round the whole team plays days, and at some choices every option is tried:
  zone agents learn from the delay near the choice in the next 90 minutes;
  the master learns, only at choices with a train that soon crosses a zone border, from the delay within 220 km in the next 3 hours.
A single agent for all zones gets the same data and the same number of steps ("one"), so that a gain from the team
is not simply a gain from more training. Cyclone days are never used here.
"""
import argparse
import pickle
import random
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import torch

from railcopilot.net.policies import LAYERS, MODEL, RLPolicy, features, option_costs, save_weights
from railcopilot.net.sim import NetSim, results, run_day
from railcopilot.net.team import HALF, N_VIEW, TEAM, Team, both, look, master_input, pack, save_team, score
from railcopilot.net.world import make_day
from railcopilot.net.zones import ZONES
from railcopilot.rl import MAX_OPTIONS, Agent, pad

WEATHER, TRAFFIC = ["clear", "rain"], ["normal", "heavy"]
SHARE = {"SR": .018, "SWR": .09, "SCR": .06, "SCOR": .04}          # about the same number of lessons for every zone
MASTER_SHARE = .25
KEYS = [z.key for z in ZONES]


def collect(job):
    seed, nets = job
    torch.set_num_threads(1)
    rng, team = random.Random(seed), Team(nets)
    sim = NetSim(make_day(seed, rng.choice(WEATHER), rng.choice(TRAFFIC)))
    sim.keep_log = False
    zone_rows, master_rows = [], []

    def lesson(cost):
        c = np.zeros(MAX_OPTIONS, np.float32)
        c[:len(cost)] = np.asarray(cost, np.float32) - min(cost)
        return c

    while (d := sim.next_decision()) is not None:
        zone, x, facts = look(sim, d)
        if rng.random() < SHARE[KEYS[zone]]:
            cost = option_costs(sim, d, team, 90, forecast=False)
            if max(cost) > min(cost):
                a, m = pad(x)
                zone_rows.append((zone, a, pad(features(sim, d))[0], m, lesson(cost)))
        if facts is not None and rng.random() < MASTER_SHARE:
            cost = option_costs(sim, d, team, 180, forecast=False, radius=220)
            if max(cost) > min(cost):
                a, m = pad(x)
                f = np.zeros((MAX_OPTIONS, facts.shape[1]), np.float32)
                f[:len(facts)] = facts[:MAX_OPTIONS]
                master_rows.append((zone, a, f, m, lesson(cost)))
        choice = team(sim, d)
        if rng.random() < .04:
            choice = rng.randrange(len(d.options))
        sim.apply(d, choice)
    return zone_rows, master_rows


def test(job):
    seed, kind, nets = job
    policy = RLPolicy(nets) if kind == "one" else Team(nets, use_master=kind == "team")
    return results(run_day(make_day(seed, WEATHER[seed % 2], TRAFFIC[(seed // 2) % 2]), policy))["weighted_delay"]


def fit(agent, X, M, C, keep, extra=None, pull=0.0, lr=1e-4, epochs=40, anchor=0.0):
    """Small steps, and stop at the version that is best on the lessons kept aside (keep). Returns the gain there, in weighted minutes a choice."""
    X, M, C = torch.from_numpy(X), torch.from_numpy(M), torch.from_numpy(C).clamp(max=300) / 30
    extra = torch.zeros(M.shape) if extra is None else torch.from_numpy(extra)
    keep = torch.from_numpy(keep)
    learn = torch.nonzero(~keep).ravel()
    opt = torch.optim.Adam(agent.parameters(), lr=lr, weight_decay=1e-5)
    with torch.no_grad():
        first = torch.softmax(agent(X, M)[0] + extra, 1)

    def cost():                                              # what the picked options really cost, on the lessons kept aside
        with torch.no_grad():
            pick = (agent(X[keep], M[keep])[0] + extra[keep]).argmax(1)
            return 30 * C[keep].gather(1, pick[:, None]).mean().item()

    start = best = cost()
    state = {k: v.clone() for k, v in agent.state_dict().items()}
    for _ in range(epochs):
        for idx in learn[torch.randperm(len(learn))].split(256):
            s = agent(X[idx], M[idx])[0]
            p = torch.softmax(s + extra[idx], 1)
            loss = (p * C[idx]).sum(1).mean() + pull * (s.masked_fill(~M[idx], 0) ** 2).mean()
            loss = loss + anchor * (first[idx] * (torch.log(first[idx] + 1e-9) - torch.log(p + 1e-9))).sum(1).mean()      # do not forget what already works
            opt.zero_grad(); loss.backward()
            torch.nn.utils.clip_grad_norm_(agent.parameters(), 1.0)
            opt.step()
        if (now := cost()) < best - 1e-4:
            best, state = now, {k: v.clone() for k, v in agent.state_dict().items()}
    agent.load_state_dict(state)
    return start, best


def weights(agent):
    return {k: v.detach().numpy().copy() for k, v in agent.state_dict().items() if k in LAYERS}


def fresh(start):
    agents = {k: Agent(n_in=2 * HALF) for k in [*KEYS, "one"]}
    for a in agents.values():
        a.load_state_dict(start)
    agents["master"] = Agent(n_in=2 * N_VIEW)
    with torch.no_grad():
        agents["master"].score.weight.zero_(); agents["master"].score.bias.zero_()          # silent until it has learned something
    return agents


def learn(agents, zone_data, master_data, anchor):
    """Teach everybody from all lessons so far. Every fifth day is kept aside."""
    Z, day = (np.array([r[i] for r in zone_data]) for i in (0, 5))
    X, F, M, C = (np.stack([r[i] for r in zone_data]) for i in (1, 2, 3, 4))
    out = {}
    for n, key in enumerate(KEYS):
        at = Z == n
        out[key] = fit(agents[key], X[at], M[at], C[at], day[at] % 5 == 0, anchor=anchor)
    out["one"] = fit(agents["one"], F, M, C, day % 5 == 0, anchor=anchor)
    nets, inp, base = [pack(weights(agents[k])) for k in KEYS], [], []
    for zone, x, f, m, _, _ in master_data:
        n = int(m.sum())
        s = score(nets[zone], x[:n])
        g, b = np.zeros((len(m), 2 * N_VIEW), np.float32), np.zeros(len(m), np.float32)
        g[:n], b[:n] = master_input(s, f[:n]), s
        inp.append(g); base.append(b)
    M, C, day = np.stack([r[3] for r in master_data]), np.stack([r[4] for r in master_data]), np.array([r[5] for r in master_data])
    out["master"] = fit(agents["master"], np.stack(inp), M, C, day % 5 == 0, np.stack(base), pull=.003, lr=5e-4, epochs=80)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=1)
    ap.add_argument("--days", type=int, default=50)
    ap.add_argument("--anchor", type=float, default=.3)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--lessons", type=Path, default=Path(__file__).resolve().parents[1] / "data" / "lessons", help="folder that keeps the lessons, so learning can be repeated without playing again")
    args = ap.parse_args()
    torch.manual_seed(0); torch.set_num_threads(1)
    args.lessons.mkdir(exist_ok=True)
    start = torch.load(MODEL.with_name("south_agent.pt"), weights_only=True)
    agents = fresh(start)
    team = lambda: {k: weights(a) for k, a in agents.items() if k != "one"}
    valid, t0, best = [600_000 + i for i in range(16)], time.time(), {}
    zone_data, master_data = [], []
    with Pool(args.workers) as pool:
        first = None
        for round in range(args.rounds):
            jobs = [(3_000_000 + round * 1000 + i, team()) for i in range(args.days)]
            file = args.lessons / f"round{round}.pkl"
            if file.exists():
                got = pickle.loads(file.read_bytes())
            else:
                got = []
                for n, r in enumerate(pool.imap(collect, jobs, chunksize=1)):
                    got.append(r)
                    if n % 10 == 9:
                        print(f"{(time.time() - t0) / 60:5.1f} min  {n + 1} days played", flush=True)
                file.write_bytes(pickle.dumps(got))
            for i, (a, b) in enumerate(got):
                zone_data += [(*r, i) for r in a]
                master_data += [(*r, i) for r in b]
            told = learn(agents, zone_data, master_data, args.anchor)
            print(f"{(time.time() - t0) / 60:5.1f} min  round {round + 1}: {len(zone_data)} zone lessons, {len(master_data)} master lessons. Cost of a choice on days kept aside: "
                  + ", ".join(f"{k} {a:.2f} -> {b:.2f}" for k, (a, b) in told.items()), flush=True)
            if first is None:
                first = np.array(pool.map(test, [(s, "one", {k: v.numpy() for k, v in start.items()}) for s in valid], chunksize=1)).mean()
            line = f"{(time.time() - t0) / 60:5.1f} min  whole days, compared with the agent before:"
            for kind in ("one", "zones", "team"):
                nets = weights(agents["one"]) if kind == "one" else team()
                gain = 100 * (np.array(pool.map(test, [(s, kind, nets) for s in valid], chunksize=1)).mean() / first - 1)
                line += f" {kind} {gain:+.2f}%"
                if gain < best.get(kind, 1e9):
                    best[kind] = gain
                    save_weights(nets, MODEL.with_name("south_agent_more.npz")) if kind == "one" else save_team(nets, TEAM) if kind == "team" else None
                    line += "*"
            print(line, flush=True)
