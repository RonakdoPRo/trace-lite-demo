"""Scoring on arrival. Mutually dependent flow signals compete for one slot."""

from .data import interval, money
from .graph import CASCADE, LOOP, PAIR

NONE = "Проверенные признаки не обнаружены."
LOW, MID, HIGH = "Низкий", "Средний", "Высокий"
SWEEP, SPLIT, BURST, COLLECT = "Вывод сбора", "Дробление", "Рассылка", "Сбор"
AMOUNT, NIGHT = "Сумма", "Ночь"


def level(score):
    return HIGH if score >= 70 else MID if score >= 40 else LOW


def time_signals(t, f):
    # A neural vote only changes a matching, explainable flow. Never score the vote alone.
    vote = f["network"]
    bonus = round(12 * vote / 100)
    if f["fast_pair"] and f["new_recipient"] and not f["cascade"]:
        yield (
            78 + bonus,
            PAIR,
            f"Через {interval(f['match_gap'])} после {f['near_match']} отправлено "
            f"{100 * f['match_ratio']:.1f}% поступления новому получателю.",
        )
    if f["short_fan"] and (
        f["to_peers_5m"] >= 2 or f["to_total_5m"] + t.amount >= 100000 or f["watched"]
    ):
        yield (
            30 if f["to_peers_5m"] >= 2 else 18,
            COLLECT,
            f"На тот же счёт поступили переводы от разных отправителей. После {f['near_peer']} "
            f"прошло {interval(f['to_gap'])}. За 5 минут поступило {money(f['to_total_5m'] + t.amount)}.",
        )
    if f["rapid_pool"]:
        note = " из разных банков" if f["multi_bank"] else ""
        yield (
            74 + bonus + (4 if note else 0),
            "Сведение",
            f"За 5 минут получено {money(f['in_sum_5m'])} от {f['in_peers_5m']} отправителей{note}. "
            f"Через {interval(f['in_gap'])} после {f['near_in']} ушло {100 * f['pool_ratio']:.1f}% этих денег.",
        )
    if f["fast_split"]:
        yield (
            72 + bonus,
            "Разделение",
            f"За {interval(f['in_gap'])} после {f['near_in']} разным получателям отправлено "
            f"{100 * f['parts_ratio']:.1f}% поступления в несколько платежей.",
        )
    if f["grouped"]:
        yield (
            62 + bonus,
            "Расход по частям",
            f"За сутки поступили деньги минимум от четырёх отправителей. Несколькими переводами "
            f"разным получателям отправлено {100 * f['fund_ratio']:.1f}% поступлений.",
        )
    # Outside the short window require corroboration and a single unspent inflow.
    supported = (
        vote >= 70
        and 300 < f["in_gap"] <= 3600
        and 0.5 <= f["in_ratio"] < 0.8
        and f["new_recipient"]
        and f["in_n_1h"] == 1
        and f["out_n_1h"] == 0
        and t.sender_account != t.receiver_account
    )
    if (
        supported
        or f["partial"]
        or (f["watched"] and f["in_gap"] <= 300 and 0.3 <= f["in_ratio"] < 0.5)
    ):
        yield (
            (46 if supported else 60 if f["partial"] else 46) + bonus,
            "Частичная пересылка",
            f"Через {interval(f['in_gap'])} после {f['near_in']} на третий счёт отправлено "
            f"{100 * f['in_ratio']:.1f}% поступления.",
        )
    if f["similar_pair_count"] >= 2:
        yield (
            26,
            "Повторный перевод",
            f"За 5 минут на один счёт ушло {f['similar_pair_count'] + 1} похожих переводов. "
            f"С предыдущего прошло {interval(f['pair_gap'])}.",
        )


def flow_signals(t, f, routes):
    if "network" in f:
        yield from time_signals(t, f)
    for path in routes:
        first = path.steps[0]
        elapsed = interval((t.timestamp - first.timestamp).total_seconds())
        pct = float(100 * t.amount / first.amount)
        if path.kind == LOOP:
            yield (
                92,
                LOOP,
                f"Через {path.ids[0]} и {path.ids[1]} к исходному счёту вернулось {pct:.1f}% за {elapsed}.",
            )
        elif path.kind == CASCADE:
            yield (
                88 + round(7 * f["network"] / 100) if f.get("fast_pair") else 88,
                CASCADE,
                f"После {path.ids[0]} и {path.ids[1]} через двух посредников прошло {pct:.1f}% стартовой суммы за {elapsed}.",
            )
        else:
            yield (
                74,
                PAIR,
                f"Через {elapsed} после {first.transaction_id} отправлено дальше {pct:.1f}% от {money(first.amount)}.",
            )
    if f["sweep"]:
        total = f["in_sum_36h"]
        yield (
            86,
            SWEEP,
            (
                f"За 36 ч поступило {money(total)} от {f['in_peers_36h']} отправителей. "
                f"Первый расход в этом окне — {100 * t.amount / total:.1f}% сбора."
            ),
        )
    if f["repeats"]:
        n = f["repeats"]
        yield (
            (82 if n >= 3 else 72 if n == 2 else 24),
            SPLIT,
            (
                f"За 6 ч одному получателю чуть ниже {money(f['limit'])} отправлено платежей — {n}."
            ),
        )
    n = f["destinations"]
    if n >= 2:
        points = (76 if n >= 3 else 70) if f["night"] else (45 if n >= 3 else 15)
        yield (
            points,
            BURST,
            f"За 15 минут с этого счёта отправлены переводы {n} разным получателям.",
        )
    n = f["in_senders"]
    if n >= 5:
        points = 18
        if f["in_values"] >= 3 and f["in_total"] >= 100000:
            points = 70 if n >= 7 and f["in_total"] >= 150000 else 52
        # Many payers every day are common for shops. Never suppress actual onward flows.
        regular = f.get("regular_target", False)
        note = ""
        if regular:
            note = " Похожий поток уже был в предыдущие дни."
        elif f.get("repeat_payers", 0) >= 2:
            note = " Несколько отправителей уже платили на этот счёт за сутки."
        elif f.get("shared_payers", 0) >= 2:
            note = " У нескольких отправителей есть и другой общий получатель за сутки."
        if note:
            points = min(points, 18)
        yield (
            points,
            COLLECT,
            f"За 24 ч у получателя {n} отправителей на {money(f['in_total'])}. Разных сумм — {f['in_values']}."
            + note,
        )


def score(t, f, routes):
    signals = list(flow_signals(t, f, routes))
    winners = [max(signals, key=lambda v: v[0])] if signals else []
    if f.get("watched"):
        note = f"В CSV есть учебная отметка банка ({f['bank_note']})."
        if winners:
            points, signal, why = winners[0]
            winners[0] = (min(96, points + 12), signal, why + " " + note)
        else:
            winners.append((16, "Банк", note))
    base = f["median_out"]
    if base is not None:
        ratio = t.amount / base
        if ratio >= 5:
            weight = 50 if ratio >= 25 else 36 if ratio >= 10 else 22
            winners.append(
                (
                    weight,
                    AMOUNT,
                    f"Сумма в {ratio:.1f} раза больше медианы {money(base)} по {f['history_n']} прошлым исходящим.",
                )
            )
    elif t.amount >= 100000:
        winners.append(
            (
                40 if t.amount >= 500000 else 20,
                AMOUNT,
                f"Крупная сумма {money(t.amount)}. Для медианы мало истории, прошлых исходящих — {f['history_n']}.",
            )
        )
    if f["night"]:
        winners.append((12, NIGHT, f"Ночное время перевода — {t.timestamp:%H:%M:%S}."))
    # A single sequence cannot collect several votes. Night is already part of the burst rule.
    contributions = [v[0] for v in winners]
    if winners and (
        winners[0][0] >= 70
        or winners[0][1] in ("Частичная пересылка", "Расход по частям")
    ):
        contributions[1:] = [value // 4 for value in contributions[1:]]
    if winners and winners[0][1] == BURST and f["night"]:
        # The night effect is already in the burst weight.
        winners.pop()
        contributions.pop()
    # Display the actual contribution of each factor, including the score ceiling.
    points = 0
    for i, value in enumerate(contributions):
        contributions[i] = min(100 - points, value)
        points += contributions[i]
    return dict(
        risk_score=points,
        contributions=tuple(contributions),
        level=level(points),
        reasons=tuple(w[2] for w in winners) or (NONE,),
        signals=tuple(w[1] for w in winners),
        flow_points=max((s[0] for s in signals), default=0),
    )
