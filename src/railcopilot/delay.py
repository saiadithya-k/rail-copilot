"""Delay prediction: how late will each train be when it leaves our section?

Three levels, from simple to complex, so we can see if complexity pays:
1. persistence  - "it stays as late as it is expected to be on a clear road"
2. boosted trees - looks at one train at a time, plus simple counts of its neighbours
3. GNN          - trains are dots, and lines join trains that can get in each other's way
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import torch
from torch import nn

from .sim import Sim

MODEL = Path(__file__).resolve().parents[2] / "models" / "delay_gnn.pt"
MAX_TRAINS = 24
NODE = 17
EDGE = 7


def snapshot(sim: Sim) -> dict | None:
    """Freeze the railway at one moment: trains on the line or due within 60 minutes."""
    trains, n, t = sim.day.trains, sim.last, sim.t
    ks = list(sim.active)
    k = sim.next_in
    while k < len(trains) and trains[k].entry <= t + 60:
        ks.append(k)
        k += 1
    ks = ks[:MAX_TRAINS]
    if not ks:
        return None
    place, x, now = [], [], []
    for k in ks:
        train = trains[k]
        i = sim.pos[k] + (1 if sim.status[k] == sim.RUN else 0)
        here = train.path[i]
        place.append(here)
        eta = sim.expected_exit(k)
        signed = eta - train.due_exit
        now.append(max(0, signed))
        foggy = sum(sim.day.fog.covers(min(a, b), t) for a, b in zip(train.path[i:], train.path[i + 1:]))
        x.append([np.clip(signed / 60, -3, 5), max(0, signed) / 60, (n - i) / n, train.rest[i] / 120,
                  *[1.0 if train.cls == c else 0.0 for c in range(1, 6)],
                  1.0 if train.dn else 0.0, 1.0 if sim.status[k] == sim.RUN else 0.0,
                  1.0 if sim.status[k] == sim.AWAY else 0.0, max(0, sim.ready[k] - t) / 60 if
                  sim.status[k] != sim.RUN else 0.0, foggy / n, sim.held[k] / 45,
                  1.0 if sim.day.fog.level != "none" else 0.0, len(ks) / 15])
    m = len(ks)
    edge = np.zeros((m, m, EDGE), np.float32)
    link = np.zeros((m, m), bool)
    for a, ka in enumerate(ks):
        for b, kb in enumerate(ks):
            if a == b:
                continue
            sign = 1 if trains[ka].dn else -1
            gap = (place[b] - place[a]) * sign          # + means b is in front of a
            meet = trains[ka].dn != trains[kb].dn
            if meet and gap < 0:
                continue                                # already passed each other
            link[a, b] = True
            when = sim.ready[kb] - sim.ready[ka]
            edge[a, b] = [1.0 if meet else 0.0, gap / n, abs(gap) / n,
                          (trains[kb].cls - trains[ka].cls) / 4, np.clip(when / 60, -2, 2),
                          now[b] / 60, 1.0 if trains[kb].cls < trains[ka].cls else 0.0]
    return {"trains": ks, "x": np.asarray(x, np.float32), "edge": edge, "link": link,
            "now": np.asarray(now, np.float32)}


def table_row(s: dict) -> np.ndarray:
    """The same facts squeezed into one flat row per train, for the boosted trees."""
    link = s["link"][..., None]
    meet = s["edge"][..., :1] > 0
    near = np.where(s["link"], s["edge"][..., 2], 9.0)
    parts = [s["x"], (link & meet).sum(1), (link & ~meet).sum(1),
             (link * meet * (s["edge"][..., 6:7])).sum(1),
             (link * meet * s["edge"][..., 5:6]).sum(1), (link * ~meet * s["edge"][..., 5:6]).sum(1),
             np.where(meet[..., 0], near, 9.0).min(1, keepdims=True),
             np.where(~meet[..., 0], near, 9.0).min(1, keepdims=True)]
    return np.concatenate(parts, axis=1).astype(np.float32)


class DelayGNN(nn.Module):
    """Each train collects messages from the trains it may meet, twice, then predicts."""
    def __init__(self, hidden: int = 64, rounds: int = 2):
        super().__init__()
        self.start = nn.Sequential(nn.Linear(NODE, hidden), nn.ReLU())
        self.message = nn.ModuleList(nn.Sequential(nn.Linear(2 * hidden + EDGE, hidden), nn.ReLU(),
                                                   nn.Linear(hidden, hidden), nn.ReLU()) for _ in range(rounds))
        self.update = nn.ModuleList(nn.Sequential(nn.Linear(3 * hidden, hidden), nn.ReLU())
                                    for _ in range(rounds))
        self.out = nn.Sequential(nn.Linear(hidden, hidden), nn.ReLU(), nn.Linear(hidden, 1))

    def forward(self, x, edge, link, now):
        h = self.start(x)
        n = x.shape[1]
        link = link.unsqueeze(-1)
        for message, update in zip(self.message, self.update):
            me = h.unsqueeze(2).expand(-1, -1, n, -1)
            you = h.unsqueeze(1).expand(-1, n, -1, -1)
            msg = message(torch.cat([me, you, edge], -1)) * link
            h = h + update(torch.cat([h, msg.sum(2) / 4, msg.max(2).values], -1))
        return torch.relu(now / 60 + self.out(h).squeeze(-1)) * 60     # learn the CHANGE


def collate(batch: list[dict]):
    m = max(len(s["trains"]) for s in batch)
    b = len(batch)
    x, e = np.zeros((b, m, NODE), np.float32), np.zeros((b, m, m, EDGE), np.float32)
    l, now = np.zeros((b, m, m), bool), np.zeros((b, m), np.float32)
    y, ok = np.zeros((b, m), np.float32), np.zeros((b, m), bool)
    for i, s in enumerate(batch):
        k = len(s["trains"])
        x[i, :k], e[i, :k, :k], l[i, :k, :k], now[i, :k], ok[i, :k] = s["x"], s["edge"], s["link"], s["now"], True
        if "y" in s:
            y[i, :k] = s["y"]
    return [torch.from_numpy(v) for v in (x, e, l, now, y, ok)]


class DelayPredictor:
    """Used by the dashboard."""
    def __init__(self):
        self.net = DelayGNN()
        self.net.load_state_dict(torch.load(MODEL, map_location="cpu", weights_only=True))
        self.net.eval()

    @torch.no_grad()
    def __call__(self, sim: Sim) -> dict[int, float]:
        s = snapshot(sim)
        if s is None:
            return {}
        x, e, l, now, _, _ = collate([s])
        return dict(zip(s["trains"], self.net(x, e, l, now)[0].tolist()))
