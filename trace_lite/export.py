"""Run python -m trace_lite.export to regenerate the contest file."""

import argparse
from pathlib import Path

from .analysis import Analysis, analyze
from .data import DEMO


def results_csv(result: Analysis) -> bytes:
    df = result.transactions[["transaction_id", "risk_score"]]
    return df.to_csv(index=False, lineterminator="\n").encode("utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=DEMO)
    parser.add_argument("--output", type=Path, default=Path("results.csv"))
    parser.add_argument("--experimental", action="store_true")
    args = parser.parse_args()
    if args.experimental and args.output.resolve() == DEMO.parents[1] / "results.csv":
        parser.error(
            "Используйте --output pilot-results.csv для экспериментальных оценок."
        )
    if args.input.resolve() == args.output.resolve():
        parser.error("Выберите другой путь для результата.")
    result = analyze(args.input.read_bytes(), experimental=args.experimental)
    args.output.write_bytes(results_csv(result))
    print(
        f"{args.output} · {len(result.transactions)} операций · {len(result.accounts)} счетов"
    )


def account_csv(result: Analysis, account: str) -> bytes:
    """Chronological dossier. A self-transfer is listed once in each direction."""
    import pandas as pd

    stats = result.accounts.loc[account]
    pieces = []
    for inward, label, peer in [
        (True, "Входящий", "sender_account"),
        (False, "Исходящий", "receiver_account"),
    ]:
        leg = result.ledger(account, inward)
        rows = leg[
            [
                "transaction_id",
                "timestamp",
                "sender_account",
                "receiver_account",
                "amount",
                "risk_score",
                "level",
            ]
        ].copy()
        rows.insert(0, "account", account)
        rows["direction"] = label
        rows["counterparty"] = leg[peer]
        rows["reasons"] = leg.reasons.str.join(" ")
        rows["account_score"] = stats.risk_score
        rows["account_level"] = stats.level
        rows["account_reason"] = " ".join(stats.reasons)
        for field in ("in_n", "in_sum", "out_n", "out_sum"):
            rows[field] = stats[field]
        pieces.append(rows)
    report = pd.concat(pieces).sort_values("timestamp", kind="stable")
    return report.to_csv(index=False, lineterminator="\n").encode("utf-8-sig")


if __name__ == "__main__":
    main()
