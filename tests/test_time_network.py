"""Synthetic controls for the actual runtime. Never use the jury file as ground truth."""

import json
from decimal import Decimal

import pandas as pd
import pytest

from trace_lite.analysis import analyze
from trace_lite.data import DEMO, InvalidCSV, read_csv
from trace_lite.export import results_csv
from trace_lite.formats import STYLES, MappingNeeded
from trace_lite.temporal import NAMES, weights
from trace_lite.ui import display_data


def template(name):
    return (DEMO.parent / "templates" / (name + ".csv")).read_bytes()


@pytest.mark.parametrize("name", STYLES)
def test_templates(name):
    raw = template(name)
    r = analyze(raw)
    ui = display_data(r, False)
    assert len(ui["tx"]) == len(raw.splitlines()) - 1 == r.graph.number_of_edges()
    assert ui["csv"].encode() == results_csv(r)
    assert all(
        row["reasons"] and sum(row["points"]) == row["score"] for row in ui["tx"]
    )
    assert any(row["score"] >= 70 for row in ui["tx"])
    assert "models" not in ui and "validation" not in ui
    lines = raw.splitlines()
    again = analyze(b"\n".join([lines[0], *reversed(lines[1:])]))
    assert (
        again.transactions.risk_score.to_dict() == r.transactions.risk_score.to_dict()
    )
    assert again.features.network.to_dict() == r.features.network.to_dict()


def test_csv_from_office_and_timezone():
    basic = (
        "sep=;\nВремя;Отправитель;Получатель;Сумма\n28.02.2026 6:04;010;003;45 123,21"
    )
    for codec in ("cp1251", "utf-8-sig", "utf-16"):
        row = read_csv(basic.encode(codec)).iloc[0]
        assert row.sender_account == "010" and row.receiver_account == "003"
        assert row.amount == Decimal("45123.21")
        assert row.timestamp.hour == 6
    buf = b"from,to,datetime,amount\nA,B,2026-05-21T23:59:00+05:00,54000\nB,C,2026-05-21T19:03:45Z,53100"
    assert analyze(buf).features.iloc[1].match_gap == 285


def test_statement_directions():
    r = analyze(template("statement"))
    assert r.graph.has_edge("P01", "A01", "V01")
    assert r.graph.has_edge("A01", "P02", "V02")
    assert r.features.at["V02", "in_gap"] == 240
    assert (
        read_csv(
            b"time,account,counterparty,direction,amount\n2026-01-01 12:00,A,B,in,10"
        )
        .iloc[0]
        .sender_account
        == "B"
    )


@pytest.mark.parametrize(
    "raw",
    [
        b"account,counterparty,date,credit,debit\nA,B,2026-03-01 11:08,5,5",
        b"from,to,datetime,amount,currency\nA,B,2026-03-01 11:08,150,USD",
        b"from,to,date,amount\nA,B,2026-03-01,100",
        b"from,to,datetime,amount,receiver_bank_watch\nA,B,2026-03-01 11:08,350,yes",
        b"from,to,datetime,amount,receiver_bank,receiver_bank_watch\nA,B,2026-03-01 11:08,350,X,bad",
    ],
)
def test_no_direction_currency_or_bank_guessing(raw):
    with pytest.raises(InvalidCSV):
        analyze(raw)


def test_unfamiliar_format():
    buf = b"payer_chief,buyer_dst,instant,quantity\nA,B,2026-06-01 14:02:03,8000"
    with pytest.raises(MappingNeeded) as err:
        analyze(buf)
    assert err.value.options["headers"][2] == "instant"
    mapping = dict(sender_account=0, receiver_account=1, timestamp=2, amount=3)
    r = analyze(buf, mapping=mapping)
    assert r.graph.has_edge("A", "B")
    assert "вручную" in r.transactions.attrs["format"]
    with pytest.raises(InvalidCSV, match="дважды"):
        analyze(buf, mapping=dict(mapping, amount=0))


def transit(sec):
    minute, second = divmod(sec, 60)
    return analyze(
        f"id,from,to,datetime,amount\na,A,B,2026-03-01 12:00:00,40000\nb,B,C,2026-03-01 12:{minute:02}:{second:02},37300".encode()
    )


def test_rapid_and_ordinary():
    fast = transit(300)
    after = transit(301)
    slow = transit(3300)
    assert (
        fast.features.at["b", "fast_pair"] and not after.features.at["b", "fast_pair"]
    )
    assert (
        fast.transactions.at["b", "risk_score"]
        > after.transactions.at["b", "risk_score"]
        == slow.transactions.at["b", "risk_score"]
    )
    assert fast.features.at["b", "in_gap"] == 300
    assert "05 мин 00 с" in fast.transactions.at["b", "reasons"][0]
    equal = transit(0)
    assert not equal.routes and not equal.features.at["b", "fast_pair"]
    assert equal.transactions.at["b", "risk_score"] == 0


def test_time_invariance_and_bank_mark():
    raw = template("banks")
    r = analyze(raw)
    assert r.features.at["B03", "multi_bank"] and r.features.at["B03", "rapid_pool"]
    assert r.features.at["B02", "short_fan"] and r.features.at["B02", "to_gap"] == 110
    assert 0 < r.transactions.at["B04", "risk_score"] < 40
    assert (
        r.transactions.at["B06", "risk_score"]
        > analyze(raw.replace(b",1\n", b",0\n")).transactions.at["B06", "risk_score"]
    )
    assert r.features.at["B06", "partial"]
    rows = {tx["id"]: tx for tx in display_data(r, False)["tx"]}
    assert [(p["id"], p["seconds"]) for p in rows["B03"]["related"]] == [
        ("B02", 170),
        ("B01", 280),
    ]
    old = analyze(b"\n".join(raw.splitlines()[:4]))
    pd.testing.assert_frame_equal(old.features, r.features.iloc[:3], check_dtype=False)
    renamed = analyze(raw.replace(b"S0", b"account_").replace(b"B0", b"T-"))
    assert renamed.features.network.tolist() == r.features.network.tolist()
    assert (
        renamed.transactions.risk_score.tolist() == r.transactions.risk_score.tolist()
    )
    rev = analyze(raw.replace(b"S03,S04", b"S04,S03"))
    assert not rev.features.at["B03", "rapid_pool"]
    assert rev.graph.has_edge("S04", "S03", "B03")


def test_parameters_and_network_contribution():
    w = weights()
    meta = json.loads(str(w["meta"]))
    assert len(NAMES) == len(set(NAMES)) == 68
    assert (
        sum(w[f"w{i}"].size + w[f"b{i}"].size for i in range(4))
        == meta["parameters"]
        == 19201
    )
    assert meta["fit"]["n"] > 26000
    assert not any("account_id" in key or "transaction_id" in key for key in NAMES)
    r = analyze(template("compact"))
    assert r.features.at["C02", "network"] > 0
    assert r.transactions.at["C02", "risk_score"] == 78 + round(
        12 * r.features.at["C02", "network"] / 100
    )
    split = analyze(template("split"))
    assert (
        split.features.at["D3", "fast_split"]
        and split.transactions.at["D3", "risk_score"] >= 70
    )


def test_recurring_hub_and_infrequent_cluster():
    # Two payers share another destination before contributing to this target.
    head = "id,datetime,from,to,amount\n"

    def data(peers):
        prior = "".join(
            f"r{i},2026-11-15 07:10,P{i},{dest},1100\n" for i, dest in enumerate(peers)
        )
        rows = "".join(
            f"p{i},2026-11-15 {8 + i}:00,P{i},X,{30000 + 250 * i}\n" for i in range(7)
        )
        return analyze((head + prior + rows).encode())

    cluster = data(["Z", "W"])
    hub = data(["Z", "Z"])
    assert cluster.transactions.at["p6", "risk_score"] >= 70
    assert hub.features.at["p6", "shared_payers"] == 2
    assert hub.transactions.at["p6", "risk_score"] < 40


def test_three_comparable_payments_are_distinct_edges():
    raw = "id,datetime,from,to,amount\n" + "".join(
        f"{i},2026-04-05 10:0{i},A,B,{12800 + i}\n" for i in range(3)
    )
    r = analyze(raw.encode())
    assert len(r.graph["A"]["B"]) == 3
    assert r.features.iloc[-1].similar_pair_count == 2
    assert 0 < r.transactions.iloc[-1].risk_score < 40
