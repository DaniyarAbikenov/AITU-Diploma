"""A made-up Kaspi debt certificate, typed by hand: no real person, contract or sum."""
import io

from tests.kaspi_fixture import FONT, HEIGHT

LINES = [
    "СПРАВКА о задолженности",
    "Дата выдачи: 18.10.2026",
    "Клиент: Тестов Тест Тестович",
    "Дата рождения: 01.01.1990",
    "ИИН: 000000000000",
    "Номер договора: TEST-0000-9999",
    "Кредит на Покупки от 14.03.2026",
    "Лимит кредитования: 300 000,00 ₸",
    "Размер просроченной задолженности: 0,00 ₸",
    "Остаток долга: 214 281,50 ₸",
    "Карта для платежей от 02.06.2025",
    "Лимит кредитования: 150 000,00 ₸",
    "Размер просроченной задолженности: 1 200,00 ₸",
    "Остаток долга: 48 000,00 ₸",
    "По Договору № TEST-0000-1234 задолженность отсутствует. Договор по карте закрыт 05.09.2026",
    "Реквизиты банка: АО «Kaspi Bank», БИК CASPKZKA, www.kaspi.kz",
    "Проверить справку можно по QR: 00 111 222",
]


def build_pdf(lines: list[str] = LINES) -> bytes:
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas

    pdfmetrics.registerFont(TTFont("DejaVu", FONT))
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(595, HEIGHT))
    for i, line in enumerate(lines):
        c.setFont("DejaVu", 9)
        c.drawString(40, HEIGHT - 60 - 18 * i, line)
    c.showPage()
    c.save()
    return buf.getvalue()
