"""Directed payments and causal backward search for paths that end now."""

from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal

import networkx as nx
import pandas as pd

PAIR, CASCADE, LOOP = "Транзит", "Каскад", "Замкнутый маршрут"


@dataclass(frozen=True)
class Payment:
    transaction_id: str
    timestamp: pd.Timestamp
    sender_account: str
    receiver_account: str
    amount: Decimal


@dataclass(frozen=True)
class Route:
    kind: str
    steps: tuple[Payment, ...]

    @property
    def ids(self):
        return tuple(t.transaction_id for t in self.steps)

    @property
    def accounts(self):
        return (self.steps[0].sender_account,) + tuple(t.receiver_account for t in self.steps)


def add(graph, t):
    graph.add_edge(
        t.sender_account,
        t.receiver_account,
        key=t.transaction_id,
        transaction_id=t.transaction_id,
        amount=t.amount,
        timestamp=t.timestamp,
        payment=t,
    )


def history(graph, account, incoming):
    if account not in graph:
        return []
    view = graph.in_edges if incoming else graph.out_edges
    return sorted(
        (e for _, _, e in view(account, data="payment")),
        key=lambda p: (p.timestamp, p.amount, p.transaction_id),
    )


def recent(events, when, hours):
    start = when - timedelta(hours=hours)
    return [p for p in events if start <= p.timestamp < when]


def matches(prev, t):
    return 4 * prev.amount <= 5 * t.amount <= 5 * prev.amount


def paths_ending_at(graph, t, incoming):
    """Only earlier edges exist in graph. Candidate paths do not prove financing."""
    a, b = t.sender_account, t.receiver_account
    if a == b:
        return
    for prev in recent(incoming, t.timestamp, 24):
        c = prev.sender_account
        if c in (a, b) or not matches(prev, t):
            continue
        fast = (t.timestamp - prev.timestamp).total_seconds() <= 3600
        if fast:
            yield Route(PAIR, (prev, t))
        for first in recent(history(graph, c, True), t.timestamp, 24):
            if first.timestamp >= prev.timestamp or not matches(first, prev):
                continue
            d = first.sender_account
            if d == b and t.amount * 10 >= first.amount * 9:
                yield Route(LOOP, (first, prev, t))
            if (
                fast
                and d not in (a, b, c)
                and (prev.timestamp - first.timestamp).total_seconds() <= 3600
            ):
                yield Route(CASCADE, (first, prev, t))


def neighborhood(graph, account, hops):
    """Reachability in either direction, with original directed parallel edges."""
    distances = nx.single_source_shortest_path_length(
        graph.to_undirected(as_view=True), account, cutoff=hops
    )
    return graph.subgraph(distances)
