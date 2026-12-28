"""Integration tests for the session, custom component payload and native dialogs."""

import json
from pathlib import Path

import pytest
from streamlit.components.v2.bidi_component.main import _make_trigger_id
from streamlit.testing.v1 import AppTest

from experiments.controls import journal
from trace_lite.data import DEMO
from trace_lite.export import results_csv
from trace_lite.graph import neighborhood

ROOT = Path(__file__).resolve().parents[1]


def app():
    a = AppTest.from_file(str(ROOT / "app.py"), default_timeout=15).run()
    assert not a.exception
    return a


def view(a):
    return json.loads(a.get("bidi_component")[0].proto.json)


def command(a, kind, **params):
    # AppTest 1.69 exposes v2 as UnknownElement. Send its actual trigger
    # through the widget protocol and let AppTest handle native dialog widgets.
    widget = a.get("bidi_component")[0].proto
    events = a._tree.get_widget_states()
    events.widgets.add(
        id=_make_trigger_id(widget.id, "events"),
        json_trigger_value=json.dumps(
            [{"event": "request", "value": {"type": kind, **params}}]
        ),
    )
    a._run(events)
    assert not a.exception
    return a


@pytest.mark.parametrize("demo", [False, True])
def test_journey(demo):
    a = app()
    original = view(a)
    assert (
        not original["tx"]
        and original["revision"] == 0
        and "result" not in a.session_state
    )
    command(a, "upload")
    if demo:
        a.button[0].click().run()
    else:
        a.file_uploader[0].upload("sample.csv", DEMO.read_bytes(), "text/csv").run()
    assert not a.exception and not a.error
    data = view(a)
    assert data["revision"] == 1
    assert data["source"] == ("transactions.csv" if demo else "sample.csv")
    assert data["total"] == "52 570 190 ₸"
    assert len(data["tx"]) == 1000 and len(data["accounts"]) == 205
    r = a.session_state["result"]
    assert {
        t["id"]: t["score"] for t in data["tx"]
    } == r.transactions.risk_score.to_dict()
    assert {
        t["id"]: t["score"] for t in data["accounts"]
    } == r.accounts.risk_score.to_dict()
    assert all(t["reasons"] for t in data["tx"] + data["accounts"])
    assert data["csv"].encode() == results_csv(r) == (ROOT / "results.csv").read_bytes()
    command(a, "network", account="ACC0127", selected="T000435")
    assert a.selectbox[0].value == "ACC0127"
    assert len(a.get("plotly_chart")) == 1
    for depth in (1, 2):
        if depth == 2:
            a.radio[0].set_value(2).run()
        edges = neighborhood(r.graph, "ACC0127", depth).edges(keys=True)
        assert set(a.dataframe[0].value.ID) == {key for _, _, key in edges}
        assert (
            not a.exception and a.download_button[0].label == "Скачать отчёт по счёту"
        )
    command(a, "report", account="ACC0127")
    assert a.download_button[0].label == "Скачать отчёт по счёту"


def test_bad_file_recovers():
    a = app()
    original = view(a)
    command(a, "upload")
    a.file_uploader[0].upload("broken.csv", b"id,amount\nA,0", "text/csv").run()
    assert a.error and "Не хватает колонок" in a.error[0].value and not a.exception
    assert view(a) == original
    a.button[0].click().run()
    assert not a.error and not a.exception and view(a)["revision"] == 1


def test_timing_and_collection_sources():
    data = view(command(app(), "example"))
    rows = {r["id"]: r for r in data["tx"]}
    assert "models" not in data and "validation" not in data
    assert rows["T000610"]["related"][0]["id"] == "T000609"
    assert rows["T000610"]["related"][0]["seconds"] == 80
    payment = rows["T000319"]
    prior = [rows[key] for key in payment["sources"]]
    assert len({r["a"] for r in prior}) == 11
    assert sum(int(r["minor"]) for r in prior) == 28500000
    assert all(r["b"] == payment["a"] and r["stamp"] < payment["stamp"] for r in prior)


def test_custom_minimal_graph():
    a = command(app(), "upload")
    a.file_uploader[0].upload(
        "teaching.csv", journal([(0, "abc", "def", 12.55)]), "text/csv"
    ).run()
    assert not a.exception and not a.error
    data = view(a)
    assert not data["demo"] and "models" not in data and not data["routes"]
    assert data["tx"][0]["minor"] == "1255" and data["total"] == "12,55 ₸"
    assert len(data["tx"]) == 1 and len(data["accounts"]) == 2
    command(a, "network", account="abc", selected="X0")
    assert a.dataframe[0].value.ID.tolist() == ["X0"]


def test_map_unrecognized_upload():
    a = command(app(), "upload")
    buf = b"id,moment,from,to,value\nK,2026-12-02 07:05,A,B,450"
    a.file_uploader[0].upload("newformat.csv", buf, "text/csv").run()
    assert not a.exception and a.warning
    assert not view(a)["tx"]
    a.selectbox[2].set_value(2)
    next(b for b in a.button if b.label == "Открыть журнал").click().run()
    assert not a.exception and not a.error
    assert view(a)["source"] == "newformat.csv" and view(a)["tx"][0]["id"] == "K"


def test_reset_and_replacement():
    a = command(app(), "example")
    current = view(a)
    command(a, "upload")
    a.file_uploader[0].upload("bad.csv", b"id,amount\nA,0", "text/csv").run()
    assert a.error and view(a) == current
    command(a, "reset")
    assert not view(a)["tx"] and "result" not in a.session_state
    command(a, "example")
    assert view(a)["csv"] == current["csv"]


def test_groups_and_median():
    from trace_lite.analysis import analyze
    from trace_lite.ui import display_data

    transfers = [
        (0, "A", "B", 100),
        (3, "A", "C", 150),
        (10, "B", "C", 200),
        (30, "D", "C", 300),
        (50, "D", "E", 700),
        (60, "C", "E", 500),
        (90, "A", "C", 100),
        (100, "A", "B", 900),
        (110, "B", "A", 25),
    ]
    result = display_data(analyze(journal(transfers)), False)
    groups = result["communities"]
    assert [g["members"] for g in groups] == [["A", "B", "C"], ["C", "D", "E"]]
    assert all(g["shared"] == ["C"] for g in groups)
    assert len(groups[0]["ids"]) == 6
    assert "100 ₸" in result["tx"][7]["usual"] and "9,00 ×" in result["tx"][7]["usual"]
    assert "хотя бы три" in result["tx"][1]["usual"]
    assert not display_data(analyze(journal(transfers[:2])), False)["communities"]


def test_pilot_selection_and_reset():
    a = command(app(), "upload")
    assert not a.checkbox[0].value
    a.checkbox[0].check().run()
    a.file_uploader[0].upload("teaching.csv", DEMO.read_bytes(), "text/csv").run()
    data = view(a)
    assert data["experimental"]
    assert data["csv"].encode() == results_csv(a.session_state["result"])
    assert all(t["score"] == max(t["pilot"], t["standard"]) for t in data["tx"])
    assert any(t["standard"] < 70 <= t["pilot"] for t in data["tx"])
    command(a, "reset")
    command(a, "example")
    assert not view(a)["experimental"]
    assert view(a)["csv"].encode() == (ROOT / "results.csv").read_bytes()
