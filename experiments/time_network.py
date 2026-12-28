"""Rebuild local time classifier. Labels describe a simulation, never the jury file."""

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
from trace_lite.temporal import NAMES, WEIGHTS, infer, vector

SEED = 42051
START = datetime(2025, 3, 1, 12)
TRAIN, VALID, TEST = 90, 120, 150


def period(i):
    return START + timedelta(days=i)


WIDTHS = [len(NAMES), 128, 64, 32, 1]


def events(day, seed, shift=False):
    """Each batch has fresh synthetic accounts. Simulate intent before extracting any features."""
    rng = Random(seed)
    rows = []
    known_banks = {}

    def pay(sec, a, b, value, kind, label=0, watch=False):
        tm = pd.Timestamp(day + timedelta(seconds=int(sec)))

        def bank(account):
            return known_banks.setdefault(
                account, rng.choice(["Bank A", "Bank B", "Bank C", "Bank D"])
            )

        sb, rb = bank(a), bank(b)
        marked = watch or rng.random() < 0.035
        if rng.random() < 0.45:
            sb = ""
        if rng.random() < 0.45 and not marked:
            rb = ""
        p = Payment(
            f"{seed}-{len(rows)}",
            tm,
            f"{seed}-{a}",
            f"{seed}-{b}",
            Decimal(max(1, int(value))),
        )
        rows.append((p, (sb, rb, rb if marked else ""), kind, label))

    for i in range(130):
        amount = rng.lognormvariate(9.7 if not shift else 10.9, 1.1)
        pay(
            rng.randrange(86400),
            "client" + str(rng.randrange(25)),
            "store" + str(rng.randrange(2 if shift else 10)),
            amount,
            "shopping",
        )
    # Distinct intents can produce identical observations (rent / pass-through).
    for i in range(140):
        prefix = f"{i}-"
        a, b, c, d, e = [prefix + q for q in "abcde"]
        value = rng.randrange(2500, 1500000)
        t = rng.randrange(5000, 77200)
        gap = rng.randint(30 if not shift else 80, 1200 if not shift else 2000)
        k = rng.randrange(16)
        if k in (0, 1, 2):
            pay(t, a, b, value, "fund")
            pay(
                t + gap,
                b,
                c,
                value * rng.uniform(0.65 if shift else 0.72, 1),
                "pass",
                1,
            )
            if k == 2:
                pay(t + gap + 38, c, d, value * 0.72, "cascade", 1)
        elif k == 3:
            pay(t, a, b, value, "rent")
            pay(t + rng.randint(60, 3100), b, c, value, "rent")
        elif k == 4:
            pay(t, a, b, value, "fund")
            pay(t + rng.randrange(20, 120), b, c, value * 0.36, "part")
            pay(
                t + rng.randrange(130, 300 if not shift else 800),
                b,
                d,
                value * rng.uniform(0.44, 0.63),
                "split",
                1,
            )
        elif k == 5:
            pay(t, a, c, value, "fund")
            pay(t + rng.randint(25, 250), b, c, value * 0.45, "fan")
            pay(
                t + rng.randint(255, 300 if not shift else 500),
                c,
                d,
                value * 1.39,
                "merge",
                1,
            )
        elif k == 6:
            for n in range(5):
                pay(t + n * 300, a + str(n), b, value * 0.2, "group")
            for n in range(3):
                pay(
                    t + 1600 + 500 * n,
                    b,
                    c + str(n),
                    value * 0.32,
                    "group-spend",
                    int(n == 2),
                )
        elif k == 7:
            pay(t, a, b, value, "family")
            pay(t + rng.randint(5, 350), a, d, value * rng.uniform(0.5, 1.5), "family")
            pay(t + 360, a, c, value * 0.91, "family")
        elif k == 8:
            for j in range(4):
                pay(t - 4500 + 1100 * j, a, b, value * 0.05, "repeat")
            pay(t, a, e, value, "large")
        elif k == 9:
            pay(t, a, b, value, "refund")
            pay(t + gap, b, a, value, "refund")
        elif k == 10:
            pay(t, a, b, value, "fund")
            pay(
                t + rng.randint(60, 299),
                b,
                c,
                value * rng.uniform(0.4, 0.79),
                "bank-pass",
                1,
                True,
            )
        elif k == 11:
            pay(t, a, b, value, "fund")
            pay(t + gap, b, c, value * 0.95, "pass", 1)
            pay(
                t + gap * 2,
                c,
                a if i % 2 else d,
                value * 0.92,
                "loop" if i % 2 else "cascade",
                1,
            )
        elif k == 12:
            # Equally plausible group purchases and payouts; intent cannot be read from IDs.
            for j in range(6):
                pay(t + 280 * j, a + str(j), b, value / 6, "dues")
            risk = rng.random() < 0.65
            pay(
                t + 2400,
                b,
                c,
                value * 0.94,
                "payout" if risk else "purchase",
                int(risk),
            )
        elif k == 13:
            # Large legitimate payments, some to marked synthetic banks.
            pay(t, a, b, value * 2, "equipment", 0, i % 3 == 0)
        elif k == 14:
            pay(t, a, b, value, "fund")
            pay(t + gap, b, c, value * rng.uniform(0.41, 0.79), "fraction", 1)
        else:
            pay(t, a, c, value, "tickets")
            pay(t + gap, b, c, value, "tickets")
            pay(t + gap + 33, d, c, value, "tickets")
    return sorted(rows, key=lambda r: r[0].timestamp)


def batch(block):
    date = period(block)
    graph = nx.MultiDiGraph()
    xx = []
    yy = []
    kinds = []
    for _, rows in groupby(
        events(date, SEED + block, block >= VALID), key=lambda r: r[0].timestamp
    ):
        rows = list(rows)
        for t, banks, kind, label in rows:
            f, _ = features(graph, t, banks)
            xx.append(vector(t, f))
            yy.append(label)
            kinds.append(kind)
        for t, banks, *_ in rows:
            add(graph, t)
            graph[t.sender_account][t.receiver_account][t.transaction_id][
                "sender_bank"
            ] = banks[0]
    return xx, yy, kinds


def dataset(lo, hi):
    batches = [batch(i) for i in range(lo, hi)]
    x, y, kinds = (np.concatenate(a) for a in zip(*batches))
    print("period", lo, hi, len(y), int(sum(y)), flush=True)
    return x.astype("float64"), y, kinds


def summary(pred, y):
    hit = pred >= 70
    return dict(
        n=len(y),
        tp=int(y[hit].sum()),
        fp=int((1 - y[hit]).sum()),
        fn=int(y[~hit].sum()),
    )


def fit():
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    torch.manual_seed(SEED)
    x, y, _ = dataset(0, TRAIN)
    val, labels, _ = dataset(TRAIN, VALID)
    assert np.all(x.std(0) > 0), [name for name, v in zip(NAMES, x.std(0)) if not v]
    mean = x.mean(0)
    scale = np.maximum(x.std(0), 0.05)

    def normalized(v):
        return torch.tensor(np.clip((v - mean) / scale, -6, 6), dtype=torch.float32)

    train = normalized(x)
    truth = torch.tensor(y, dtype=torch.float32)
    layers = []
    for i, (a, b) in enumerate(zip(WIDTHS, WIDTHS[1:])):
        layers.append(nn.Linear(a, b))
        if i < 3:
            layers.extend([nn.ReLU(), nn.Dropout(0.18)])
    net = nn.Sequential(*layers)
    optim = torch.optim.AdamW(net.parameters(), lr=0.0015, weight_decay=0.01)
    criterion = nn.BCEWithLogitsLoss()
    best_loss = float("inf")
    for epoch in range(24):
        net.train()
        for ix in torch.randperm(len(train)).split(256):
            optim.zero_grad()
            loss = criterion(net(train[ix]).flatten(), truth[ix])
            loss.backward()
            optim.step()
        with torch.no_grad():
            net.eval()
            z = net(normalized(val)).flatten()
            loss = criterion(z, torch.tensor(labels, dtype=torch.float32)).item()
            if loss < best_loss:
                best_loss = loss
                chosen = epoch + 1
                best = {n: v.clone() for n, v in net.state_dict().items()}
    net.load_state_dict(best)
    params = dict(mean=mean, scale=scale)
    for i, layer in enumerate(net[::3]):
        params[f"w{i}"] = layer.weight.detach().double().numpy()
        params[f"b{i}"] = layer.bias.detach().double().numpy()
    test, target, kinds = dataset(VALID, TEST)
    pred = infer(test, params)
    with torch.no_grad():
        actual = torch.sigmoid(net(normalized(test)).flatten()).numpy() * 100
    assert abs(pred - actual).max() <= 0.501
    info = dict(
        seed=SEED,
        period_boundaries=[period(i).isoformat() for i in (0, TRAIN, VALID, TEST)],
        widths=WIDTHS,
        parameters=sum(p.numel() for p in net.parameters()),
        epochs=chosen,
        fit=summary(infer(x, params), y),
        selection=summary(infer(val, params), labels),
        holdout=summary(pred, target),
        scenarios={
            k: summary(pred[kinds == k], target[kinds == k]) for k in sorted(set(kinds))
        },
    )
    print(json.dumps(info, ensure_ascii=False), flush=True)
    np.savez_compressed(WEIGHTS, **params, names=NAMES, meta=json.dumps(info))


if __name__ == "__main__":
    fit()
