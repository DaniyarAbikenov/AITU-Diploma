"""Builds an anonymised Kaspi Pay-like statement PDF: fictional client, account numbers, counterparties and amounts in
the real layout (ruled table of nine columns, date and time on two lines, totals at the end)."""
import io
import os

FONTS = ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/System/Library/Fonts/Supplemental/Arial Unicode.ttf")
FONT = next((f for f in FONTS if os.path.exists(f)), None)
IIN = "000000000000"
IBAN = {"KZT": "KZ00722S000000001111", "USD": "KZ00722S000000002222"}
HEAD = ["Номер\nдокумента", "Дата операции", "Дебет", "Кредит", "Наименование получателя", "ИИК", "БИК", "КНП", "Назначение платежа"]
NUMBERS = [str(i) for i in range(1, 10)]


def row(no, when, debit, credit, party, knp, purpose):
    return [no, when.replace(" ", "\n"), debit, credit, party, "KZ00722S000000009999", "", knp, purpose]


BANK = "АО Тест Банк"
KZT_ROWS = [
    row("1001", "10.09.2026 9:15:00", "1 950", "", BANK, "841", f"Погашение комиссии за ведение счета\nза август 2026 сч {IBAN['KZT']} ИИН/БИН\n{IIN}"),
    row("1002", "09.09.2026 12:00:01", "4 690,50", "", BANK, "190", "ИП ТЕСТОВ. Оплата с Kaspi QR"),
    row("1003", "09.09.2026 11:00:00", "10 000", "", "Тестов Т.", "342", "Перевод собственных средств на карту\nKaspi Gold *0000"),
    row("1004", "08.09.2026 10:00:00", "", "45 525", BANK, "213", "За проданные 100 USD по курсу 455.25\nсогласно заявке-обязательстве № 7 от\n08/09/2026"),
    row("1005", "08.09.2026 10:30:00", "", "22 762,50", BANK, "213", "За проданные 50 USD по курсу 455.25\nсогласно заявке-обязательстве № 7 от\n08/09/2026"),
    row("1006", "07.09.2026 8:00:00", "3 000", "", "ГЦВП", "010", "Обязательные пенсионные взносы за август 2026г"),
    row("1007", "07.09.2026 8:00:00", "2 000", "", "ГФСС", "012", "Социальные отчисления за август 2026г"),
    row("1008", "07.09.2026 8:00:00", "1 000", "", "ГЦВП", "089", "Обязательные пенсионные взносы работодателя\nза август 2026г"),
    row("1009", "06.09.2026 8:00:00", "5 000", "", "Тестов Т.", "390", "Перевод со счета Kaspi Pay на Депозит U00-0\nот 01/01/2026"),
    row("1010", "05.09.2026 8:00:00", "", "20 000", f"ТОО Клиент\nБИН {IIN}", "859", "Оплата по счету 1"),
]
USD_ROWS = [
    row("2001", "08.09.2026 10:30:00", "50", "", BANK, "223", "Продажа ин.валюты согласно заявке-\nобязательства № 7 от 08/09/2026 по курсу\n455.25"),
    row("2002", "08.09.2026 10:00:00", "100,00", "", BANK, "223", "Продажа ин.валюты согласно заявке-\nобязательства № 7 от 08/09/2026 по курсу\n455.25"),
    row("2003", "07.09.2026 9:00:00", "", "1 470,40", "TEST PAYER INC", "343", "WITHDRAWAL TO BANK ACCOUNT"),
]
CLOSING = {"KZT": "60 647", "USD": "1 320,40"}


def build_pdf(currency="KZT", rows=None, closing=None, totals=True) -> bytes:
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Preformatted, SimpleDocTemplate, Table

    pdfmetrics.registerFont(TTFont("Fixture", FONT))
    rows = rows if rows is not None else (KZT_ROWS if currency == "KZT" else USD_ROWS)
    head = [f"Лицевой счет: {IBAN[currency]}", f"Валюта счета: {currency}", "Период: 01.09.2026 - 10.09.2026",
            "Дата последнего движения: 10.09.2026 09:15", f"ИИН/БИН: {IIN}", "Наименование клиента: ИП ТЕСТОВ"]
    for label, v in (("Входящий", "0"), ("Исходящий", closing or CLOSING[currency])):
        head.append(f"{label} остаток {v} {currency}")
        if currency != "KZT":
            head.append("1 234 567,89 KZT")  # the KZT equivalent must not be taken for the balance
    table = [HEAD, NUMBERS, *rows]
    if totals:
        out = sum(bool(r[2]) for r in rows)
        table.append(["Итого операций за период", "", str(out), str(len(rows) - out), "", "", "", "", ""])
    style = [("FONT", (0, 0), (-1, -1), "Fixture", 7), ("GRID", (0, 0), (-1, -1), 0.5, "black")]
    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=20, rightMargin=20).build([
        Preformatted("\n".join(head), ParagraphStyle("h", fontName="Fixture", fontSize=9, leading=12)),
        Table(table, style=style, colWidths=[60, 60, 55, 55, 110, 125, 50, 30, 220], repeatRows=2)])
    return buf.getvalue()
