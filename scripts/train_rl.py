"""Train the RL agent. Step 1: copy a teacher. Step 2: improve by trial and error (PPO).

Training days use seeds from 1,000,000 up, and never include dense fog.
Validation days (to pick the best version) use seeds 500,000 up.
Test days (seeds 0 to 999) are never touched here.
"""
import argparse
import random
import time

import numpy as np
import torch
from torch import nn

from railcopilot.policies import Lookahead, priority
from railcopilot.rl import MODEL, Agent, Envs, evaluate, features, pad
from railcopilot.scenario import make_day
from railcopilot.sim import Sim, run_day

FOG, TRAFFIC = ["none", "light"], ["normal", "heavy"]


def copy_teacher(agent, teacher, days, epochs=15):
    xs, ms, ys = [], [], []
    for i in range(days):
        sim = Sim(make_day(2_000_000 + i, FOG[i % 2], TRAFFIC[(i // 2) % 2]))
        while (d := sim.next_decision()) is not None:
            a = teacher(sim, d)
            x, m = pad(features(sim, d))
            xs.append(x); ms.append(m); ys.append(a)
            sim.apply(d, a)
    x, m, y = torch.tensor(np.stack(xs)), torch.tensor(np.stack(ms)), torch.tensor(ys)
    opt = torch.optim.Adam(agent.parameters(), lr=1e-3)
    for _ in range(epochs):
        for idx in torch.randperm(len(y)).split(256):
            loss = nn.functional.cross_entropy(agent(x[idx], m[idx])[0], y[idx])
            opt.zero_grad(); loss.backward(); opt.step()
    acc = (agent(x, m)[0].argmax(1) == y).float().mean().item()
    print(f"copied teacher: {len(y)} choices, agrees {acc:.0%}", flush=True)


# Why gamma = 1.0 (no discount)? Our steps are decisions, not minutes. With gamma < 1 the
# agent can make later delay look cheaper just by asking to wait more often, because every
# wait adds a step. Our first long run used 0.99, and it got much worse after a good start.
def ppo(agent, valid, minutes, out, envs=32, steps=128, lr=3e-4, gamma=1.0, lam=0.95, kl_limit=0.02):
    seed = iter(range(1_000_000, 2_000_000))
    rng = random.Random(0)
    env = Envs(envs, lambda: make_day(next(seed), rng.choice(FOG), rng.choice(TRAFFIC)))
    opt = torch.optim.Adam(agent.parameters(), lr=lr)
    best, start, it = evaluate(agent, valid), time.time(), 0
    torch.save(agent.state_dict(), out)
    print(f"start: validation {best:.0f}", flush=True)
    history = [(0.0, best)]
    while (used := (time.time() - start) / 60) < minutes:
        for g in opt.param_groups:
            g["lr"] = lr * max(0.1, 1 - used / minutes)
        X, M, A, L, V, R, D = [], [], [], [], [], [], []
        for _ in range(steps):
            x, m = map(torch.from_numpy, env.observe())
            with torch.no_grad():
                logits, v = agent(x, m)
                dist = torch.distributions.Categorical(logits=logits)
                a = dist.sample()
            r, done = env.step(a.numpy())
            for box, item in zip((X, M, A, L, V, R, D), (x, m, a, dist.log_prob(a), v,
                                                       torch.from_numpy(r), torch.from_numpy(done))):
                box.append(item)
        with torch.no_grad():
            x, m = map(torch.from_numpy, env.observe())
            nxt = agent(x, m)[1]
        adv, run = [None] * steps, torch.zeros(envs)
        for t in reversed(range(steps)):               # GAE: how much better than expected?
            delta = R[t] + gamma * nxt * (1 - D[t]) - V[t]
            run = delta + gamma * lam * (1 - D[t]) * run
            adv[t], nxt = run, V[t]
        X, M, A, L, V, adv = (torch.stack(b).flatten(0, 1) for b in (X, M, A, L, V, adv))
        target = adv + V
        adv = (adv - adv.mean()) / (adv.std() + 1e-6)
        frozen = it < 8                                # first teach only the value part
        for _ in range(4):
            with torch.no_grad():                      # stop if the agent has moved too far
                now = torch.distributions.Categorical(logits=agent(X, M)[0]).log_prob(A)
                if (L - now).mean() > kl_limit:
                    break
            for idx in torch.randperm(len(A)).split(512):
                logits, v = agent(X[idx], M[idx])
                dist = torch.distributions.Categorical(logits=logits)
                ratio = (dist.log_prob(A[idx]) - L[idx]).exp()
                gain = torch.min(ratio * adv[idx], ratio.clamp(0.85, 1.15) * adv[idx]).mean()
                loss = 0.5 * nn.functional.smooth_l1_loss(v, target[idx])
                if not frozen:
                    loss = loss - gain - 0.003 * dist.entropy().mean()
                opt.zero_grad(); loss.backward()
                if frozen:                             # protect what was copied
                    for p in [*agent.body.parameters(), *agent.score.parameters()]:
                        p.grad = None
                nn.utils.clip_grad_norm_(agent.parameters(), 0.5)
                opt.step()
        it += 1
        if it % 10 == 0:
            score = evaluate(agent, valid)
            history.append((used, score))
            mark = ""
            if score < best:
                best, mark = score, "  <- best, saved"
                torch.save(agent.state_dict(), out)
            print(f"{used:5.1f} min, round {it}: validation {score:.0f}{mark}", flush=True)
    return best, history


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--minutes", type=float, default=30)
    ap.add_argument("--teacher", choices=["priority", "lookahead", "none"], default="lookahead")
    ap.add_argument("--teacher-days", type=int, default=400)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default=str(MODEL))
    ap.add_argument("--start", help="continue from a saved model instead of copying a teacher")
    ap.add_argument("--gamma", type=float, default=1.0)
    ap.add_argument("--lr", type=float, default=1e-4)
    args = ap.parse_args()
    random.seed(args.seed); np.random.seed(args.seed); torch.manual_seed(args.seed)
    torch.set_num_threads(1)   # small network: one thread is fastest
    MODEL.parent.mkdir(exist_ok=True)
    valid = [make_day(500_000 + i, FOG[i % 2], TRAFFIC[(i // 2) % 2]) for i in range(80)]
    for name, p in (("priority", priority), ("look-ahead", Lookahead())):
        print(f"validation, {name}: {np.mean([run_day(d, p).cost() for d in valid]):.0f}", flush=True)
    agent = Agent()
    copied = MODEL.with_name("copied_teacher.pt")
    if args.start:
        agent.load_state_dict(torch.load(args.start, weights_only=True))
    elif args.teacher != "none":
        copy_teacher(agent, priority if args.teacher == "priority" else Lookahead(), args.teacher_days)
        torch.save(agent.state_dict(), copied)
        print(f"after copying: validation {evaluate(agent, valid):.0f}", flush=True)
    best, history = ppo(agent, valid, args.minutes, args.out, lr=args.lr, gamma=args.gamma)
    print(f"best validation {best:.0f}")
