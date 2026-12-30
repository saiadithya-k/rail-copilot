"""Train the agent for the region in RAIL_REGION (south by default) by learning from 'what if' copies.

Each round:
1. play whole-state days with the current agent;
2. at some decisions, try EVERY option in a copy of the nearby area and note the delay;
3. teach the network to prefer the options that led to less delay;
4. test on validation days and keep the best version.

Step 2 uses the current agent to continue each copy, so every round starts from a better
player. This is called policy iteration with rollouts, a form of reinforcement learning.
Cyclone days are never used here: they are kept for the final test.
"""
import argparse
import random
import time
from pathlib import Path
from multiprocessing import Pool

import numpy as np
import torch

from railcopilot.net.policies import MODEL, N_IN, RULE, RLPolicy, features, option_costs, save_weights
from railcopilot.net.sim import NetSim, results, run_day
from railcopilot.net.world import make_day
from railcopilot.rl import Agent, pad

WEATHER, TRAFFIC = ["clear", "rain"], ["normal", "heavy"]


def policy_from(weights):
    if weights is None or isinstance(weights, str):
        return RULE
    return RLPolicy(weights)


def collect(job):
    seed, weights, share, horizon = job
    torch.set_num_threads(1)
    rng, policy = random.Random(seed), policy_from(weights)
    sim = NetSim(make_day(seed, rng.choice(WEATHER), rng.choice(TRAFFIC)))
    sim.keep_log = False
    xs, ms, cs = [], [], []
    while (d := sim.next_decision()) is not None:
        if rng.random() < share:
            cost = np.asarray(option_costs(sim, d, policy, horizon, forecast=False), np.float32)
            if cost.max() > cost.min():
                x, m = pad(features(sim, d))
                c = np.zeros(len(m), np.float32)
                c[:len(cost)] = cost - cost.min()
                xs.append(x); ms.append(m); cs.append(c)
        choice = policy(sim, d)
        if rng.random() < 0.05:                        # sometimes try something else, to see new situations
            choice = rng.randrange(len(d.options))
        sim.apply(d, choice)
    return np.stack(xs), np.stack(ms), np.stack(cs)


def test(job):
    seed, weights = job
    day = make_day(seed, WEATHER[seed % 2], TRAFFIC[(seed // 2) % 2])
    return results(run_day(day, policy_from(weights)))["weighted_delay"]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=12)
    ap.add_argument("--days", type=int, default=24, help="days per round")
    ap.add_argument("--share", type=float, default=0.05, help="share of decisions to study")
    ap.add_argument("--horizon", type=int, default=90)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--start", help="continue from a saved model, with small learning steps")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default=str(MODEL))
    args = ap.parse_args()
    torch.manual_seed(args.seed); torch.set_num_threads(1)
    valid = [500_000 + i for i in range(24)]
    agent, weights, data = Agent(n_in=N_IN), None, []
    if args.start:
        agent.load_state_dict(torch.load(args.start, weights_only=True))
        weights = {k: v.detach().clone() for k, v in agent.state_dict().items()}
    opt = torch.optim.Adam(agent.parameters(), lr=1e-3, weight_decay=1e-5)
    start = time.time()
    with Pool(args.workers) as pool:
        base = np.mean(pool.map(test, [(s, "rule") for s in valid]))
        print(f"validation, patient priority rule: {base:.0f}", flush=True)
        best = 1e18 if weights is None else np.mean(pool.map(test, [(s, weights) for s in valid]))
        if weights is not None:
            torch.save(weights, args.out)
            save_weights(weights, Path(args.out).with_suffix(".npz"))
            print(f"starting model: {best:.0f}", flush=True)
        for round in range(args.rounds):
            first = 1_000_000 + 100_000 * args.seed + (50_000 if args.start else 0) + round * args.days
            got = pool.map(collect, [(first + i, weights, args.share, args.horizon) for i in range(args.days)], chunksize=1)
            data = (data + [tuple(map(np.concatenate, zip(*got)))])[-3:]      # the last three rounds
            X, M, C = (torch.from_numpy(np.concatenate(z)) for z in zip(*data))
            C = C.clamp(max=300) / 30
            for g in opt.param_groups:
                g["lr"] = 1e-3 if round < args.rounds - 2 and not args.start else 3e-4
            for _ in range(25 if round == 0 and not args.start else 12):
                for idx in torch.randperm(len(X)).split(256):
                    p = torch.softmax(agent(X[idx], M[idx])[0], 1)
                    loss = (p * C[idx]).sum(1).mean()                         # expected extra delay
                    loss = loss + 0.01 * (p * torch.log(p + 1e-9)).sum(1).mean()
                    opt.zero_grad(); loss.backward()
                    torch.nn.utils.clip_grad_norm_(agent.parameters(), 1.0)
                    opt.step()
            weights = {k: v.detach().clone() for k, v in agent.state_dict().items()}
            score = np.mean(pool.map(test, [(s, weights) for s in valid]))
            mark = ""
            if score < best:
                best, mark = score, "  <- best, saved"
                torch.save(weights, args.out)
                save_weights(weights, Path(args.out).with_suffix(".npz"))
            print(f"{(time.time() - start) / 60:5.1f} min, round {round + 1}: {len(X)} studied decisions, "
                  f"validation {score:.0f} ({100 * (score / base - 1):+.1f}% vs rule){mark}", flush=True)
