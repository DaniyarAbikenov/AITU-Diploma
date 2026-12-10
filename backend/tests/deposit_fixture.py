"""Anonymised deposit statements of ForteBank and Bank CenterCredit (fictional people, numbers and amounts) with the
layouts of the real PDFs: a ruled table for ForteBank, plain text lines with a running balance for BCC."""
from tests.forte_fixture import _pdf
from tests.kaspi_fixture import font_available  # noqa: F401

OWNER, OWNER_IIN, OTHER = "ТЕСТОВА ТЕСТ ТЕСТОВНА", "000000000001", "ДРУГОВ ДРУГ"


def _details(name: str, iin: str, op: str) -> str:
    return (f"ФИО\\Наименование: {name}, ИИН\\БИН:\n{iin}, Банк: IRTYKZKA (АО \"ForteBank\"), Счёт-\n"
            f"корреспондент: KZ0096500F0000000007 {op}")


FORTE_ROWS = [
    ("02.12.2026", _details(OWNER, OWNER_IIN, "Списание со счёта"), "-", "436,00"),
    ("07.12.2026", _details(OWNER, OWNER_IIN, "Пополнение счёта"), "50 000,00", "-"),
    ("08.12.2026", _details(OTHER, "000000000002", "Пополнение счёта"), "1 000,00", "-"),
]


def forte_deposit_pdf(rows=FORTE_ROWS, totals: str = "1 436,24 51 000,00 0,00 436,00 52 000,24 51 000,24") -> bytes:
    def draw(text, table, c):
        text(30, 30, "Выписка по сберегательному счету")
        text(400, 30, "дата: 09.12.2026 20:15:45")
        text(30, 50, "№ KZ0096500F0000001234, (KZT)")
        text(30, 62, f"Клиент: {OWNER} ИИН: {OWNER_IIN}")
        text(30, 74, "За период: 01.12.2026 - 09.12.2026")
        text(30, 86, "Наименование продукта: ТЕСТОВЫЙ ДЕПОЗИТ")
        text(30, 98, "Ставка по вкладу: 14,60%")
        text(30, 116, "Всего за период:")
        text(30, 128, "Остаток средств Поступления Выплаченное Расходы Остаток средств Доступная сумма")
        text(30, 140, "на начало вознаграждение на конец")
        text(30, 152, totals)
        head = [["Дата операции", "Описание операции", "Поступления", "Расходы"]]
        table([70, 300, 80, 80], 170, head + [list(r) for r in rows])
        text(30, 760, "Реквизиты: АО «ForteBank», Республика Казахстан, БИК: IRTYKZKA.")
        c.showPage()

    return _pdf(draw, (595, 842))


BCC_ROWS = [("01.12.26", "Выплата вознаграждения", "5295.52", "458 513.65"),
            ("05.12.26", "Пополнение", "10000.00", "468 513.65"),
            ("08.12.26", "Частичное изъятие", "1 000.00", "467 513.65")]


def bcc_pdf(rows=BCC_ROWS, closing: str = "467 513.65") -> bytes:
    def draw(text, table, c):
        text(30, 30, "АКЦИОНЕРНОЕ ОБЩЕСТВО «БАНК ЦЕНТРКРЕДИТ»")
        text(30, 42, "Веб-сайт: www.bcc.kz")
        text(380, 80, "Тестов Тест")
        text(380, 92, "ИИН: 000000000003")
        text(30, 110, "Выписка по сберегательному KZ000000000000005678")
        text(30, 122, "счету")
        text(30, 140, "Валюта вклада KZT")
        text(30, 152, "Период выписки 01.12.26 - 09.12.26")
        text(30, 170, "Остаток на 01.12.26 453 218.13 KZT")
        text(30, 182, "Поступления 15295.52 KZT")
        text(30, 194, f"Остаток на 09.12.26 {closing} KZT")
        text(30, 206, f"Текущий остаток: {closing} KZT")
        text(40, 230, "Дата")
        text(120, 230, "Описание операции")
        text(330, 230, "Сумма в")
        text(420, 230, "Остаток в")
        top = 254
        for d, desc, amount, after in rows:
            text(40, top, d)
            text(120, top, desc)
            text(330, top, amount)
            text(420, top, after)
            text(330, top + 12, "KZT")
            text(420, top + 12, "KZT")
            top += 30
        c.showPage()

    return _pdf(draw, (595, 842))
