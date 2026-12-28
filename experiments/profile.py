"""Descriptive profile, independent of model training."""

from pathlib import Path

import pandas as pd

from trace_lite.analysis import analyze
from trace_lite.data import DEMO
from trace_lite.graph import LOOP


def profile():
    r = analyze(DEMO.read_bytes())
    tx = r.transactions
    f = r.features
    amounts = tx.amount.astype(float)
    counts = tx.groupby(["sender_account", "receiver_account"]).size()
    same = tx.timestamp.duplicated(keep=False)
    summary = [
        "# Профиль конкурсного журнала",
        "",
        f"Из {len(tx)} записей уникальных ID — {tx.index.nunique()}. Счетов — {len(r.accounts)}. "
        f"Пустых ячеек в восьми полях — {int(pd.read_csv(DEMO).isna().sum().sum())}. Оборот — {tx.amount.sum():,} ₸.",
        f"Период с {tx.timestamp.min()} по {tx.timestamp.max()}. Различных меток — {tx.timestamp.nunique()}. "
        f"В один момент записаны {', '.join(tx.index[same])}. До завершения группы граф не обновляется.",
        f"Направленных пар — {len(counts)}, с повторами — {(counts > 1).sum()}. Максимум на одну пару — {counts.max()}. "
        f"Полных повторов по всем полям кроме ID — {tx.drop(columns='transaction_id').iloc[:, :7].duplicated().sum()}.",
        "",
        "## Суммы в тенге",
        "",
        "|Квантиль|Весь журнал|Начальные 60%|",
        "|---|---:|---:|",
    ]
    for q in [0, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95, 0.99, 1]:
        summary.append(f"|{q:.0%}|{amounts.quantile(q):,.2f}|{amounts.iloc[:600].quantile(q):,.2f}|")
    summary += [
        "",
        "## Длина истории",
        "",
        "|Направление|Счетов без операций|Мин.|Медиана|90%|Макс.|",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for d, label in [("in_n", "Входящие"), ("out_n", "Исходящие")]:
        x = r.accounts[d]
        summary.append(
            f"|{label}|{(x == 0).sum()}|{x.min()}|{x.median():g}|{x.quantile(0.9):g}|{x.max()}|"
        )
    summary += [
        "",
        f"Без истории отправителя — {(f.history_n == 0).sum()} операций, с менее чем тремя исходящими — {(f.history_n < 3).sum()}. "
        f"В остальных {int((f.history_n >= 3).sum())} случаях доступна личная медиана.",
        "",
        "## Пересечение сигналов",
        "",
        f"Парный транзит — {f.transit.sum()} операций. Каскад — {f.cascade.sum()}, вне парного правила — {(f.cascade & ~f.transit).sum()}. "
        "Каскад подтверждает глубину пути, но не расширяет множество конечных операций. Отдельного сложения нет.",
        f"Вывод сбора — {f.sweep.sum()}, из них вне транзита — {(f.sweep & ~f.transit).sum()}. "
        f"Замкнутый путь — {f.loop.sum()}, вне транзита — {(f.loop & ~f.transit).sum()}.",
        "",
    ]
    for tid in f.index[f.sweep | f.loop]:
        summary.append(
            f"- **{tid}** · {tx.at[tid, 'reasons'][0]} Связанные ID — "
            + (
                ", ".join(f.at[tid, "source_ids"])
                or ", ".join(next(x.ids[:-1] for x in r.routes if x.kind == LOOP and x.ids[-1] == tid))
            )
            + "."
        )
    summary += [
        "",
        "## Что может выдать генератор",
        "",
        "Числовой суффикс ID растёт вместе с датой. Близкие номера, порядок строк и имена узлов исключены из входов моделей. "
        "Каналы, города, возраст и точная секунда также исключены. Например, у 11 поступлений перед T000319 одинаковое число секунд, 43. Серия могла быть создана смещениями на целые минуты. "
        "Группы одинаковых взносов, округление и краткий всплеск массовых выплат могут имитировать подозрительную активность. "
        "В данных нет назначения платежа или баланса. Распределения всего месяца служат только для описания.",
        "",
        "Повторить из корня проекта командой `python -m experiments.profile`.",
    ]
    Path("reports").mkdir(exist_ok=True)
    Path("reports/profile.md").write_text("\n".join(summary) + "\n", encoding="utf-8")


if __name__ == "__main__":
    profile()
