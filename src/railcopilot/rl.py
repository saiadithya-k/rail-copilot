"""The learning agent: PPO (a standard RL method) written out in plain PyTorch.

State   : a short list of numbers for each train that wants the block.
Action  : which of those trains gets the block (a train still on its way = wait for it).
Reward  : minus the rise in expected priority-weighted late minutes since the last choice.
Safety  : the agent only ever sees moves that already passed the safety checks.

One small network scores each option separately, with the same weights. So it does not
matter how many trains there are or in what order they are listed.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import torch
from torch import nn

from .policies import priority
from .scenario import make_day
from .sim import LOOKAHEAD, MAX_HOLD, Sim

MAX_OPTIONS = 8
MODEL = Path(__file__).resolve().parents[2] / "models" / "rl_agent.pt"
REWARD_SCALE = 50.0


def features(sim: Sim, d) -> np.ndarray:
    """One row per option. Uses only what the controller can know, never the hidden luck."""
    trains, day, t = sim.day.trains, sim.day, sim.t
    n = sim.last
    rows = []
    others = [k for k in sim.active if k not in d.options]
    for k, ready in zip(d.options, d.ready):
        train = trains[k]
        i = sim.pos[k] + (1 if sim.status[k] == sim.RUN else 0)
        here, ahead = train.path[i], train.path[i + 1]
        if ready:
            wait = 0
        elif sim.status[k] == sim.RUN:
            wait = max(0, sim.expect[k] + train.dwell[i] - t)
        else:
            wait = max(0, sim.ready[k] - t)
        run = sim.run_time(k, i, t)
        due = train.due_exit
        slack = due - sim.expected_exit(k)
        same = [o for o in others if trains[o].dn == train.dn]
        opposite = [o for o in others if trains[o].dn != train.dn]

        def gap(o):       # stations between this train and o, in the running direction
            p = trains[o].path[sim.pos[o]]
            return (p - here) if train.dn else (here - p)

        meets = [o for o in opposite if gap(o) > 0]
        behind = [o for o in same if gap(o) <= 0]
        rows.append([
            1.0 if ready else 0.0, wait / LOOKAHEAD, (run + wait) / 20,
            *[1.0 if train.cls == c else 0.0 for c in range(1, 6)], train.weight / 5,
            np.clip(slack / 60, -3, 3), 1.0 if slack < 0 else 0.0, np.clip(slack / 15, -1, 1),
            (n - i) / n, 1.0 if train.dn else 0.0,
            1.0 if sim.stopped[k] else 0.0, sim.held[k] / MAX_HOLD,
            min(60, max(0, t - sim.ready[k])) / 60 if ready else 0.0,
            1.0 if i == 0 else 0.0,
            sim.used[here] / sim.lines[here] if sim.is_inner(here) else 0.0,
            sim.used[ahead] / sim.lines[ahead] if sim.is_inner(ahead) else 0.0,
            len(meets) / 6, min((gap(o) for o in meets), default=n) / n,
            sum(trains[o].weight for o in meets if sim.lateness(o) > 0) / 15,
            len(behind) / 6, min((-gap(o) for o in behind), default=n) / n,
            sum(trains[o].weight for o in behind if sim.lateness(o) > 0) / 15,
            1.0 if day.fog.covers(d.block, t) else 0.0, len(sim.active) / 15,
        ])
    x = np.asarray(rows, dtype=np.float32)
    # Also show each option how it compares with the average of the rivals.
    return np.concatenate([x, x - x.mean(axis=0, keepdims=True)], axis=1)


N_FEATURES = 56


class Agent(nn.Module):
    def __init__(self, hidden: int = 96, n_in: int = N_FEATURES):
        super().__init__()
        self.body = nn.Sequential(nn.Linear(n_in, hidden), nn.Tanh(),
                                  nn.Linear(hidden, hidden), nn.Tanh())
        self.score = nn.Linear(2 * hidden, 1)
        self.value = nn.Sequential(nn.Linear(hidden, hidden), nn.Tanh(), nn.Linear(hidden, 1))

    def forward(self, x, mask):
        """x: [batch, options, features], mask: True where an option exists."""
        h = self.body(x) * mask.unsqueeze(-1)
        pool = h.sum(1) / mask.sum(1, keepdim=True)
        both = torch.cat([h, pool.unsqueeze(1).expand_as(h)], dim=-1)
        logits = self.score(both).squeeze(-1).masked_fill(~mask, -1e9)
        return logits, self.value(pool).squeeze(-1)


def pad(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    out = np.zeros((MAX_OPTIONS, x.shape[1]), np.float32)
    mask = np.zeros(MAX_OPTIONS, bool)
    out[:len(x)], mask[:len(x)] = x, True
    return out, mask


class RLPolicy:
    """Use a trained agent like any other dispatching method (always its best guess)."""
    def __init__(self, agent: Agent | None = None):
        if agent is None:
            agent = Agent()
            agent.load_state_dict(torch.load(MODEL, map_location="cpu", weights_only=True))
        self.agent = agent.eval()

    @torch.no_grad()
    def __call__(self, sim, d) -> int:
        x, m = pad(features(sim, d))
        logits, _ = self.agent(torch.from_numpy(x)[None], torch.from_numpy(m)[None])
        return int(logits.argmax())


class Envs:
    """Many railways side by side, so the network can answer them all in one go."""
    def __init__(self, count: int, new_day):
        self.new_day = new_day
        self.sims = [None] * count
        self.decisions = [None] * count
        self.costs = [0.0] * count
        for i in range(count):
            self._reset(i)

    def _reset(self, i):
        while True:
            sim = Sim(self.new_day())
            sim.keep_log = False
            d = sim.next_decision()
            if d is not None:
                break
        self.sims[i], self.decisions[i], self.costs[i] = sim, d, sim.cost()

    def observe(self):
        xs, ms = zip(*(pad(features(s, d)) for s, d in zip(self.sims, self.decisions)))
        return np.stack(xs), np.stack(ms)

    def step(self, actions):
        rewards, dones = [], []
        for i, a in enumerate(actions):
            sim = self.sims[i]
            sim.apply(self.decisions[i], int(a))
            d = sim.next_decision()
            cost = sim.cost()
            rewards.append(-(cost - self.costs[i]) / REWARD_SCALE)
            self.costs[i], self.decisions[i] = cost, d
            dones.append(d is None)
            if d is None:
                self._reset(i)
        return np.asarray(rewards, np.float32), np.asarray(dones, np.float32)


def evaluate(agent: Agent, days) -> float:
    from .sim import run_day
    policy = RLPolicy(agent)
    total = [run_day(day, policy).cost() for day in days]
    agent.train()
    return float(np.mean(total))
