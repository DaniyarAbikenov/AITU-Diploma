"""Builds an anonymised Kaspi Gold-like statement PDF (fictional person, merchants and amounts) with the same column
layout as the real one: Дата | Сумма | Операция | Детали, rows continuing on a second page, footer on every page."""
import io
import os
import sys

# DejaVu: it has the tenge sign. Linux (CI) has it in the system; elsewhere a copy inside the venv is enough.
_SYSTEM_FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
_VENV_FONT = os.path.join(sys.prefix, "share", "fonts", "DejaVuSans.ttf")
FONT = os.getenv("FIXTURE_FONT") or (_SYSTEM_FONT if os.path.exists(_SYSTEM_FONT) else _VENV_FONT)
HEIGHT = 842

PAGE1 = [
    ("03.09.26", "- 2 340,00 ₸", ["Покупка"], ["Magnum Test"]),
    ("03.09.26", "+ 5 000,00 ₸", ["Поступление со", "своего счета"], ["Со своего Счета в Kaspi Pay"]),
    ("02.09.26", "- 13 756,20 ₸", ["Покупка"], ["GOOGLE*TEST AB12CD", "(- 30,00 USD)"]),
]
PAGE2 = [
    ("02.09.26", "- 30 000,00 ₸", ["Перевод на свой", "счет"], ["Оплата Kaspi Кредита"]),
    ("01.09.26", "+ 400 000,00 ₸", ["Пополнение"], ["ТОО Работодатель"]),
    ("01.09.26", "- 110,00 ₸", ["Покупка"], ["Билет Avtobys. Оплата проезда"]),
]
OPENING, CLOSING = "100 000,00", "458 793,80"


def font_available() -> bool:
    return os.path.exists(FONT)


def _money(minor: int) -> str:
    return f"{minor / 100:,.2f}".replace(",", " ").replace(".", ",")


def build_pdf(opening: str = OPENING, closing: str = CLOSING, many: int = 0, certificate: bool = False) -> bytes:
    """`many` > 0 makes a long statement of that many extra operations (synthetic, for size and load tests); the
    balances then add up to the rows. `certificate` orders the statement as the bank's balance certificate: a
    certificate page first (IBAN only), card and account numbers in the header and the note on blocked sums under
    the table, whose first word "Сумма" is also a column name."""
    if many:
        opening = _money(10_000_000 + sum((100 + (i * 37) % 9000) * 100 + 20 for i in range(many)))
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas

    pdfmetrics.registerFont(TTFont("DejaVu", FONT))
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(595, HEIGHT))

    def text(x: float, top: float, s: str, size: int = 9) -> None:
        c.setFont("DejaVu", size)
        c.drawString(x, HEIGHT - top, s)

    def footer() -> None:
        text(40, 780, "АО «Kaspi Bank», БИК CASPKZKA, www.kaspi.kz", 8)

    def rows(items: list, top: float) -> None:
        for d, amount, op, details in items:
            text(52, top, d)
            text(185 - 6.2 * len(amount), top, amount)
            for i, line in enumerate(op):
                text(266 - pdfmetrics.stringWidth(line, "DejaVu", 9) / 2, top + 12 * i, line)
            for i, line in enumerate(details):
                if line.startswith("("):
                    text(130, top + 12 * i, line)
                else:
                    text(311, top + 12 * i, line)
            top += 12 * max(len(op), len(details), 1) + 14

    if certificate:
        text(40, 60, "СПРАВКА", 12)
        text(40, 80, "об остатке на счете")
        text(40, 110, "АО «Kaspi Bank» подтверждает, что Тестов Тест Тестович, ИИН 000000000000,")
        text(40, 124, "действительно является клиентом со счетом KZ00722C000000002222.")
        text(40, 150, "Сумма на счете в теңге Эквивалент в USD Эквивалент в EUR")
        text(40, 166, f"₸ {closing} $ 1,00 € 1,00")
        text(40, 190, "Выписка по Kaspi Gold за период с 01.09.26 по 03.09.26 прилагается.")
        footer()
        c.showPage()
    text(40, 60, "Приложение к Справке №1 от 03 сентября 2026", 8)
    text(40, 90, "ВЫПИСКА", 12)
    if certificate:
        text(327, 125, "Номер карты: *1111")
        text(327, 137, "Номер счета: KZ00722C000000002222")
    text(40, 108, "по Kaspi Gold за период с 01.09.26 по 03.09.26")
    text(40, 140, f"Доступно на 03.09.26: + {closing} ₸")
    text(40, 160, f"Доступно на 01.09.26 + {opening} ₸")
    text(59, 200, "Дата")
    text(134, 200, "Сумма")
    text(243, 200, "Операция")
    text(312, 200, "Детали")
    rows(PAGE1, 220)
    if certificate:
        text(49, 330, "- Сумма заблокирована. Банк ожидает подтверждения от платежной системы.", 8)
    footer()
    c.showPage()
    text(40, 60, "Приложение к Справке №1 от 03 сентября 2026", 8)
    rows(PAGE2, 90)
    footer()
    if many:
        for i in range(many):
            if i % 24 == 0:
                c.showPage()
                text(40, 60, "Приложение к Справке №1 от 03 сентября 2026", 8)
                top = 90
            amount = -(100 + (i * 37) % 9000) * 100 - 20
            rows([("01.09.26", f"- {_money(-amount)} ₸", ["Покупка"], [f"Магазин Тест {i % 50} №{i}"])], top)
            top += 26
            if i % 24 == 23 or i == many - 1:
                footer()
    c.save()
    return buf.getvalue()


DEPOSIT_ROWS = [  # date, amount, operation, details, balance after it
    ("01.09.26", "+50 000,00 ₸", "Пополнение", "С Kaspi Gold через kaspi.kz", "51 000,00 ₸"),
    ("02.09.26", "-3 000,00 ₸", "Перевод", "Перевод на карту на kaspi.kz", "48 000,00 ₸"),
    ("02.09.26", "-3 000,00 ₸", "Перевод", "Перевод на карту на kaspi.kz", "45 000,00 ₸"),
    ("03.09.26", "+512,50 ₸", "Вознаграждение", "Проценты по Kaspi Депозиту", "45 512,50 ₸"),
]


def build_deposit_pdf(closing: str = "45 512,50", rows: list | None = None, footer: bool = True) -> bytes:
    """A Kaspi deposit statement: balances without a sign ("На Депозите 03.09.26: ..."), the period and the
    contract on the right, and a fifth table column with the balance after every operation."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas

    pdfmetrics.registerFont(TTFont("DejaVu", FONT))
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(595, HEIGHT))

    def text(x: float, top: float, s: str, size: int = 9) -> None:
        c.setFont("DejaVu", size)
        c.drawString(x, HEIGHT - top, s)

    def right(x1: float, top: float, s: str) -> None:
        text(x1 - pdfmetrics.stringWidth(s, "DejaVu", 9), top, s)

    text(40, 60, "ВЫПИСКА", 12)
    text(40, 78, "По Депозиту за период с 01.09.26 по 04.09.26")
    text(40, 100, "Тестов")
    text(280, 100, "Номер договора: D0000000000-001")
    text(280, 114, "Номер счета:")
    text(280, 128, "KZ00722RD00000004444")
    text(40, 142, f"На Депозите 04.09.26: {closing} ₸")
    text(280, 142, "Валюта счета: теңге")
    text(50, 160, "Эффективная ставка")
    text(272, 160, "Дата открытия: 01.08.2026")
    text(40, 190, "Краткое содержание операций по депозиту:")
    text(40, 204, "На Депозите 01.09.26 1 000,00 ₸")
    text(40, 218, f"На Депозите 04.09.26 {closing} ₸")
    for x, word in ((64, "Дата"), (153, "Сумма"), (200, "Операция"), (276, "Детали"), (487, "На"), (503, "Депозите")):
        text(x, 250, word)
    top = 270
    for d, amount, op, details, balance in rows or DEPOSIT_ROWS:
        text(57, top, d)
        right(185, top, amount)
        text(200, top, op, 8)
        text(276, top, details, 8)
        right(547, top, balance)
        top += 30
    if footer:
        text(40, 780, "АО \"Kaspi Bank\", БИК CASPKZKA www.kaspi.kz", 8)
    c.save()
    return buf.getvalue()


# a second deposit of the same bank: it was opened by a move from the first one, and the statement has no footer, so
# the bank is not named in capital letters anywhere ("kaspi.kz" only, in lower case)
DEPOSIT_FROM_DEPOSIT_ROWS = [
    ("01.09.26", "+20 000,00 ₸", "Пополнение", "С Депозита D0000000000-002 через kaspi.kz", "20 000,00 ₸"),
    ("02.09.26", "-1 500,00 ₸", "Перевод", "Перевод на карту на kaspi.kz", "18 500,00 ₸"),
    ("03.09.26", "+12,50 ₸", "Вознаграждение", "Проценты по депозиту", "18 512,50 ₸"),
]
