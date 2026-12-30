"""Train and test the delay predictors on simulated days run by the priority rule."""
import argparse
import json
import random
from pathlib import Path

import numpy as np
import torch
from sklearn.ensemble import HistGradientBoostingRegressor
from torch import nn

from railcopilot.delay import MODEL, DelayGNN, collate, snapshot, table_row
from railcopilot.policies import priority
from railcopilot.scenario import make_day
from railcopilot.sim import Sim

ROOT = Path(__file__).resolve().parents[1]


def collect(first_seed, days, fogs):
    out = []
    for i in range(days):
        day = make_day(first_seed + i, fogs[i % len(fogs)], ["normal", "heavy"][(i // len(fogs)) % 2])
        sim, snaps, next_t = Sim(day), [], 30
        while (d := sim.next_decision()) is not None:
            if sim.t >= next_t:                       # one picture about every 30 minutes
                if (s := snapshot(sim)) is not None:
                    snaps.append(s)
                next_t = sim.t + 30
            sim.apply(d, priority(sim, d))
        late = np.asarray([max(0, e - t.due_exit) for e, t in zip(sim.exit, day.trains)], np.float32)
        for s in snaps:
            s["y"] = late[s["trains"]]
        out += snaps
    return out


def score(pred, y):
    return {"mae": round(float(np.abs(pred - y).mean()), 2),
            "rmse": round(float(np.sqrt(((pred - y) ** 2).mean())), 2)}


def predict(net, data):
    net.eval()
    out = []
    with torch.no_grad():
        for i in range(0, len(data), 256):
            x, e, l, now, _, ok = collate(data[i:i + 256])
            out.append(net(x, e, l, now)[ok].numpy())
    return np.concatenate(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=1200)
    ap.add_argument("--epochs", type=int, default=30)
    args = ap.parse_args()
    torch.manual_seed(0); random.seed(0); torch.set_num_threads(1)
    MODEL.parent.mkdir(exist_ok=True)
    train = collect(3_000_000, args.days, ["none", "light"])
    valid = collect(3_500_000, 80, ["none", "light"])
    tests = {"seen weather (none, light fog)": collect(0, 100, ["none", "light"]),
             "dense fog (never trained on)": collect(100, 100, ["dense"])}
    flat = lambda data: (np.concatenate([table_row(s) for s in data]), np.concatenate([s["y"] for s in data]))
    X, Y = flat(train)
    now = np.concatenate([s["now"] for s in train])
    print(f"training pictures {len(train)}, train rows {len(Y)}", flush=True)
    trees = HistGradientBoostingRegressor(loss="absolute_error", max_iter=400, learning_rate=0.06,
                                          early_stopping=True, random_state=0).fit(X, Y - now)

    net = DelayGNN()
    opt = torch.optim.Adam(net.parameters(), lr=2e-3)
    plan = torch.optim.lr_scheduler.CosineAnnealingLR(opt, args.epochs)
    vy, best = np.concatenate([s["y"] for s in valid]), 1e9
    for epoch in range(args.epochs):
        net.train(); random.shuffle(train)
        for i in range(0, len(train), 64):
            x, e, l, nw, y, ok = collate(train[i:i + 64])
            loss = nn.functional.l1_loss(net(x, e, l, nw)[ok], y[ok])
            opt.zero_grad(); loss.backward(); opt.step()
        plan.step()
        mae = score(predict(net, valid), vy)["mae"]
        if mae < best:
            best = mae
            torch.save(net.state_dict(), MODEL)
        print(f"epoch {epoch + 1}: validation MAE {mae}", flush=True)
    net.load_state_dict(torch.load(MODEL, weights_only=True))

    report = {}
    for name, data in tests.items():
        x, y = flat(data)
        nw = np.concatenate([s["now"] for s in data])
        report[name] = {"rows": len(y), "persistence": score(nw, y),
                        "boosted trees": score(np.maximum(0, nw + trees.predict(x)), y),
                        "GNN": score(predict(net, data), y)}
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results" / "delay_prediction.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
