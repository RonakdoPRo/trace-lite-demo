"""Independent stories with stipulated labels only on their final event."""

import csv
from datetime import datetime, timedelta
from io import StringIO

from trace_lite.data import COLUMNS


def journal(rows):
    buf = StringIO()
    writer = csv.writer(buf)
    writer.writerow(COLUMNS)
    for i, (minute, sender, receiver, value) in enumerate(rows):
        t = datetime(2026, 12, 1, 12) + timedelta(minutes=minute)
        writer.writerow([f"X{i}", t.isoformat(sep=" "), sender, receiver, value, "mobile", "Город", 90])
    return buf.getvalue().encode()


prior = [(1440 * k, "A", "shop", 5000) for k in range(5)]
pool = [(i * 120, f"S{i}", "A", 10000 + 2000 * i) for i in range(6)]
CASES = [
    ("Продукты", 0, [(0, "A", "B", 3200)]),
    ("Первый платёж за технику", 0, [(0, "A", "B", 630000)]),
    ("Ежедневный абонемент", 0, prior),
    ("Разовая покупка машины", 0, prior + [(10000, "A", "dealer", 3900000)]),
    ("Аренда каждый месяц", 0, [(i * 43200, "A", "B", 320000) for i in range(5)]),
    ("Билеты для друзей", 0, [(0, "A", "B", 34000), (5, "A", "C", 41000), (8, "A", "D", 35000)]),
    ("Возврат продавца", 0, [(0, "A", "B", 40000), (10, "B", "A", 40000)]),
    ("Членские взносы", 0, [(i * 15, f"S{i}", "club", 5500) for i in range(8)]),
    ("Покупка на общий сбор", 0, pool + [(750, "A", "store", 86000)]),
    ("Быстрый транзит", 1, [(0, "A", "B", 88000), (18, "B", "C", 79000)]),
    ("Каскад", 1, [(0, "A", "B", 60000), (52, "B", "C", 50000), (99, "C", "D", 45000)]),
    ("Треугольник", 1, [(0, "A", "B", 25000), (122, "B", "C", 24000), (315, "C", "A", 23200)]),
    ("Вывод сбора", 1, pool + [(800, "A", "exit", 85000)]),
    ("Дробление", 1, [(i * 55, "A", "B", 49800 + i * 10) for i in range(3)]),
    ("Ночная рассылка", 1, [(840 + i * 4, "A", f"B{i}", 30000) for i in range(4)]),
    ("Медленная пересылка", 1, [(0, "A", "B", 96000), (310, "B", "C", 93000)]),
    ("Расход по частям", 1, [(0, "A", "B", 95000), (24, "B", "C", 30000), (43, "B", "D", 60000)]),
]
