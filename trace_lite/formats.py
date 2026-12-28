"""Adapt common synthetic KZT ledgers to one schema without guessing transfer direction."""

import csv
import io
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from hashlib import sha256

import pandas as pd


class InvalidCSV(ValueError):
    pass


MAPPING = {
    "sender_account": "Отправитель",
    "receiver_account": "Получатель",
    "timestamp": "Дата и время или дата",
    "amount": "Сумма в тенге",
    "time": "Время отдельно",
    "transaction_id": "ID операции",
    "sender_bank": "Банк отправителя",
    "receiver_bank": "Банк получателя",
    "sender_bank_watch": "Метка банка отправителя",
    "receiver_bank_watch": "Метка банка получателя",
    "bank_watch": "Общая метка банка",
    "currency": "Валюта",
    "city": "Город",
    "channel": "Канал",
    "sender_account_age_days": "Возраст счёта в днях",
}


class MappingNeeded(InvalidCSV):
    def __init__(self, message, raw, names):
        super().__init__(message)
        auto = {
            name: str(i)
            for i, name in enumerate(names)
            if name in MAPPING and names.count(name) == 1
        }
        if "date" in names and "timestamp" not in auto:
            auto["timestamp"] = str(names.index("date"))
        self.options = dict(headers=raw, auto=auto, labels=MAPPING, message=message)


def mapped_fields(raw, mapping):
    if not isinstance(mapping, dict) or any(name not in MAPPING for name in mapping):
        raise InvalidCSV("Выберите поля из списка.")
    names = [None] * len(raw)
    for field, index in mapping.items():
        if index in (None, ""):
            continue
        if str(index) not in {str(i) for i in range(len(raw))}:
            raise InvalidCSV("Выберите столбец этого файла.")
        i = int(index)
        if names[i] is not None:
            raise InvalidCSV("Столбец «" + raw[i] + "» выбран дважды.")
        names[i] = field
    if "timestamp" not in names:
        raise InvalidCSV("Выберите столбец даты и времени.")
    if "time" in names:
        names[names.index("timestamp")] = "date"
    return names


STYLES = {
    "compact": "Короткая таблица",
    "ru": "Время и суммы по-русски",
    "split": "Дата и время отдельно",
    "banks": "Переводы между банками",
    "statement": "Выписка со списаниями и зачислениями",
    "kz": "Қазақша",
}
ALIASES = {
    "transaction_id": "id|txid|txnid|transferid|paymentid|operationid|reference|номер|номер операции|операция|id операции|ид операции|код операции|id транзакции|идентификатор|идентификатор операции|транзакция id|операция коды",
    "timestamp": "datetime|operationdatetime|transactiondate|transactiontime|transactiondatetime|createdat|paidat|bookingdate|дата и время|дата время|время операции|время перевода|метка времени|күні мен уақыты|дата и время операции",
    "date": "date|operationdate|дата|дата операции|дата перевода|күні|күн",
    "time": "time|время|уақыт|уақыты",
    "sender_account": "sender|senderid|senderaccountid|debitaccount|from|fromaccount|accountfrom|source|sourceaccount|origin|payer|payeraccount|senderaccountnumber|debtoraccount|senderiban|fromiban|отправитель|счет отправителя|счет списания|плательщик|счет плательщика|откуда|жөнелтуші|жіберуші|жіберуші шоты",
    "receiver_account": "receiver|receiverid|receiveraccountid|creditaccount|payeeaccount|to|toaccount|accountto|recipient|recipientaccount|destination|dest|destaccount|destinationaccount|target|targetaccount|beneficiary|beneficiaryaccount|receiveraccountnumber|payee|creditoraccount|receiveriban|toiban|получатель|счет получателя|счет зачисления|куда|алушы|алушы шоты",
    "amount": "value|sum|amountkzt|sumkzt|сумма|сумма тенге|сумма тг|сумма перевода|сумма операции|сумма kzt|сома|сомасы|сома теңге",
    "channel": "канал|канал перевода|арна|paymentchannel|method",
    "city": "город|қала",
    "sender_account_age_days": "возраст счета|возраст счета дней|возраст счета отправителя|возраст счета отправителя дней|accountagedays|age_days",
    "sender_bank": "frombank|банкотправителя|банк отправления|sourcebank|payerbank|банк списания|жіберуші банкі",
    "receiver_bank": "tobank|банкполучателя|банк назначения|recipientbank|destinationbank|targetbank|банк зачисления|алушы банкі",
    "bank_watch": "bankrisk|bankflag|bankriskflag|подозрительный банк|метка банка|риск банка|банк под наблюдением",
    "sender_bank_watch": "senderbankrisk|senderbankflag|риск банка отправителя|метка банка отправителя",
    "receiver_bank_watch": "receiverbankrisk|receiverbankflag|риск банка получателя|метка банка получателя",
    "currency": "валюта|ccy|валюта операции",
    "account": "счет|свой счет|iban|accountid",
    "counterparty": "контрагент|счет контрагента|counterpartyaccount|peer",
    "direction": "направление|тип операции|type",
    "debit": "расход|списание|дебет|withdrawal",
    "credit": "приход|зачисление|кредит|deposit",
}


def key(s):
    return re.sub(r"[^\w]|_", "", s.lower().replace("ё", "е"))


MAP = {
    key(name): col
    for col, names in ALIASES.items()
    for name in [col, *names.split("|")]
}
LOCAL = timezone(timedelta(hours=5))


def timestamp(s):
    if re.fullmatch(r"[0-9]{10}|[0-9]{13}", s):
        if len(s) == 13 and s[-3:] != "000":
            raise ValueError
        dt = datetime.fromtimestamp(int(s[:10]), LOCAL)
    else:
        # Local formats are day-first. A time is compulsory for the interval analysis.
        m = re.fullmatch(r"(\d{1,2})[./-](\d{1,2})[./-](\d{4})[ T](.+)", s)
        if m:
            d, mo, y, time = m.groups()
            s = f"{y}-{int(mo):02}-{int(d):02} {time}"
        s = s.replace("/", "-")
        if not re.fullmatch(
            r"\d{4}-\d{2}-\d{2}[ T]\d{1,2}:\d{2}(:\d{2}(\.0+)?)?(Z|[+-]\d\d:?\d\d)?", s
        ):
            raise ValueError
        dt = datetime.fromisoformat(re.sub(r"([ T])(\d):", r"\g<1>0\2:", s))
    if dt.tzinfo:
        dt = dt.astimezone(LOCAL).replace(tzinfo=None)
    if not 1900 <= dt.year <= 2200:
        raise ValueError
    return dt


def amount(s):
    s = re.sub(r"(?i)^(?:₸|KZT)\s*|\s*(?:₸|KZT|тг\.?|тенге)$", "", s).strip()
    if re.fullmatch(r"\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:[,.]\d{1,2})?", s):
        s = "".join(s.split())
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+\.\d{1,2}", s):
        s = s.replace(",", "")
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+,\d{1,2}", s):
        s = s.replace(".", "")
    return s.replace(",", ".")


def rows_of(payload):
    for codec in (
        ["utf-16"]
        if payload[:2] in (b"\xff\xfe", b"\xfe\xff")
        else ["utf-8-sig", "cp1251"]
    ):
        try:
            content = payload.decode(codec).lstrip("\r\n")
            break
        except UnicodeError:
            continue
    else:
        raise InvalidCSV("Не удалось прочитать текст. Сохраните CSV в UTF-8.")
    line = content.split("\n", 1)[0].rstrip("\r")
    options = ",;\t|"
    if len(line) == 5 and line[:4].lower() == "sep=" and line[-1] in options:
        sep = line[-1]
        content = content[len(line) :].lstrip("\r\n")
    else:
        sep = max(options, key=lambda d: len(next(csv.reader([line], delimiter=d))))
    reader = csv.reader(io.StringIO(content, newline=""), delimiter=sep, strict=True)
    raw = [s.strip() for s in next(reader, [])]
    names = [MAP.get(key(s), s) for s in raw]
    if any(x in ("date", "time") for x in names) or {
        "transactiondate",
        "transactiontime",
    } <= {key(s) for s in raw}:
        for i, header in enumerate(raw):
            if key(header) in ("transactiondate", "bookingdate", "operationdate"):
                names[i] = "date"
            if key(header) in ("transactiontime", "времяоперации", "времяперевода"):
                names[i] = "time"
    if len(set(raw)) != len(raw) or "" in names:
        raise InvalidCSV("В заголовке пустые или повторяющиеся имена колонок.")
    return raw, names, reader, codec, sep


def statement(row):
    if "debit" in row:
        debit, credit = amount(row["debit"]), amount(row["credit"])

        def nonzero(v):
            return bool(v and not re.fullmatch(r"0+(?:\.0+)?", v))

        out = nonzero(debit)
        if out == nonzero(credit):
            raise InvalidCSV("Укажите одну сумму в списании или зачислении.")
        row["amount"] = debit if out else credit
    else:
        direction = row["direction"].casefold()
        out = direction in (
            "out",
            "outgoing",
            "debit",
            "исходящий",
            "расход",
            "списание",
        )
        if not out and direction not in (
            "in",
            "incoming",
            "credit",
            "входящий",
            "приход",
            "зачисление",
        ):
            raise InvalidCSV("Неизвестное направление. Укажите incoming или outgoing.")
    a, b = row["account"], row["counterparty"]
    row["sender_account"], row["receiver_account"] = (a, b) if out else (b, a)


def watch(row):
    banks = []
    for name in ("bank", "sender_bank", "receiver_bank"):
        val = row.get(name + "_watch", "").casefold()
        if val in ("", "0", "false", "нет", "no", "low", "normal", "низкий", "обычный"):
            continue
        if val not in (
            "1",
            "true",
            "yes",
            "да",
            "высокий",
            "отмечен",
            "high",
            "watch",
            "risk",
            "подозрительный",
        ):
            raise InvalidCSV("Метка банка должна быть 1 или 0, да или нет.")
        selected = (
            [row.get(n) for n in ("sender_bank", "receiver_bank")]
            if name == "bank"
            else [row.get(name)]
        )
        if not any(selected):
            raise InvalidCSV("Для метки нужно указать название учебного банка.")
        banks.extend(v for v in selected if v)
    return ", ".join(dict.fromkeys(banks))


def normalize(payload, columns, mapping=None):
    raw, names, reader, codec, sep = rows_of(payload)
    if mapping is not None:
        names = mapped_fields(raw, mapping)
    elif len(set(names)) != len(names):
        raise MappingNeeded("Несколько столбцов подходят для одного поля.", raw, names)
    fields = set(names)
    bank_cols = ["sender_bank", "receiver_bank", "bank_note"]
    required = {"sender_account", "receiver_account", "amount", "timestamp"}
    split = "date" in fields and "time" in fields
    if split and "timestamp" in fields:
        raise InvalidCSV(
            "Неоднозначное время. Оставьте одну метку или пару дата и время."
        )
    if "date" in fields or "time" in fields:
        required.discard("timestamp")
    ledger = {"account", "counterparty"} <= fields
    if ledger:
        if fields.intersection(("sender_account", "receiver_account")):
            raise InvalidCSV(
                "В выписке укажите либо отправителя и получателя, либо счёт и контрагента."
            )
        required.difference_update(("sender_account", "receiver_account"))
        if fields.intersection(("debit", "credit")):
            if fields.intersection(("amount", "direction")):
                raise InvalidCSV("Выберите одну схему сумм и направления для выписки.")
            required.discard("amount")
            required.update(("debit", "credit"))
        else:
            required.add("direction")
    # Guard against partial edits of the eight-column competition file.
    if (
        mapping is None
        and len(set(raw) & set(columns)) == 7
        and not split
        and len(fields) <= 8
    ):
        required.update(columns)
    missing = required - fields
    if missing:
        message = (
            "Не хватает колонок "
            + ", ".join(sorted(missing))
            + ". Нужны дата со временем, отправитель, получатель и сумма."
        )
        if mapping is None and len(raw) >= 4:
            raise MappingNeeded(message, raw, names)
        raise InvalidCSV(message)
    rows = []
    ids = Counter()
    for cells in reader:
        if not cells:
            continue
        num = reader.line_num
        if len(cells) != len(names):
            raise InvalidCSV(
                f"Строка {num}. Ожидается {len(names)} полей, получено {len(cells)}."
            )
        row = {n: c.strip() for n, c in zip(names, cells) if n in ALIASES}
        try:
            if ledger:
                statement(row)
            if row.get("currency", "KZT").casefold() not in (
                "kzt",
                "₸",
                "тг",
                "тенге",
                "398",
            ):
                raise InvalidCSV("Поддерживаются только суммы в тенге.")
            if "timestamp" not in row:
                row["timestamp"] = (
                    row.get("date", "") + " " + row.get("time", "")
                ).strip()
            if not row["timestamp"]:
                raise InvalidCSV("Пустое обязательное значение в timestamp.")
            try:
                row["timestamp"] = timestamp(row["timestamp"])
            except (ValueError, OverflowError, OSError) as e:
                raise InvalidCSV(
                    "Некорректная дата или время. Пример — 15.11.2026 14:12:29."
                ) from e
            row["amount"] = amount(row["amount"])
            if "transaction_id" not in row:
                text = repr(sorted(row.items())).encode()
                code = sha256(text).hexdigest()[:16]
                ids[code] += 1
                row["transaction_id"] = f"TX-{code}-{ids[code]}"
            row["bank_note"] = watch(row)
        except InvalidCSV as e:
            raise InvalidCSV(f"Строка {num}. {e}") from e
        rows.append(
            [row.get(n, "" if n in bank_cols else "—") for n in columns + bank_cols]
        )
    if not rows:
        raise InvalidCSV("В файле есть заголовок, но нет операций.")
    df = pd.DataFrame(rows, columns=columns + bank_cols)
    style = (
        "Выписка"
        if ledger
        else "Раздельные дата и время"
        if split
        else "Конкурсный CSV"
        if set(columns) <= set(raw)
        else "Таблица переводов"
    )
    info = [
        style,
        {"utf-8-sig": "UTF-8", "cp1251": "Windows-1251", "utf-16": "UTF-16"}[codec],
        "табуляция" if sep == "\t" else f"разделитель «{sep}»",
    ]
    if ids:
        info.append("ID созданы при импорте")
    if mapping is not None:
        info[0] = "Столбцы выбраны вручную"
    df.attrs["format"] = " · ".join(info)
    return df, "sender_account_age_days" in fields
