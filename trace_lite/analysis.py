"""One result object for the dashboard, graph, experiment and both exports."""

from dataclasses import dataclass
from itertools import groupby

import networkx as nx
import pandas as pd

from .data import read_csv
from .features import features
from .graph import Payment, Route, add, history
from .scoring import COLLECT, NONE, level, score
from .temporal import infer, vector


@dataclass
class Analysis:
    transactions: pd.DataFrame
    accounts: pd.DataFrame
    graph: nx.MultiDiGraph
    routes: list[Route]
    features: pd.DataFrame

    def ledger(self, account, incoming):
        ids = [p.transaction_id for p in history(self.graph, account, incoming)]
        return self.transactions.loc[ids]


def account_table(graph, transactions):
    records = []
    scores = transactions.to_dict("index")
    for account in sorted(graph):
        record = dict(account=account)
        evidence = []
        for inward, direction in ((False, "out"), (True, "in")):
            payments = history(graph, account, inward)
            peers = {
                p.sender_account if inward else p.receiver_account for p in payments
            }
            record.update(
                {
                    f"{direction}_n": len(payments),
                    f"{direction}_sum": sum(p.amount for p in payments),
                    f"{direction}_peers": tuple(sorted(peers)),
                }
            )
            for p in payments:
                tx = scores[p.transaction_id]
                raw = tx["risk_score"]
                # Receiving alone is weaker evidence, except recipient concentration.
                credit = inward and COLLECT not in tx["signals"]
                strength = raw * 3 // 5 if credit else raw
                label = "Входящая" if inward else "Исходящая"
                factor = " × 60%" if credit else ""
                reason = (
                    f"{label} {p.transaction_id} ({raw}{factor}). {tx['reasons'][0]}"
                )
                evidence.append((strength, reason))
        points, explanation = max(evidence, key=lambda e: e[0])
        records.append(
            dict(
                **record,
                risk_score=points,
                level=level(points),
                reasons=(explanation if points else NONE,),
            )
        )
    return pd.DataFrame(records).set_index("account", drop=False)


def analyze(
    payload: bytes, *, enhanced=True, mapping=None, experimental=False
) -> Analysis:
    if experimental and not enhanced:
        raise ValueError("Эксперимент требует временных признаков.")
    df = read_csv(payload, mapping=mapping)
    graph = nx.MultiDiGraph()
    inputs, observed, routes = [], [], []
    banks = {
        r.transaction_id: (r.sender_bank, r.receiver_bank, r.bank_note)
        for r in df.itertuples()
    }
    events = (
        Payment(*row) for row in df.iloc[:, :5].itertuples(index=False, name=None)
    )
    for _, group in groupby(events, key=lambda t: t.timestamp):
        batch = list(group)
        for t in batch:
            f, found = features(graph, t, banks[t.transaction_id] if enhanced else None)
            observed.append((t, f, found))
            if enhanced:
                inputs.append(vector(t, f))
            routes.extend(found)
        for t in batch:
            add(graph, t)
            graph[t.sender_account][t.receiver_account][t.transaction_id][
                "sender_bank"
            ] = banks[t.transaction_id][0]
    if enhanced:
        for (_, f, _), rank in zip(observed, infer(inputs)):
            f["network"] = int(rank)
    alerts = [score(*obs) for obs in observed]
    if experimental:
        from .pilot import apply_pilot

        apply_pilot(observed, alerts)
    all_features = [f for _, f, _ in observed]
    tx = pd.concat([df, pd.DataFrame(alerts)], axis=1).set_index(
        "transaction_id", drop=False
    )
    tx.attrs.update(df.attrs)
    return Analysis(
        tx,
        account_table(graph, tx),
        graph,
        routes,
        pd.DataFrame(all_features, index=tx.index),
    )
