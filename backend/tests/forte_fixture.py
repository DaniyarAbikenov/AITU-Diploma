"""Anonymised ForteBank-like and Eurasian-like statement PDFs (fictional people, shops and amounts) with the real ruled
table layouts."""
import io

from tests.kaspi_fixture import FONT, font_available  # noqa: F401

FORTE_ROWS = [
    ("05.09.2026", "-1500.00 KZT", "Покупка", ["TEST SHOP,ABAY 1,ASTANA,KZ, Test Bank, MC", "C: 5411, APPLE PAY"]),
    ("04.09.2026", "-12000.00 KZT", "Перевод", ["Перевод между своими счетами, со счета: ***0001, на счет: *", "**0002"]),
    ("03.09.2026", "20000.00 KZT", "Пополнение счета", ["Снятие со вклада (КНП 322)"]),
    ("02.09.2026", "61000.00 KZT", "Пополнение счета", ["ForteBank, ATM/POS: P2P_TEST"]),
    ("02.09.2026", "-700.00 KZT", "Перевод", ["Получатель: Тестов Тест"]),
    ("01.09.2026", "844.50 KZT", "Возврат денег", ["YANDEX.EDA,ALMATY,KZ, Test Bank, 30/08/2026"]),
]
EURASIAN_ROWS = [
    ("08.09.2026", "Пополнение", "С карты другого банка", "+3000"),
    ("09.09.2026", "Покупки", "YANDEX.EDA", "-2658.1"),
    ("10.09.2026", "Пополнение", "Пополнение с Бонусов", "+75.39"),
]


def _pdf(draw, size) -> bytes:
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas

    pdfmetrics.registerFont(TTFont("DejaVu", FONT))
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=size)

    def text(x: float, top: float, s: str, font_size: int = 8) -> None:
        c.setFont("DejaVu", font_size)
        c.drawString(x, size[1] - top, s)

    def table(widths: list[int], top: float, rows: list[list[str]], left: int = 20) -> None:
        for cells in rows:
            height = 12 * max(len(str(cell).split("\n")) for cell in cells) + 8
            x = left
            for width, cell in zip(widths, cells, strict=True):
                c.rect(x, size[1] - top - height, width, height)
                for i, line in enumerate(str(cell).split("\n")):
                    text(x + 3, top + 12 + 12 * i, line, 7)
                x += width
            top += height

    draw(text, table, c)
    c.save()
    return buf.getvalue()


def forte_pdf(rows=FORTE_ROWS) -> bytes:
    def draw(text, table, c):
        text(30, 40, "Выписка по карточному счету За период: с 01.09.2026 по 06.09.2026г.")
        text(30, 60, "ИИН: 000000000000 Номер счета: KZ000000F0000000001")
        text(30, 72, "Доступно на 06.09.2026: 1234.56 KZT Валюта счета: KZT")
        text(30, 100, "Детализация выписки по Дебетовой карте")
        head = [["Дата", "Сумма", "Описание", "Детализация"]]
        table([70, 80, 90, 310], 110, head + [[d, a, op, "\n".join(lines)] for d, a, op, lines in rows])
        c.showPage()

    return _pdf(draw, (595, 842))


def eurasian_pdf(closing: str = "2441.29", rows=EURASIAN_ROWS) -> bytes:
    def draw(text, table, c):
        text(600, 30, 'АО "Евразийский Банк"')
        text(600, 44, "eubank.kz")
        text(30, 90, "Выписка по счёту:")
        text(300, 104, "Период : 07.09.2026 - 07.10.2026")
        text(550, 118, "Номер карты : 000000******0003")
        text(30, 140, "Валюта счёта: KZT")
        text(30, 160, "Номер счёта KZ000000000A00000004")
        text(30, 180, "Доступно на 07.09.2026 2024 ₸")
        text(30, 200, f"Доступно на 07.10.2026 {closing} ₸")
        c.showPage()
        head = [["Дата", "Тип операции", "Детали операции", "Сумма операции", "Валюта", "Сумма в валюте счета", "Номер"]]
        body = [[f"{d}\n12:00:00", op, details, amount.lstrip("+-"), "KZT", amount, "Карта: **0003"]
                for d, op, details, amount in rows]
        table([80, 90, 150, 90, 70, 110, 100], 60, head + body)
        c.showPage()

    return _pdf(draw, (842, 595))
