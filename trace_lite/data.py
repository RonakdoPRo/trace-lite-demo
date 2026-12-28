"""Strict input contract for the teaching journal. Amounts in KZT."""

import csv
from decimal import Decimal
from pathlib import Path

import pandas as pd

from .formats import InvalidCSV, normalize

DEMO = Path(__file__).resolve().parents[1] / "data" / "transactions.csv"
COLUMNS = "transaction_id timestamp sender_account receiver_account amount channel city sender_account_age_days".split()
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def read_csv(payload: bytes, *, mapping=None) -> pd.DataFrame:
    try:
        df, has_age = normalize(payload, COLUMNS, mapping)
    except csv.Error as e:
        raise InvalidCSV(
            "Не удалось разобрать CSV. Проверьте кавычки и разделители."
        ) from e

    def check(mask, explanation):
        if mask.any():
            pos = mask[mask].index[0] + 1
            raise InvalidCSV(f"Запись № {pos}. {explanation}")

    for col in [*COLUMNS, "sender_bank", "receiver_bank"]:
        if col == "timestamp":
            continue
        if col in COLUMNS:
            check(df[col].eq(""), f"Пустое обязательное значение в {col}.")
        check(
            df[col].str.contains(r"[\x00-\x1f]"),
            f"Уберите управляющие символы из {col}.",
        )
    for col in ("transaction_id", "sender_account", "receiver_account"):
        check(
            df[col].str.match(r"^[=+@-]"),
            f"{col} не должен начинаться со знака формулы.",
        )
    check(
        df.transaction_id.duplicated(),
        "Повторяющийся transaction_id. Проверьте уникальность ID.",
    )
    check(
        ~df.amount.str.fullmatch(r"[0-9]{1,14}(?:\.[0-9]{1,2})?"),
        "Некорректная сумма. Введите число до 14 цифр с точкой и максимум двумя знаками после неё.",
    )
    df["amount"] = df.amount.map(Decimal)
    check(df.amount.le(0), "Сумма должна быть положительной.")
    if has_age:
        check(
            ~df.sender_account_age_days.str.fullmatch(r"[0-9]{1,8}"),
            "Возраст счёта задаётся целым числом дней от нуля.",
        )
        df["sender_account_age_days"] = df.sender_account_age_days.astype(int)
    else:
        df["sender_account_age_days"] = None
    return df.sort_values("timestamp", kind="stable").reset_index(drop=True)


def money(value):
    return (
        f"{value:,.2f}".rstrip("0").rstrip(".").replace(",", " ").replace(".", ",")
        + " ₸"
    )


def interval(seconds):
    minutes, s = divmod(int(seconds), 60)
    h, m = divmod(minutes, 60)
    return (f"{h} ч " if h else "") + f"{m:02} мин {s:02} с"
