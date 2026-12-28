"""Replay the frozen application on labelled synthetic journals only.

Run with python -m experiments.check_time. No training or writes to results.csv.
The archived external CSVs are development controls, not independent jury labels.
"""

import csv
import json
from collections import Counter
from io import StringIO

import pandas as pd

from trace_lite.analysis import analyze
from trace_lite.data import DEMO
from trace_lite.scoring import score
from trace_lite.temporal import weights

from .time_network import SEED, TEST, VALID, events, period


def replay(raw, labels):
    base = analyze(raw, enhanced=False)
    r = analyze(raw)
    y = labels.loc[r.transactions.index]
    assert len(y) == len(r.transactions) == len(labels)
    paths = {}
    for route in r.routes:
        paths.setdefault(route.ids[-1], []).append(route)
    unassisted = []
    features = r.features.to_dict("index")
    for tx in r.transactions.itertuples():
        t = r.graph[tx.sender_account][tx.receiver_account][tx.transaction_id][
            "payment"
        ]
        f = dict(features[t.transaction_id], network=0)
        f["median_out"] = None if pd.isna(f["median_out"]) else f["median_out"]
        unassisted.append(score(t, f, paths.get(t.transaction_id, []))["risk_score"])
    scores = {
        "original": base.transactions.risk_score,
        "expanded": pd.Series(unassisted, index=y.index),
        "network": r.features.network,
        "application": r.transactions.risk_score,
    }
    counts = Counter(
        n=len(y),
        positive=int(y.sum()),
        changed_by_network=int((scores["application"] != scores["expanded"]).sum()),
    )
    for name, points in scores.items():
        alarm = points >= 70
        counts[name + "_tp"] = int(y[alarm].sum())
        counts[name + "_fp"] = int((1 - y[alarm]).sum())
        counts[name + "_fn"] = int(y[~alarm].sum())
    return counts


def simulation(i):
    block = events(period(i), SEED + i, True)
    journal = StringIO()
    out = csv.writer(journal)
    out.writerow(
        "id,datetime,from,to,value,sender_bank,receiver_bank,receiver_bank_watch".split(
            ","
        )
    )
    labels = {}
    for p, (sb, rb, flag), _, label in block:
        out.writerow(
            [
                p.transaction_id,
                p.timestamp,
                p.sender_account,
                p.receiver_account,
                p.amount,
                sb,
                rb,
                int(bool(flag)),
            ]
        )
        labels[p.transaction_id] = label
    return replay(journal.getvalue().encode(), pd.Series(labels))


if __name__ == "__main__":
    for path in sorted((DEMO.parent / "validation").glob("*.csv")):
        labels = (
            pd.read_csv(DEMO.parents[1] / "reports" / (path.stem + "_labels.csv"))
            .set_index("transaction_id")
            .label
        )
        print(path.name, json.dumps(replay(path.read_bytes(), labels)), flush=True)
    hold = Counter()
    for i in range(VALID, TEST):
        hold.update(simulation(i))
    summary = json.loads(str(weights()["meta"]))["holdout"]
    assert all(
        hold["network_" + field] == summary[field] for field in ("tp", "fp", "fn")
    )
    print("simulation_holdout", json.dumps(hold), flush=True)
    fresh = Counter()
    for i in range(TEST, TEST + 10):
        fresh.update(simulation(i))
    print("additional_10_days", json.dumps(fresh))
    # New days held aside until all scoring rules were fixed.
    final = Counter()
    for i in range(TEST + 10, TEST + 30):
        final.update(simulation(i))
    print("final_20_days", json.dumps(final))
