"""Frozen cross-journal evaluation on new synthetic *events*, not jury labels.

Make the scenario and label before computing features. Each journal has a
different account namespace and a fresh history. Ordinary and unusual payments
may deliberately look similar, even when their scenario labels differ.
"""

import csv
import json
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from random import Random

import numpy as np
import pandas as pd

from trace_lite.analysis import analyze
from trace_lite.data import COLUMNS, DEMO
from trace_lite.export import results_csv

from .neural import reload_error
from .protocol import FEATURES, hybrid, matrix, rank
from .train import Forest, canonical

OUT = Path("reports")
JOURNALS = DEMO.parent / "validation"
SETS = (("everyday", 28411, 1), ("mixed", 41921, 11), ("shift", 92057, 21))


def generate(name, seed, day):
    rng = Random(seed)
    start = datetime(2026, 12, day)
    events = []

    def add(minute, a, b, amount, scenario, truth=0):
        # Labels describe the simulated purpose, never a predicate on score.
        ts = (start + timedelta(minutes=minute, seconds=rng.randrange(60))).isoformat(sep=" ")
        row = [
            f"{name}_{len(events):05}",
            ts,
            f"{name[0]}_{a}",
            f"{name[0]}_{b}",
            int(amount),
            rng.choice(["mobile", "web", "atm"]),
            rng.choice(["Актобе", "Астана", "Алматы"]),
            rng.randint(1, 2500),
        ]
        events.append((row, scenario, truth))

    # Everyday retail payments, a dense merchant pool in the shift journal.
    scale = 5 if name == "shift" else 1
    for i in range(720):
        payer = rng.randrange(90 if scale == 1 else 40)
        payee = rng.randrange(110 if scale == 1 else 9)
        when = rng.randrange(8) * 1440 + rng.randrange(6 * 60, 23 * 60)
        value = int(rng.lognormvariate(9.12, 0.76)) * scale
        add(when, f"payer{payer}", f"shop{payee}", value, "Розница")
    for k in range(20):
        add(
            7 * 1440 + random_minute(rng),
            f"payer{k}",
            f"dealer{k}",
            rng.randrange(450000, 3500000),
            "Крупная покупка",
        )
    for k in range(7):
        # Deliberately legitimate transfers that resemble a pass-through.
        t = rng.randrange(7 * 1440)
        amount = rng.randrange(8000, 280000)
        add(t, f"tenant{k}", f"flat{k}", amount, "Доля аренды")
        add(t + rng.randrange(12, 42), f"flat{k}", f"owner{k}", amount, "Оплата аренды")
    if name != "everyday":
        for k in range(12):
            t = rng.randrange(7 * 1440)
            amount = rng.randrange(20000, 760000)
            # Slower movement, parts and longer links in the shifted regime.
            pause = rng.randrange(5, 46) if scale == 1 else rng.randrange(35, 161)
            part = rng.uniform(0.83, 0.99) if scale == 1 else rng.uniform(0.58, 0.99)
            next_amount = int(amount * part)
            add(t, f"source{k}", f"mid{k}", amount, "Начало маршрута")
            add(t + pause, f"mid{k}", f"relay{k}", next_amount, "Пересылка", 1)
            add(
                t + pause + rng.randrange(5, 40),
                f"relay{k}",
                f"exit{k}",
                int(next_amount * 0.95),
                "Продолжение маршрута",
                1,
            )
        for k in range(6):
            t = rng.randrange(6 * 1440)
            pending = 0
            for j in range(6):
                value = rng.randrange(12000, 49000)
                add(t + 80 * j, f"member{k}_{j}", f"fund{k}", value, "Взнос")
                pending += value
            if name == "mixed":
                add(t + 560, f"fund{k}", f"recipient{k}", int(pending * 0.94), "Одиночный вывод", 1)
            else:
                for j in range(3):
                    add(
                        t + 560 + j * 80,
                        f"fund{k}",
                        f"recipient{k}_{j}",
                        int(pending * 0.31),
                        "Вывод по частям",
                        1,
                    )
    rng.shuffle(events)
    return events


def random_minute(rng):
    return rng.randrange(7 * 60, 19 * 60)


def prepare():
    JOURNALS.mkdir(parents=True, exist_ok=True)
    for name, seed, day in SETS:
        events = generate(name, seed, day)
        with (JOURNALS / f"{name}.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(COLUMNS)
            w.writerows(row for row, _, _ in events)
        with (OUT / f"{name}_labels.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["transaction_id", "scenario", "label"])
            w.writerows((row[0], purpose, truth) for row, purpose, truth in events)


def summary(tag, method, df):
    flagged = df[method] >= 70
    yes = df.label.eq(1)
    tp, fp, fn = [int(s.sum()) for s in [flagged & yes, flagged & ~yes, ~flagged & yes]]
    return dict(
        journal=tag,
        method=method,
        n=len(df),
        positive=int(yes.sum()),
        alerts=int(flagged.sum()),
        tp=tp,
        fp=fp,
        fn=fn,
        tn=int((~flagged & ~yes).sum()),
        rate=round(float(flagged.mean()), 4),
        precision=round(tp / (tp + fp), 4) if tp + fp else None,
        recall=round(tp / (tp + fn), 4) if tp + fn else None,
    )


def run():
    import torch

    torch.set_num_threads(1)
    prepare()
    # Reproduce the fixed forest from ONLY the original 600-row fit prefix;
    # reuse the exact saved autoencoder, scaler and calibration.
    config = json.loads((OUT / "config.json").read_text())
    spec = config["windows"][-1]
    assert config["features"] == FEATURES and config["trees"] == 160 and config["seeds"][0] == 42
    end = spec["periods"][0]["n"]
    base = analyze(DEMO.read_bytes(),enhanced=False)
    assert end == 600 and results_csv(base) == Path("results.csv").read_bytes()
    x = matrix(base, end).to_numpy()
    train = canonical(x[:end], base.transactions.timestamp.iloc[:end])
    model = Forest(spec["IF_samples"], config["seeds"][0]).fit(train)
    ref = model.raw(train)
    snapshot = OUT / "autoencoder.npz"
    with np.load(snapshot, allow_pickle=False) as z:
        errors = z["train_error"]
        parameters = sum(z[key].size for key in z.files if key.startswith("net."))
    shadow = pd.read_csv(OUT / "scores.csv").iloc[end:]
    assert np.array_equal(rank(model.raw(x[end:]), ref), shadow.forest.to_numpy())
    assert np.array_equal(
        rank(reload_error(snapshot, x[end:]), errors), shadow.autoencoder.to_numpy()
    )
    diagnostics = dict(
        fit=end,
        features=len(FEATURES),
        seed=42,
        trees=160,
        samples=spec["IF_samples"],
        neurons=spec["AE_z"],
        parameters=parameters,
        threshold=70,
        AE_train_mse=float(errors.mean()),
        AE_validation_mse=float(reload_error(snapshot, x[600:800]).mean()),
        AE_holdout_mse=float(reload_error(snapshot, x[800:]).mean()),
        journals=[],
    )
    summary_rows = []
    all_results = []
    for tag, seed, day in SETS:
        r = analyze((JOURNALS / f"{tag}.csv").read_bytes(),enhanced=False)
        tx = r.transactions
        assert tx.timestamp.min() > base.transactions.timestamp.max()
        assert set(r.accounts.index).isdisjoint(base.accounts.index)
        assert set(tx.index).isdisjoint(base.transactions.index)
        ext = matrix(r, 0, reference=spec["fallback_median"]).to_numpy()
        ft = rank(model.raw(ext), ref)
        ae = reload_error(snapshot, ext)
        flag = tx.risk_score.to_numpy()
        scores = pd.DataFrame(
            {
                "transaction_id": tx.transaction_id.to_numpy(),
                "rules": flag,
                "forest": ft,
                "hybrid": hybrid(flag, ft, tx.flow_points.to_numpy()),
                "autoencoder": rank(ae, errors),
            }
        )
        labels = pd.read_csv(OUT / f"{tag}_labels.csv")
        df = scores.merge(labels, how="left", on="transaction_id", validate="1:1")
        assert len(labels) == len(df) == len(tx) and not df.isna().any().any()
        df.insert(0, "journal", tag)
        all_results.append(df)
        diagnostics["journals"].append(
            dict(
                name=tag,
                seed=seed,
                start=str(tx.timestamp.min()),
                end=str(tx.timestamp.max()),
                operations=len(df),
                accounts=len(r.accounts),
                AE_mse=float(ae.mean()),
                alerts_by_trigger=Counter(signal for t in tx.itertuples() for signal in t.signals),
            )
        )
        for method in ("rules", "forest", "hybrid", "autoencoder"):
            summary_rows.append(summary(tag, method, df))
    pd.concat(all_results, ignore_index=True).to_csv(OUT / "external_scores.csv", index=False)
    summary_table = pd.DataFrame(summary_rows)
    summary_table.to_csv(OUT / "external_metrics.csv", index=False)
    (OUT / "external.json").write_text(json.dumps(diagnostics, indent=2, ensure_ascii=False) + "\n")
    print(summary_table.to_string(index=False))
    print(parameters, "trainable weights and biases; original 400 post-fit scores reproduced")


if __name__ == "__main__":
    run()
