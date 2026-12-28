"""Compare two frozen modes. No fitting or labels from user CSVs."""

import argparse
from pathlib import Path

import pandas as pd

from trace_lite.analysis import analyze
from trace_lite.export import results_csv
from trace_lite.ui import display_data


def compare(path, out):
    raw = path.read_bytes()
    base = analyze(raw)
    result = analyze(raw, experimental=True)
    t = result.transactions
    a, b, c = t.standard_score, t.pilot_score, t.risk_score
    assert a.equals(base.transactions.risk_score) and ((c == a) | (c == b)).all()
    view = display_data(result, False)
    assert {r["id"]: r["score"] for r in view["tx"]} == c.to_dict()
    assert view["csv"].encode() == results_csv(result)
    assert all(
        1 <= len(r["reasons"]) <= 3 and sum(r["points"]) == r["score"]
        for r in view["tx"]
    )
    out.mkdir(exist_ok=True, parents=True)
    report = t[
        ["transaction_id", "standard_score", "pilot_score", "risk_score", "level"]
    ].copy()
    report["reasons"] = t.reasons.str.join(" ")
    report["change"] = c - a
    report.sort_values("change", ascending=False).to_csv(
        out / (path.stem + "_comparison.csv"), index=False, encoding="utf-8-sig"
    )
    (out / (path.stem + "_pilot.csv")).write_bytes(results_csv(result))
    info = dict(
        file=path.name,
        n=len(t),
        standard=int((a >= 70).sum()),
        model=int((b >= 70).sum()),
        raised=int((b > a).sum()),
        additional=int(((a < 70) & (b >= 70)).sum()),
        from_zero=int(((a == 0) & (b >= 70)).sum()),
        experimental=int((c >= 70).sum()),
    )
    print(info, flush=True)
    return info


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    parser.add_argument("--out", type=Path, default=Path("output/pilot"))
    args = parser.parse_args()
    files = sorted(args.input.glob("*.csv")) if args.input.is_dir() else [args.input]
    if (
        any(
            (args.out / (p.stem + suffix)).resolve() in [v.resolve() for v in files]
            for p in files
            for suffix in ("_pilot.csv", "_comparison.csv")
        )
        or not files
    ):
        parser.error("Выберите папку с CSV и отдельную папку результатов")
    pd.DataFrame([compare(p, args.out) for p in files]).to_csv(
        args.out / "summary.csv", index=False
    )
