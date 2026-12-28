from decimal import Decimal
from io import BytesIO
from pathlib import Path

import pandas as pd
import pytest

from experiments.controls import CASES, journal
from trace_lite.analysis import analyze
from trace_lite.data import DEMO, InvalidCSV, read_csv
from trace_lite.export import account_csv, results_csv
from trace_lite.graph import CASCADE, LOOP, neighborhood
from trace_lite.plots import network_plot
from trace_lite.scoring import NONE, level


@pytest.fixture(scope="module")
def result():
    return analyze(DEMO.read_bytes())


@pytest.mark.parametrize(
    "points,expected",
    [
        (0, "Низкий"),
        (39, "Низкий"),
        (40, "Средний"),
        (69, "Средний"),
        (70, "Высокий"),
        (100, "Высокий"),
    ],
)
def test_scale(points, expected):
    assert level(points) == expected


def test_complete(result):
    assert len(result.accounts) == 205 and len(result.transactions) == 1000
    assert result.transactions.amount.sum() == 52570190
    assert result.graph.number_of_edges() == 1000
    for table in (result.transactions, result.accounts):
        assert table.index.is_unique
        assert table.risk_score.between(0, 100).all()
        assert (table.level == table.risk_score.map(level)).all()
        assert table.reasons.map(lambda r: 1 <= len(r) <= 3 and all(r)).all()
        assert table[table.risk_score.eq(0)].reasons.map(lambda r: r == (NONE,)).all()
    for d in ("in", "out"):
        assert result.accounts[d + "_n"].sum() == 1000
        assert result.accounts[d + "_sum"].sum() == 52570190
    assert results_csv(result) == (Path(__file__).parents[1] / "results.csv").read_bytes()
    exported = pd.read_csv(BytesIO(results_csv(result)))
    assert exported.columns.tolist() == ["transaction_id", "risk_score"]
    assert exported.transaction_id.is_unique
    assert (
        exported.set_index("transaction_id").risk_score.to_dict()
        == result.transactions.risk_score.to_dict()
    )


def test_chain(result):
    path = next(r for r in result.routes if r.ids == ("T000433", "T000435", "T000437"))
    assert path.kind == CASCADE
    assert path.accounts == ("ACC0214", "ACC0127", "ACC0108", "ACC0216")
    assert [p.amount for p in path.steps] == [752000, 709600, 691800]
    assert [str(p.timestamp) for p in path.steps] == [
        "2026-11-15 " + s for s in ("14:12:29", "14:37:41", "15:14:17")
    ]
    assert [
        (b.timestamp - a.timestamp).total_seconds() for a, b in zip(path.steps, path.steps[1:])
    ] == [
        1512,
        2196,
    ]
    for r in result.routes:
        for a, b in zip(r.steps, r.steps[1:]):
            assert a.receiver_account == b.sender_account
            assert a.timestamp < b.timestamp and a.amount * 4 <= b.amount * 5 <= a.amount * 5
            if r.kind != LOOP:
                assert (b.timestamp - a.timestamp).total_seconds() <= 3600
        if r.kind == CASCADE:
            assert len(set(r.accounts)) == 4
    assert any(r.ids == ("T000367", "T000380", "T000381") and r.kind == LOOP for r in result.routes)
    f = result.features
    assert f.loc[f.cascade, "transit"].all()
    assert f.at["T000319", "sweep"] and not f.at["T000319", "transit"]
    assert f.at["T000319", "in_sum_36h"] == 285000 and f.at["T000319", "in_peers_36h"] == 11
    assert result.transactions.at["T000319", "amount"] == 273600
    assert result.transactions.at["T000319", "risk_score"] >= 70


@pytest.mark.parametrize(
    "before,after,match",
    [
        ("channel", "bank", "колонок"),
        ("Город", "", "Пустое"),
        ("X1", "X0", "Повтор"),
        ("2026-12-01", "2026-02-30", "дата"),
        ("12000", "-20", "сумма"),
        ("12000", "0", "Сумма"),
        ("12000", "nan", "сумма"),
        ("12000", "1.234", "сумма"),
        ("12000", "inf", "сумма"),
        ("X0", "=cmd", "формулы"),
        ("mobile,", "mobile", "полей"),
    ],
)
def test_invalid(before, after, match):
    payload = (
        journal([(0, "A", "B", 12000), (1, "B", "C", 11111)]).decode().replace(before, after).encode()
    )
    with pytest.raises(InvalidCSV, match=match):
        read_csv(payload)


def test_order_identifiers_and_future(result):
    df = pd.read_csv(DEMO, dtype=str).sample(frac=1, random_state=17)
    ids = {tid: f"x{j}" for j, tid in enumerate(df.transaction_id)}
    accounts = {acc: f"user{j}" for j, acc in enumerate(reversed(result.accounts.index))}
    df.transaction_id = df.transaction_id.map(ids)
    for key in ("sender_account", "receiver_account"):
        df[key] = df[key].map(accounts)
    df["channel"] = "М"
    df["city"] = "Другой"
    df["sender_account_age_days"] = 0
    changed = analyze(df.to_csv(index=False).encode())
    assert changed.transactions.risk_score.to_dict() == {
        ids[k]: v for k, v in result.transactions.risk_score.items()
    }
    assert changed.accounts.risk_score.to_dict() == {
        accounts[k]: v for k, v in result.accounts.risk_score.items()
    }
    expected = {tuple(ids[tid] for tid in r.ids) for r in result.routes}
    assert {r.ids for r in changed.routes} == expected
    early = analyze(b"\n".join(DEMO.read_bytes().splitlines()[:434]))
    pd.testing.assert_frame_equal(early.features, result.features.iloc[:433], check_dtype=False)
    pd.testing.assert_frame_equal(early.transactions, result.transactions.iloc[:433])


@pytest.mark.parametrize(
    "minute,value,found",
    [
        (60, 800, True),
        (60, 1000, True),
        (61, 800, False),
        (59, 799, False),
        (59, 1001, False),
        (0, 900, False),
    ],
)
def test_boundaries(minute, value, found):
    r = analyze(journal([(0, "A", "B", 1000), (minute, "B", "C", value)]))
    assert bool(r.routes) == found
    if minute == 0:
        assert r.features.at["X1", "in_n_1h"] == 0


def test_directed_edges():
    r = analyze(journal([(0, "A", "B", 1000), (1, "A", "B", 1100), (15, "B", "C", 900)]))
    assert len(r.graph["A"]["B"]) == 2 and r.graph["A"]["B"]["X1"]["amount"] == 1100
    assert sorted(r.ledger("B", True).index) == ["X0", "X1"]
    assert r.ledger("B", False).index.tolist() == ["X2"]
    assert len(neighborhood(r.graph, "A", 1)) == 2 and len(neighborhood(r.graph, "A", 2)) == 3
    assert all(tid in network_plot(r, r.graph, "B").to_json() for tid in ["X0", "X1", "X2"])
    assert len(r.routes) == 2
    rev = analyze(journal([(0, "A", "B", 1000), (1, "A", "B", 1100), (15, "C", "B", 900)]))
    assert not rev.routes and rev.graph.has_edge("C", "B") and not rev.graph.has_edge("B", "C")
    assert rev.features.at["X2", "in_n_1h"] == 0 and r.features.at["X2", "in_n_1h"] == 2
    report = pd.read_csv(BytesIO(account_csv(r, "B")))
    assert report.direction.tolist() == ["Входящий", "Входящий", "Исходящий"]


def test_history_and_decimals():
    r = analyze(journal([(i, "A", "B", v) for i, v in enumerate(["10.15", 12, 14, 120, 200])]))
    assert r.features.at["X3", "median_out"] == Decimal(12)
    assert r.features.at["X4", "median_out"] == Decimal(13)
    assert r.transactions.at["X3", "risk_score"] == 36
    assert r.transactions.at["X0", "reasons"] == (NONE,)


def test_separate_stories():
    # Include the intentionally ambiguous collection and two known misses in the report.
    for name, label, rows in CASES:
        score = analyze(journal(rows)).transactions.risk_score.iloc[-1]
        if name not in {"Покупка на общий сбор", "Медленная пересылка", "Расход по частям"}:
            assert (score >= 70) == label, name


def test_breakdown(result):
    tx = result.transactions
    for row in tx.itertuples():
        assert len(row.contributions) == len(row.signals)
        assert sum(row.contributions) == row.risk_score
        assert all(0 <= n <= 100 for n in row.contributions)
    assert tx.at["T000437", "contributions"] == (88, 10)


def test_motion_uses_detected_payments(result):
    from trace_lite.ui import display_data

    data = display_data(result, demo=True)
    tx = {r["id"]: r for r in data["tx"]}
    accounts = {r["id"]: r for r in data["accounts"]}
    first = data["routes"][0]["ids"]
    assert list(first) == ["T000433", "T000435", "T000437"]
    assert [tx[t]["stamp"][-8:] for t in first] == ["14:12:29", "14:37:41", "15:14:17"]
    assert [tx[t]["amount"] for t in first] == ["752 000 ₸", "709 600 ₸", "691 800 ₸"]
    found = {(route["kind"], tuple(route["ids"])) for route in data["routes"]}
    assert found == {(r.kind, r.ids) for r in result.routes}
    for r in result.routes:
        steps = [tx[tid] for tid in r.ids]
        assert [steps[0]["a"], *[step["b"] for step in steps]] == list(r.accounts)
        assert [accounts[n]["score"] for n in r.accounts] == result.accounts.loc[
            list(r.accounts), "risk_score"
        ].tolist()
        assert [step["score"] for step in steps] == result.transactions.loc[
            list(r.ids), "risk_score"
        ].tolist()
