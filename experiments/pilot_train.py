"""Independent seeded scenario labels. Never read the competition or evaluation CSVs."""

import json
from datetime import datetime, timedelta
from decimal import Decimal
from itertools import groupby
from random import Random

import networkx as nx
import numpy as np
import pandas as pd
import torch
from torch import nn

from trace_lite.features import features
from trace_lite.graph import Payment, add
from trace_lite.pilot import FILE, NAMES, encode, predict

START = datetime(2024, 1, 1)
SIZE = 800
DAYS = 400
SEED = 691073
WIDTH = [len(NAMES), 192, 96, 32, 1]


def day(i, shift=False):
    r = Random(SEED + i)
    start = START + timedelta(days=i)
    rows = []

    def pay(sec, a, b, v, kind, positive=0):
        p = Payment(
            str(len(rows)),
            pd.Timestamp(start + timedelta(seconds=sec)),
            str(a),
            str(b),
            Decimal(max(1, int(v))),
        )
        rows.append((p, kind, positive))

    users = list(range(r.randint(65, 235)))

    def background():
        a, b = r.sample(users, 2)
        if r.random() < 0.36:
            b = "store" + str(r.randrange(8 if not shift else 2))
        pay(
            r.randrange(86400),
            a,
            b,
            r.lognormvariate(10.6 if shift else 9.7, 1.26),
            "everyday",
        )

    for _ in range(340):
        background()
    # Overlapping histories, dormant accounts, legitimate lookalikes, varying amounts.
    for j in range(83):
        a, b, c, d = r.sample(users, 4)
        if r.random() < 0.37:
            b = f"new{j}"
        t = r.randint(500, 64000)
        v = r.lognormvariate(r.uniform(9.4, 13.6), 0.82)
        gap = r.randint(35, 7000 if shift else 3850)
        if r.random() < 0.42:
            gap = r.randint(4, 340)
        k = r.randrange(12)
        if k in (0, 1, 2, 3, 4, 5):
            pay(t, a, b, v, "deposit")
            if k in (0, 1):
                u = v * r.uniform(0.24 if shift else 0.36, 1.04)
                pay(t + gap, b, c, u, "relay", 1)
                if k == 1:
                    pay(
                        t + gap + r.randint(30, 2700),
                        c,
                        r.choice([a, d]),
                        u * r.uniform(0.65, 1),
                        "chain",
                        1,
                    )
            elif k == 2:
                pay(t + gap, b, a, v, "refund")
            elif k == 3:
                pay(
                    t + gap,
                    b,
                    c,
                    v * r.choice([1.0, 1.0, r.uniform(0.17, 1.4)]),
                    "rent",
                )
            elif k == 4:
                part = r.uniform(0.16, 0.71)
                pay(t + gap, b, c, v * part, "installment")
                pay(
                    t + gap + r.randint(15, 1500),
                    b,
                    d,
                    v * (1 - part) * r.uniform(0.72, 1.05),
                    "split",
                    1,
                )
            else:
                pay(t + gap, b, c, v * r.uniform(0.05, 0.29), "spend")
        elif k in (6, 7):
            n = r.randint(3, 9)
            step = r.randint(12, 1300)
            for idx, src in enumerate(
                r.sample([u for u in users if u not in (b, d)], n)
            ):
                pay(t + idx * step, src, b, v / n * r.uniform(0.82, 1.2), "pool")
            if k == 6:
                pay(t + n * step + gap, b, d, v * r.uniform(0.55, 1.05), "payout", 1)
            elif r.random() < 0.4:
                pay(t + n * step + gap, b, d, v, "group_purchase")
        elif k == 8:
            pay(t, a, c, v * 3, "equipment")
        elif k == 9:
            step = r.randint(5, 270)
            for m in range(r.randint(3, 7)):
                pay(
                    t + m * step,
                    b,
                    c,
                    v * r.uniform(0.96, 1.02),
                    "fragment" if m >= 2 else "initial",
                    int(m >= 2),
                )
        elif k == 10:
            step = r.randint(10, 800)
            for m, dst in enumerate(r.sample(users, 6)):
                pay(t + m * step, b, dst, v * r.uniform(0.8, 1.2), "salary")
        else:
            pay(t, a, b, v, "deposit")
            step = r.randint(12, 480)
            for m, dst in enumerate(r.sample([u for u in users if u not in (a, b)], 4)):
                pay(
                    t + gap + step * m,
                    b,
                    dst,
                    v * r.uniform(0.16, 0.27),
                    "scatter",
                    int(m >= 1),
                )
    if len(rows) > SIZE:
        raise ValueError("Increase SIZE")
    while len(rows) < SIZE:
        background()
    graph = nx.MultiDiGraph()
    for _, batch in groupby(
        sorted(rows, key=lambda row: row[0].timestamp), key=lambda row: row[0].timestamp
    ):
        batch = list(batch)
        for p, kind, label in batch:
            f, _ = features(graph, p, ("", "", ""))
            yield encode(p, f), label, kind
        for p, *_ in batch:
            add(graph, p)


def dataset(lo, hi, shift=False):
    x, y, k = zip(*(row for i in range(lo, hi) for row in day(i, shift)))
    print(lo, hi, len(y), sum(y), flush=True)
    return np.array(x), np.array(y), np.array(k)


def metrics(y, p):
    a = p >= 70
    tp = int(y[a].sum())
    positives = int(y.sum())
    hits = int(a.sum())
    return dict(
        n=len(y),
        positive=positives,
        alerts=hits,
        tp=tp,
        fp=hits - tp,
        fn=positives - tp,
        precision=round(tp / max(1, hits), 4),
        recall=round(tp / max(1, positives), 4),
    )


def fit(x, y, seed, epochs, valid=None):
    torch.manual_seed(seed)
    mean = x.mean(0)
    scale = np.maximum(x.std(0), 0.05)

    def tensor(v):
        return torch.tensor(np.clip((v - mean) / scale, -6, 6), dtype=torch.float32)

    train = tensor(x)
    truth = torch.tensor(y, dtype=torch.float32)
    layers = []
    for i, (a, b) in enumerate(zip(WIDTH, WIDTH[1:])):
        layers.append(nn.Linear(a, b))
        if i < 3:
            layers.extend([nn.ReLU(), nn.Dropout(0.16)])
    net = nn.Sequential(*layers)
    opt = torch.optim.AdamW(net.parameters(), lr=0.0018, weight_decay=0.015)
    loss = nn.BCEWithLogitsLoss()
    curve = []
    if valid is not None:
        vx = tensor(valid[0])
        vy = torch.tensor(valid[1], dtype=torch.float32)
    for epoch in range(epochs):
        net.train()
        for ix in torch.randperm(len(x)).split(1024):
            opt.zero_grad()
            loss(net(train[ix]).flatten(), truth[ix]).backward()
            opt.step()
        with torch.no_grad():
            net.eval()
            if valid is not None:
                curve.append(
                    [
                        float(loss(net(train).flatten(), truth)),
                        float(loss(net(vx).flatten(), vy)),
                    ]
                )
                print(epoch + 1, curve[-1], flush=True)
    params = dict(mean=mean, scale=scale)
    for i, layer in enumerate(net[::3]):
        params[f"w{i}"] = layer.weight.detach().double().numpy()
        params[f"b{i}"] = layer.bias.detach().double().numpy()
    with torch.no_grad():
        assert (
            np.max(
                abs(
                    predict(x[:4096], params)
                    - torch.sigmoid(net(train[:4096]).flatten()).numpy() * 100
                )
            )
            < 0.502
        )
    return params, curve


def main():
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    x, y, _ = dataset(0, 280)
    cut = 240 * SIZE
    _, curve = fit(x[:cut], y[:cut], SEED, 16, (x[cut:], y[cut:]))
    chosen = int(np.argmin(np.array(curve)[:, 1])) + 1
    model, _ = fit(x, y, SEED, chosen)
    replica, _ = fit(x, y, SEED + 1, chosen)
    # The final 30% is evaluated only after locking preprocessing, widths and epochs.
    test, target, kinds = dataset(280, DAYS)
    drift, labels, _ = dataset(DAYS, DAYS + 25, True)
    p = predict(test, model)
    q = predict(test, replica)
    info = dict(
        seed=SEED,
        columns=NAMES,
        widths=WIDTH,
        parameters=sum((a + 1) * b for a, b in zip(WIDTH, WIDTH[1:])),
        dates=[
            (START + timedelta(days=i)).date().isoformat()
            for i in (0, 240, 280, DAYS, DAYS + 25)
        ],
        epoch=chosen,
        train_validation_bce=curve,
        train=metrics(y, predict(x, model)),
        test=metrics(target, p),
        stability=metrics(target, q),
        disagree=float(np.mean((p >= 70) != (q >= 70))),
        stress=metrics(labels, predict(drift, model)),
        scenarios={
            k: metrics(target[kinds == k], p[kinds == k]) for k in sorted(set(kinds))
        },
    )
    np.savez_compressed(FILE, **model, names=NAMES, meta=json.dumps(info))
    print(json.dumps(info), flush=True)


if __name__ == "__main__":
    main()
