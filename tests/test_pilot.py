import json

import numpy as np
import pytest

from experiments.controls import journal
from trace_lite.analysis import analyze
from trace_lite.pilot import FILE, NAMES


def test_model_contract():
    with np.load(FILE, allow_pickle=False) as weights:
        meta = json.loads(str(weights["meta"]))
        assert weights["names"].tolist() == NAMES
        assert len(NAMES) == 52 and meta["parameters"] == 31841
        assert 3 * meta["train"]["n"] == 7 * meta["test"]["n"]
        assert not {
            "cascade",
            "transit",
            "fast_pair",
            "loop",
            "risk_score",
            "network",
            "transaction_id",
        }.intersection(NAMES)


def test_early_and_renamed():
    rows = [
        (1, "A", "B", 90000),
        (6, "B", "C", 42000),
        (6, "D", "B", 40000),
        (8, "B", "D", 37000),
    ]
    base = analyze(journal(rows), experimental=True)

    def scores(r):
        return r.transactions.set_index("amount").pilot_score.to_dict()

    original = scores(base)
    raw = journal(rows + [(14, "C", "B", 50000)]).replace(b"X", b"other-")
    lines = raw.splitlines()
    renamed = analyze(
        b"\n".join([lines[0], *reversed(lines[1:])]).replace(b",B,", b",q,"),
        experimental=True,
    )
    assert all(scores(renamed)[k] == v for k, v in original.items())
    assert all(
        sum(r.contributions) == r.risk_score for r in base.transactions.itertuples()
    )
    changed = analyze(journal([(1, "B", "A", 90000), *rows[1:]]), experimental=True)
    assert changed.features.loc["X1", "in_gap"] != base.features.loc["X1", "in_gap"]
    assert changed.graph.has_edge("B", "A")
    with pytest.raises(ValueError):
        analyze(journal(rows), experimental=True, enhanced=False)
