"""Standalone experimental detector. CPU inference, no torch dependency."""

from functools import lru_cache
from pathlib import Path

import numpy as np

from .temporal import NAMES as LEGACY
from .temporal import SCALARS, vector

FILE = Path(__file__).with_name("pilot.npz")
# No rule matches, thresholds, anomaly scores, IDs, or categorical bank flags.
NAMES = (
    LEGACY[:6]
    + [n for n in SCALARS if n not in {"match_gap", "repeats"}]
    + [
        "in_ratio",
        "out_ratio",
        "to_ratio",
        "pool_ratio",
        "parts_ratio",
        "fund_ratio",
        "new_recipient",
    ]
)
INDEX = [LEGACY.index(n) for n in NAMES]


def encode(t, f):
    v = vector(t, f)
    return [v[i] for i in INDEX]


@lru_cache(maxsize=1)
def load():
    with np.load(FILE, allow_pickle=False) as z:
        if z["names"].tolist() != NAMES:
            raise ValueError("Неверная версия экспериментальной сети")
        return {key: z[key] for key in z if key not in ("names", "meta")}


def predict(x, weights=None):
    p = load() if weights is None else weights
    z = np.clip((np.asarray(x) - p["mean"]) / p["scale"], -6, 6)
    for i in range(4):
        z = z @ p[f"w{i}"].T + p[f"b{i}"]
        if i < 3:
            z = np.maximum(z, 0)
    return np.rint(100 / (1 + np.exp(-np.clip(z[:, 0], -40, 40)))).astype(int)


def context(t, f):
    from .data import interval, money

    items = []
    if f["near_in"]:
        items.append(
            f"После поступления {f['near_in']} прошло {interval(f['in_gap'])}, перевод составляет {100 * f['in_ratio']:.1f}% его суммы."
        )
    elif f["in_n_24h"]:
        items.append(
            f"За предыдущие сутки на счёт поступило {money(f['in_sum_24h'])} от {f['in_peers_24h']} отправителей."
        )
    if f["near_out"]:
        items.append(
            f"Предыдущий расход {f['near_out']} был {interval(f['out_gap'])} назад. За час до операции исходящих переводов — {f['out_n_1h']}."
        )
    if f["near_peer"]:
        items.append(
            f"На тот же счёт поступил перевод {f['near_peer']} за {interval(f['to_gap'])} до этой операции."
        )
    if len(items) < 2:
        items.append(
            f"Прошлых переводов этому получателю — {f['pair_prior']}, сумма текущего платежа {money(t.amount)}."
        )
    return " ".join(items[:2])


def apply_pilot(observed, alerts):
    """Use the stronger assessment once. Never feed legacy scores to the network."""
    from .scoring import level

    x = np.array([encode(t, f) for t, f, _ in observed])
    ranks = predict(x)
    for (t, f, _), row, value in zip(observed, alerts, ranks):
        base = row["risk_score"]
        rank = int(value)
        row.update(standard_score=base, pilot_score=rank)
        if rank > base:
            reason = "Экспериментальная сеть. " + context(t, f)
            row.update(
                risk_score=rank,
                level=level(rank),
                reasons=(reason,),
                contributions=(rank,),
            )
