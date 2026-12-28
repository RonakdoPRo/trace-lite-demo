"""Glass workspace, backed by one Streamlit session and the original analysis."""

from pathlib import Path

from ..communities import communities
from ..data import money
from ..export import results_csv
from ..formats import STYLES
from ..graph import CASCADE, LOOP, PAIR
from ..scoring import SWEEP

HERE = Path(__file__).parent
ROOT = HERE.parents[1]


def read(name):
    return (HERE / name).read_text(encoding="utf-8")


def activity(measurements, t, lookup):
    pairs = [
        ("near_in", "in_gap", "Поступление отправителю"),
        ("near_match", "match_gap", "Связанное поступление"),
        ("near_out", "out_gap", "Другой расход отправителя"),
        ("near_peer", "to_gap", "Другое поступление получателю"),
    ]
    links = {}
    for field, gap, label in pairs:
        entry = measurements.get(field)
        if entry:
            links.setdefault(
                entry, dict(id=entry, seconds=int(measurements[gap]), label=label)
            )
    if (
        measurements.get("rapid_pool")
        or measurements.get("fast_split")
        or measurements.get("grouped")
    ):
        if measurements.get("grouped"):
            relevant = measurements["fund_ids"]
        elif measurements.get("rapid_pool"):
            relevant = measurements["recent_inputs"]
        else:
            relevant = measurements["recent_parts"]
        for entry in relevant:
            p = lookup[entry]
            label = (
                "Поступление отправителю"
                if t.sender_account == p.receiver_account
                else "Другой расход отправителя"
            )
            links.setdefault(
                entry,
                dict(
                    id=entry,
                    seconds=int((t.timestamp - p.timestamp).total_seconds()),
                    label=label,
                ),
            )
    return sorted(links.values(), key=lambda item: item["seconds"])


def empty_data(revision=0):
    return dict(
        tx=[],
        accounts=[],
        routes=[],
        communities=[],
        templates=STYLES,
        revision=revision,
        demo=False,
        csv="",
        source="",
    )


def usual_amount(f, amount):
    n = f["history_n"]
    if n < 3:
        return f"Прошлых исходящих — {n}. Для сравнения нужно хотя бы три."
    median = f["median_out"]
    ratio = f"{amount / median:.2f}".replace(".", ",")
    if ratio == "0,00":
        ratio = "< 0,01"
    return f"Медиана прошлых исходящих — {money(median)} (операций {n}). Текущая сумма — {ratio} × медианы."


def display_data(result, demo):
    tx = result.transactions
    accounts = result.accounts
    routes = sorted(
        result.routes,
        key=lambda r: ({CASCADE: 0, LOOP: 1, PAIR: 2}[r.kind], r.steps[0].timestamp),
    )
    measurements = result.features.to_dict("index")
    lookup = {t.transaction_id: t for t in tx.itertuples()}
    return {
        "experimental": "pilot_score" in tx,
        "communities": communities(result.graph),
        "tx": [
            dict(
                id=t.transaction_id,
                a=t.sender_account,
                b=t.receiver_account,
                amount=money(t.amount),
                minor=str(int(t.amount * 100)),
                stamp=t.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                score=t.risk_score,
                standard=getattr(t, "standard_score", None),
                pilot=getattr(t, "pilot_score", None),
                level=t.level,
                reasons=t.reasons,
                usual=usual_amount(measurements[t.transaction_id], t.amount),
                related=activity(measurements[t.transaction_id], t, lookup),
                bankFrom=t.sender_bank,
                bankTo=t.receiver_bank,
                points=t.contributions,
                city=t.city,
                channel=t.channel,
                age=t.sender_account_age_days,
                sources=measurements[t.transaction_id]["source_ids"]
                if SWEEP in t.signals
                else [],
            )
            for t in lookup.values()
        ],
        "accounts": [
            dict(
                id=a.account,
                score=a.risk_score,
                level=a.level,
                reasons=a.reasons,
                received=money(a.in_sum),
                sent=money(a.out_sum),
                incoming=a.in_n,
                outgoing=a.out_n,
            )
            for a in accounts.itertuples()
        ],
        "routes": [dict(kind=r.kind, ids=r.ids) for r in routes],
        "total": money(tx.amount.sum()),
        "csv": results_csv(result).decode("utf-8"),
        "format": tx.attrs.get("format", "CSV"),
        "templates": STYLES,
    }


def host_styles():
    palette = read("tokens.css").split("}", 1)[0].replace(":host", ":root") + "}"
    return palette + read("host.css")


def scripts():
    return "\n".join(
        read(name)
        for name in (
            "glisse.js",
            "icons.js",
            "charts.js",
            "route.js",
            "insights.js",
            "workspace.js",
        )
    )


def sheets():
    styles = "".join(
        read(name)
        for name in ("tokens.css", "workspace.css", "route.css", "crystal.css")
    )
    return styles


def register():
    import streamlit as st

    return st.components.v2.component(
        "trace_workspace",
        css=sheets(),
        html='<div class="workspace" lang="ru"></div>',
        js=scripts(),
    )
