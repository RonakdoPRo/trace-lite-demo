"""Causal time and flow measurements. No identifiers enter the network."""

from functools import lru_cache
from math import cos, log1p, pi, sin
from pathlib import Path

import numpy as np

from .graph import recent

WEIGHTS = Path(__file__).with_name("temporal.npz")
SCALARS = [
    "history_n",
    "destinations",
    "repeats",
    "in_senders",
    "in_total",
    "in_n_5m",
    "in_peers_5m",
    "in_sum_5m",
    "out_n_5m",
    "out_peers_5m",
    "out_sum_5m",
    "to_n_5m",
    "to_peers_5m",
    "to_total_5m",
    "target_prior_days",
    "pair_prior",
    "in_gap",
    "out_gap",
    "to_gap",
    "pair_gap",
    "match_gap",
    "split_gap",
    "fund_gap",
]
for period in ("15m", "1h", "24h"):
    for direction in ("in", "out"):
        SCALARS += [f"{direction}_{field}_{period}" for field in ("n", "sum", "peers")]
RATIOS = [
    "in_ratio",
    "match_ratio",
    "out_ratio",
    "to_ratio",
    "pool_ratio",
    "parts_ratio",
    "fund_ratio",
]
FLAGS = [
    "new_recipient",
    "night",
    "transit",
    "cascade",
    "loop",
    "sweep",
    "cross_bank",
    "watched",
    "fast_pair",
    "short_fan",
    "fast_split",
    "rapid_pool",
    "multi_bank",
    "partial",
]
NAMES = (
    ["log_amount", "log_relative", "sin_time", "cos_time", "sin_day", "cos_day"]
    + SCALARS
    + RATIOS
    + FLAGS
)
ABSENT = 86401


def ratio(value, reference):
    return float(value / reference) if reference else 0.0


def elapsed(t, p):
    return int((t.timestamp - p.timestamp).total_seconds()) if p else ABSENT


def observe(graph, t, f, incoming, outgoing, received, banks):
    a, b = t.sender_account, t.receiver_account
    before = [p for p in incoming if p.sender_account not in (a, b)]
    sent = [p for p in outgoing if p.receiver_account != a]
    same = [p for p in sent if p.receiver_account == b]
    others = [p for p in received if p.sender_account not in (a, b)]

    def latest(seq):
        # For ties use amount proximity, never ID or file position.
        return max(
            seq,
            key=lambda p: (p.timestamp, -abs(p.amount - t.amount), -p.amount),
            default=None,
        )

    inc, out, to, prev = map(latest, (before, sent, others, same))
    match = latest([p for p in before if 4 * p.amount <= 5 * t.amount <= 5 * p.amount])

    def gap(p):
        return min(ABSENT, elapsed(t, p))

    def fraction(p):
        return ratio(t.amount, p.amount) if p and gap(p) < ABSENT else 0.0

    ins = recent(before, t.timestamp, 5 / 60)
    outs = recent(sent, t.timestamp, 5 / 60)
    tos = recent(others, t.timestamp, 5 / 60)
    payers = {p.sender_account for p in ins}
    to_peers = {p.sender_account for p in tos}
    paid = sum(p.amount for p in outs)
    received5 = sum(p.amount for p in ins)
    last_parts = [p for p in outs if inc and p.timestamp > inc.timestamp]
    parts = (
        ratio(t.amount + sum(p.amount for p in last_parts), inc.amount)
        if inc and gap(inc) <= 300
        else 0.0
    )
    pool = ratio(t.amount, received5)
    incoming_banks = {
        graph[p.sender_account][a][p.transaction_id].get("sender_bank", "").casefold()
        for p in ins
    } - {""}
    sb, rb, flag = banks
    target_days = {
        p.timestamp.date() for p in received if p.timestamp.date() < t.timestamp.date()
    }
    same_day = recent(before, t.timestamp, 24)
    fund = sum(p.amount for p in same_day)
    fund_window = [p for p in sent if same_day and p.timestamp > same_day[-1].timestamp]
    fund_ratio = ratio(t.amount + sum(p.amount for p in fund_window), fund)
    f.update(
        in_n_5m=len(ins),
        in_sum_5m=received5,
        in_peers_5m=len(payers),
        out_n_5m=len(outs),
        out_sum_5m=paid,
        out_peers_5m=len({p.receiver_account for p in outs}),
        to_n_5m=len(tos),
        to_peers_5m=len(to_peers),
        to_total_5m=sum(p.amount for p in tos),
        target_prior_days=len(target_days),
        pair_prior=len(same),
        similar_pair_count=sum(
            4 * p.amount <= 5 * t.amount and 4 * t.amount <= 5 * p.amount
            for p in recent(same, t.timestamp, 5 / 60)
        ),
        in_gap=gap(inc),
        out_gap=gap(out),
        to_gap=gap(to),
        pair_gap=gap(prev),
        match_gap=gap(match),
        split_gap=gap(last_parts[0] if last_parts else None),
        fund_gap=gap(same_day[0] if same_day else None),
        in_ratio=fraction(inc),
        match_ratio=fraction(match),
        out_ratio=fraction(out),
        to_ratio=fraction(to),
        pool_ratio=pool,
        parts_ratio=parts,
        fund_ratio=fund_ratio,
        cross_bank=bool(sb and rb and sb.casefold() != rb.casefold()),
        watched=bool(flag),
        fast_pair=bool(a != b and match and gap(match) <= 300),
        short_fan=bool(a != b and to_peers),
        fast_split=bool(
            a != b
            and last_parts
            and 0.8 <= parts <= 1
            and len({b} | {p.receiver_account for p in last_parts}) >= 2
        ),
        rapid_pool=bool(
            a != b
            and len(payers) >= 2
            and 0.8 <= pool <= 1
            and not any(p.timestamp >= ins[0].timestamp for p in outs)
        ),
        multi_bank=len(incoming_banks) >= 2,
        partial=bool(
            a != b
            and inc
            and gap(inc) <= 300
            and 0.5 <= fraction(inc) < 0.8
            and not last_parts
        ),
        near_in=inc.transaction_id if inc and gap(inc) <= 3600 else "",
        near_out=out.transaction_id if out and gap(out) <= 3600 else "",
        near_peer=to.transaction_id if to and gap(to) <= 3600 else "",
        near_match=match.transaction_id if match and gap(match) <= 300 else "",
        recent_inputs=tuple(p.transaction_id for p in ins),
        recent_parts=tuple(p.transaction_id for p in last_parts),
        bank_note=flag,
        grouped=bool(
            a != b
            and len({p.sender_account for p in same_day}) >= 4
            and 1 <= len(fund_window) <= 4
            and 0.80 <= fund_ratio <= 1
            and len({p.receiver_account for p in fund_window} | {b}) >= 2
        ),
        fund_ids=tuple(p.transaction_id for p in same_day + fund_window)
        if 1 <= len(fund_window) <= 4
        else (),
    )
    return f


def vector(t, f):
    seconds = t.timestamp.hour * 3600 + t.timestamp.minute * 60 + t.timestamp.second
    angle = 2 * pi * seconds / 86400
    day = 2 * pi * t.timestamp.weekday() / 7
    result = [
        log1p(float(t.amount)),
        log1p(ratio(t.amount, f["median_out"])),
        sin(angle),
        cos(angle),
        sin(day),
        cos(day),
    ]
    result.extend(log1p(float(f[key])) for key in SCALARS)
    result.extend(min(3.0, f[key]) for key in RATIOS)
    result.extend(float(f[key]) for key in FLAGS)
    return result


@lru_cache(maxsize=1)
def weights():
    with np.load(WEIGHTS, allow_pickle=False) as z:
        if z["names"].tolist() != NAMES:
            raise ValueError("Версия признаков не совпадает с моделью.")
        return {k: z[k] for k in z.files if k != "names"}


def infer(x, params=None):
    w = weights() if params is None else params
    h = np.clip((np.asarray(x, dtype=np.float64) - w["mean"]) / w["scale"], -6, 6)
    for j in range(4):
        h = h @ w[f"w{j}"].T + w[f"b{j}"]
        if j < 3:
            h = np.maximum(h, 0.0)
    # A bounded score for ordering synthetic scenarios, never a fraud probability.
    return np.rint(100 / (1 + np.exp(-np.clip(h[:, 0], -40, 40)))).astype(int)
