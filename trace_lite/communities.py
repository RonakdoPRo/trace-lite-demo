"""Retrospective triangle communities. No feedback into point-in-time scores."""

from collections import defaultdict

import networkx as nx


def communities(graph):
    # Triangle percolation (k=3). Merge only on a shared edge. Sharing a
    # single node exposes a bridge account without swallowing both groups.
    neighbors = {v: (set(graph[v]) | set(graph.pred[v])) - {v} for v in graph}
    pairs = nx.utils.UnionFind()
    for a, peers in neighbors.items():
        for b in peers:
            if a >= b:
                continue
            for c in peers & neighbors[b]:
                if b < c:
                    pairs.union((a, b), (a, c), (b, c))
    groups = []
    for edges in pairs.to_sets():
        members = sorted({v for pair in edges for v in pair})
        groups.append(dict(members=members, pairs=len(edges), ids=[], shared=[]))
    groups.sort(key=lambda g: (-len(g["members"]), g["members"]))
    membership = defaultdict(set)
    for i, group in enumerate(groups):
        for account in group["members"]:
            membership[account].add(i)
    for group in groups:
        group["shared"] = [v for v in group["members"] if len(membership[v]) > 1]
    # Include all internal transfers (also parallel and reverse edges).
    for a, b, tid in graph.edges(keys=True):
        if a != b:
            for i in membership[a] & membership[b]:
                groups[i]["ids"].append(tid)
    return groups
