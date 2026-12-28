"""Reproducible comparison. All output goes to reports/, never to results.csv."""

import json
import logging
from importlib.metadata import version
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from sklearn.ensemble import IsolationForest
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from trace_lite.analysis import analyze
from trace_lite.data import DEMO, money
from trace_lite.graph import history, recent

from .controls import CASES, journal
from .neural import Reconstruction, reload_error
from .protocol import (
    FEATURES,
    SEED,
    SEEDS,
    WINDOWS,
    boundaries,
    hybrid,
    jaccard,
    matrix,
    rank,
    top,
)

OUT = Path("reports")


class Forest:
    def __init__(self, samples, seed):
        self.pipeline = make_pipeline(
            StandardScaler(),
            IsolationForest(
                n_estimators=160, max_samples=samples, random_state=seed, contamination="auto", n_jobs=1
            ),
        )

    def fit(self, x):
        self.pipeline.fit(x)
        return self

    def raw(self, x):
        return -self.pipeline.score_samples(x)


def partition(times, ends):
    periods = []
    for label, left, right in zip(["train", "validation", "holdout"], [0, *ends[:2]], ends):
        periods.append(
            dict(
                period=label, n=right - left, start=str(times.iloc[left]), end=str(times.iloc[right - 1])
            )
        )
    return periods


def canonical(x, times):
    """Keep order across timestamps, resolve ties using numeric features only."""
    order = sorted(range(len(x)), key=lambda i: (times.iloc[i], *x[i]))
    return x[order]


def select(train, val):
    # No holdout parameter. Pick IF by stability, AE by validation reconstruction.
    candidates = []
    for size in (64, 128):
        fits = [Forest(size, seed).fit(train) for seed in SEEDS]
        leaders = [top(model.raw(val)) for model in fits]
        agreement = float(np.mean([jaccard(leaders[0], idx) for idx in leaders[1:]]))
        candidates.append((agreement, size, fits))
    _, samples, forests = max(candidates, key=lambda row: (row[0], row[1]))
    encoders = [Reconstruction(z, SEED).fit(train) for z in (3, 6)]
    errors = [float(m.raw(val).mean()) for m in encoders]
    auto = encoders[int(np.argmin(errors))]
    settings = dict(
        IF_validation_top10_jaccard={size: score for score, size, _ in candidates},
        IF_samples=samples,
        AE_validation_mse=dict(zip((3, 6), errors)),
        AE_z=auto.z,
        AE_train_mse=float(auto.raw(train).mean()),
    )
    return settings, forests, [auto] + [Reconstruction(auto.z, s).fit(train) for s in SEEDS[1:]]


def metrics(window, part, method, values, rules):
    high = values >= 70
    return dict(
        window=window,
        period=part,
        method=method,
        n=len(high),
        alerts=int(high.sum()),
        rate=round(float(high.mean()), 4),
        extra_vs_rules=int((high & (rules < 70)).sum()),
        missed_rule_alerts=int((~high & (rules >= 70)).sum()),
    )


def controls(train_median, forests, auto, ref_if, ref_ae):
    stories = []
    for title, label, rows in CASES:
        r = analyze(journal(rows))
        last = r.transactions.iloc[-1]
        xx = matrix(r, 0, reference=train_median).to_numpy()[-1:]
        iscore = rank(forests.raw(xx), ref_if)
        ascore = rank(auto.raw(xx), ref_ae)
        combined = hybrid(np.array([last.risk_score]), iscore, np.array([last.flow_points]))
        stories.append(
            dict(
                scenario=title,
                label=label,
                rules=last.risk_score,
                forest=iscore[0],
                hybrid=combined[0],
                autoencoder=ascore[0],
                reason=" ".join(last.reasons),
            )
        )
    data = pd.DataFrame(stories)
    data.to_csv(OUT / "controls.csv", index=False)
    summary = []
    for name in ["rules", "forest", "hybrid", "autoencoder"]:
        flagged = data[name] >= 70
        yes = data.label.eq(1)
        tp = int((flagged & yes).sum())
        fp = int((flagged & ~yes).sum())
        fn = int((~flagged & yes).sum())
        summary.append(
            dict(
                method=name,
                tp=tp,
                fp=fp,
                fn=fn,
                synthetic_precision=round(tp / (tp + fp), 4) if tp + fp else None,
                synthetic_recall=round(tp / (tp + fn), 4),
            )
        )
    pd.DataFrame(summary).to_csv(OUT / "controls_metrics.csv", index=False)


def describe(r, tid):
    x = r.transactions.loc[tid]
    f = r.features.loc[tid]
    ids = []
    for incoming in (True, False):
        ids += [
            p.transaction_id
            for p in recent(history(r.graph, x.sender_account, incoming), x.timestamp, 24)
        ]
    text = (
        f"{money(x.amount)}. Исходящих ранее — {f.history_n}. "
        f"За прошлые 24 ч у отправителя входящих {f.in_n_24h} на {money(f.in_sum_24h)}, "
        f"исходящих {f.out_n_24h} на {money(f.out_sum_24h)}. "
        f"Новый получатель — {'да' if f.new_recipient else 'нет'}. "
        f"У получателя за 24 ч отправителей с учётом текущего — {f.in_senders}."
    )
    return text, " ".join(ids)


def replay_checks(r, a, models, refs):
    df = pd.read_csv(DEMO, dtype=str)
    frame = matrix(r, a)
    mapping = {t: f"k{j}" for j, t in enumerate(reversed(df.transaction_id))}
    names = {t: f"Z{j}" for j, t in enumerate(reversed(r.accounts.index))}
    changed = df.copy()
    changed.transaction_id = changed.transaction_id.map(mapping)
    for key in ("sender_account", "receiver_account"):
        changed[key] = changed[key].map(names)
    changed = changed.sample(frac=1, random_state=8)
    tests = {
        "rename_shuffle": changed,
        "prefix": df.iloc[:-58],
        "append": pd.concat(
            [
                df,
                pd.DataFrame(
                    [
                        dict(
                            df.iloc[0].to_dict(),
                            timestamp="2027-01-01 01:01:01",
                            transaction_id="future",
                            amount="99999999",
                        )
                    ]
                ),
            ]
        ),
    }
    for label, modified in tests.items():
        other = analyze(modified.to_csv(index=False).encode())
        take = min(len(frame), len(modified))
        keys = [mapping[i] if label == "rename_shuffle" else i for i in frame.index[:take]]
        new = matrix(other, a).loc[keys].to_numpy()
        expected = frame.to_numpy()[:take]
        np.testing.assert_array_equal(expected, new)
        np.testing.assert_array_equal(
            r.transactions.risk_score.iloc[:take], other.transactions.loc[keys, "risk_score"]
        )
        for model, reference in zip(models, refs):
            np.testing.assert_array_equal(
                rank(model.raw(expected[a:]), reference), rank(model.raw(new[a:]), reference)
            )
    origin = analyze(journal([(0, "A", "B", 40000), (10, "B", "C", 38000)]))
    flipped = analyze(journal([(0, "A", "B", 40000), (10, "C", "B", 38000)]))
    assert origin.routes and not flipped.routes
    assert matrix(origin, 1).transit.iloc[-1] != matrix(flipped, 1).transit.iloc[-1]
    return list(tests) + ["reverse_direction"]


def run():
    torch.set_num_threads(1)
    logging.getLogger("pytorch_lightning").setLevel(logging.ERROR)
    OUT.mkdir(exist_ok=True)
    result = analyze(DEMO.read_bytes())
    tx = result.transactions
    spec = dict(
        versions={
            k: version(k)
            for k in ("numpy", "pandas", "scikit-learn", "torch", "pytorch-lightning", "networkx")
        },
        features=FEATURES,
        seeds=SEEDS,
        trees=160,
        optimizer="Adam",
        lr=0.003,
        epochs=25,
        batch_size=64,
        architecture="25-16-z-16-25, ReLU, linear output",
        device="CPU",
        windows=[],
        calibration="train ECDF, linear knots (0,0),(.9,40),(.97,70),(1,100), floor",
    )
    comparisons, stability = [], []
    for window in WINDOWS:
        a, b, c = boundaries(tx.timestamp, window)
        tag = f"{a}/{b - a}/{c - b}"
        frame = matrix(result, a)
        x = frame.to_numpy()
        fit = canonical(x[:a], tx.timestamp.iloc[:a])
        settings, forests, autos = select(fit, x[a:b])
        settings["periods"] = partition(tx.timestamp, (a, b, c))
        settings["fallback_median"] = float(np.median(tx.amount.iloc[:a].astype(float)))
        spec["windows"].append(settings)
        forest, auto = forests[0], autos[0]
        ref_if, ref_ae = forest.raw(fit), auto.raw(fit)
        # The specifications are locked before computing the final block.
        if window == WINDOWS[-1]:
            (OUT / "config.json").write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n")
            auto.save(OUT / "autoencoder.npz", ref_ae)
            controls(settings["fallback_median"], forest, auto, ref_if, ref_ae)
        summaries = []
        for part, lo, hi in [("validation", a, b), ("holdout", b, c)]:
            chunk = x[lo:hi]
            rules = tx.risk_score.to_numpy()[lo:hi]
            anomaly = forest.raw(chunk)
            errors = auto.raw(chunk)
            iv = rank(anomaly, ref_if)
            scores = dict(
                rules=rules,
                forest=iv,
                hybrid=hybrid(rules, iv, tx.flow_points.to_numpy()[lo:hi]),
                autoencoder=rank(errors, ref_ae),
            )
            for method, values in scores.items():
                comparisons.append(metrics(tag, part, method, values, rules))
            for kind, members in (("forest", forests), ("autoencoder", autos)):
                best = top(members[0].raw(chunk))
                for alt in members[1:]:
                    stability.append(
                        dict(
                            window=tag,
                            period=part,
                            method=kind,
                            seed=alt.seed if kind == "autoencoder" else alt.pipeline[-1].random_state,
                            top10_jaccard=round(jaccard(best, top(alt.raw(chunk))), 4),
                        )
                    )
            if window == WINDOWS[-1]:
                np.testing.assert_allclose(
                    reload_error(OUT / "autoencoder.npz", chunk), errors, atol=1e-6
                )
                summaries.append(
                    pd.DataFrame(
                        dict(period=part, **scores, if_anomaly=anomaly, ae_mse=errors),
                        index=tx.index[lo:hi],
                    )
                )
        if window == WINDOWS[-1]:
            comparison = pd.concat(summaries)
            warmup = pd.DataFrame(
                dict(period="warmup", rules=tx.risk_score.iloc[:a], hybrid=tx.risk_score.iloc[:a])
            )
            pd.concat([warmup, comparison]).to_csv(OUT / "scores.csv", float_format="%.8g")
            extra = comparison[
                (comparison.rules < 70)
                & (comparison[["forest", "autoencoder", "hybrid"]].max(axis=1) >= 70)
            ].copy()
            extra[["facts", "previous_ids"]] = pd.DataFrame(
                [describe(result, k) for k in extra.index],
                index=extra.index,
                columns=["facts", "previous_ids"],
            )
            extra.to_csv(OUT / "additional.csv", float_format="%.8g")
            ablations = []
            for j, name in enumerate(FEATURES):
                candidate = Forest(settings["IF_samples"], SEED).fit(np.delete(fit, j, axis=1))
                ablations.append(
                    dict(
                        removed=name,
                        validation_top10_jaccard=round(
                            jaccard(
                                top(forest.raw(x[a:b])), top(candidate.raw(np.delete(x[a:b], j, axis=1)))
                            ),
                            4,
                        ),
                    )
                )
            pd.DataFrame(ablations).sort_values("validation_top10_jaccard").to_csv(
                OUT / "ablation.csv", index=False
            )
            checks = replay_checks(result, a, (forest, auto), (ref_if, ref_ae))
            (OUT / "checks.json").write_text(
                json.dumps(dict(passed=checks + ["AE_weights_reload"]), indent=2) + "\n"
            )
    pd.DataFrame(comparisons).to_csv(OUT / "comparison.csv", index=False)
    pd.DataFrame(stability).to_csv(OUT / "stability.csv", index=False)
    print(pd.DataFrame(comparisons).tail(8).to_string(index=False))


if __name__ == "__main__":
    run()
