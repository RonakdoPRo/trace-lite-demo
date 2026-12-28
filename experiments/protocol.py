"""Causal feature matrix and a frozen ranking policy shared by both candidates."""

from bisect import insort
from itertools import groupby
from statistics import median

import numpy as np
import pandas as pd

SEED = 42
SEEDS = (SEED, 17, 73)
WINDOWS = [(0.4, 0.5, 0.6), (0.5, 0.6, 0.7), (0.6, 0.8, 1.0)]
FEATURES = [
    "log_amount",
    "log_relative",
    "log_history",
    "new_recipient",
    "night",
    "transit",
    "cascade",
    "loop",
    "sweep",
    "destinations",
    "repeats",
    "in_senders",
    "log_in_total",
]
for window in ("1h", "24h"):
    for direction in ("in", "out"):
        FEATURES.extend(
            [f"{direction}_n_{window}", f"{direction}_peers_{window}", f"log_{direction}_sum_{window}"]
        )


def boundaries(times, window):
    if not times.is_monotonic_increasing:
        raise ValueError("Нарушен порядок событий")
    ends = []
    for fraction in window:
        i = int(round(len(times) * fraction))
        while 0 < i < len(times) and times.iloc[i - 1] == times.iloc[i]:
            i += 1
        ends.append(i)
    a, b, c = ends
    if not 0 < a < b < c <= len(times):
        raise ValueError("Для трёх отдельных периодов мало временных меток.")
    return a, b, c


def matrix(result, train_end, reference=None):
    tx = result.transactions
    f = result.features.copy()
    # Train prefixes use prior train observations only. The external reference
    # for synthetic stories and the post-fit reference are both fixed.
    prior = []
    relative = []
    for _, indices in groupby(range(len(tx)), key=tx.timestamp.iloc.__getitem__):
        indices = list(indices)
        global_base = reference if reference is not None else median(prior) if prior else None
        for i in indices:
            value = float(tx.amount.iat[i])
            base = f.median_out.iat[i]
            if pd.isna(base):
                base = global_base
            relative.append(np.log1p(value / float(base)) if base else np.log(2.0))
        if reference is None:
            for i in indices:
                if i < train_end:
                    insort(prior, float(tx.amount.iat[i]))
    f["log_relative"] = relative
    f["log_history"] = np.log1p(f.history_n)
    f["log_amount"] = np.log1p(tx.amount.astype(float))
    for name in FEATURES:
        if name.startswith("log_") and name not in f:
            f[name] = np.log1p(f[name[4:]].astype(float))
    return f[FEATURES].astype(float)


def rank(raw, train_reference):
    """Map training empirical percentiles to 0..100 with a 97th-percentile gate."""
    sorted_ref = np.sort(train_reference)
    pct = np.searchsorted(sorted_ref, raw, side="right") / len(sorted_ref)
    return np.floor(np.interp(pct, [0, 0.90, 0.97, 1], [0, 40, 70, 100]) + 1e-8).astype(int)


def hybrid(rules, model, flows):
    # Strong rule evidence is kept. A weak model-only observation cannot cross 70.
    boost = np.where(model >= 70, np.minimum(30, model - 50), 0)
    allowed = (rules >= 40) & ((flows >= 40) | (rules >= 50))
    return np.where(allowed, np.minimum(100, rules + boost), rules)


def jaccard(a, b):
    x, y = set(a), set(b)
    return len(x & y) / max(len(x | y), 1) if x or y else 1.0


def top(raw):
    cutoff = np.sort(raw)[-min(10, len(raw))]
    return np.flatnonzero(raw >= cutoff)
