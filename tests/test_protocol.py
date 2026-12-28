"""Replay every additional CSV and independently reconstruct the reported counts."""

import json
from pathlib import Path

import pandas as pd
import pytest

from trace_lite.analysis import analyze
from trace_lite.data import DEMO
from trace_lite.ui import display_data

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
CONFIG = json.loads((REPORTS / "external.json").read_text(encoding="utf8"))


def test_isolation():
    ids, accounts = set(), set()
    for path in [DEMO, *sorted((ROOT / "data" / "validation").glob("*.csv"))]:
        frame = pd.read_csv(path)
        actors = set(frame.sender_account) | set(frame.receiver_account)
        assert not accounts.intersection(actors)
        assert not ids.intersection(frame.transaction_id)
        assert frame.transaction_id.is_unique
        assert "label" not in frame
        ids.update(frame.transaction_id)
        accounts.update(actors)
    assert len(ids) == 3430
    widths = [CONFIG["features"], 16, CONFIG["neurons"], 16, CONFIG["features"]]
    assert (
        sum((a + 1) * b for a, b in zip(widths, widths[1:]))
        == CONFIG["parameters"]
        == 1055
    )


@pytest.mark.parametrize("source", CONFIG["journals"], ids=lambda s: s["name"])
def test_replay_additional(source):
    name = source["name"]
    r = analyze(
        (ROOT / "data" / "validation" / f"{name}.csv").read_bytes(), enhanced=False
    )
    ui = display_data(r, False)
    assert len(ui["accounts"]) == source["accounts"]
    assert len(ui["tx"]) == source["operations"]
    assert all(1 <= len(t["reasons"]) <= 3 for t in ui["tx"] + ui["accounts"])
    labels = pd.read_csv(REPORTS / f"{name}_labels.csv").set_index("transaction_id")
    saved = pd.read_csv(REPORTS / "external_scores.csv")
    scores = saved[saved.journal == name].set_index("transaction_id")
    assert scores.index.is_unique and labels.index.is_unique
    assert scores.rules.to_dict() == {t["id"]: t["score"] for t in ui["tx"]}
    assert scores.label.to_dict() == labels.label.to_dict()
    positive = labels.label.reindex(scores.index).eq(1)
    archive = pd.read_csv(REPORTS / "external_metrics.csv").to_dict("records")
    metrics = [m for m in archive if m["journal"] == name]
    assert {m["method"] for m in metrics} == {
        "rules",
        "forest",
        "hybrid",
        "autoencoder",
    }
    for m in metrics:
        alarm = scores[m["method"]].ge(CONFIG["threshold"])
        assert m["positive"] == positive.sum()
        assert m["tp"] == (alarm & positive).sum()
        assert m["fp"] == (alarm & ~positive).sum()
        assert m["fn"] == (~alarm & positive).sum()
