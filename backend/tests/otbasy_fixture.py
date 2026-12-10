"""Anonymised Otbasy Bank deposit statement (fictional person, IIN, IBAN, numbers and amounts) with the layout of the
real PDF: the same header on every page, the client block on the left and the totals on the right, a ruled table
Дата | Операция | Описание whose amount wraps the ₸ to its own line and whose date sits in the middle line of a tall
cell, and after the operations the section of interest accrued for the year (not operations)."""
from tests.forte_fixture import _pdf
from tests.kaspi_fixture import font_available  # noqa: F401

KASPI = "Внесение денег на сберегательный счет по депозиту принятые\nот АО \"Kaspi bank\""
HALYK = "Внесение денег на сберегательный счет по депозиту от\nНародного банка"
# (date, amount, description): two pages of operations
PAGE1 = [
    ("12.01.2026", "+ 20 000,00\n₸", KASPI),
    ("20.01.2026", "+ 5 000,50\n₸", HALYK),
    ("31.01.2026", "+ 1 200,10 ₸", "Выплата вознаграждения по депозиту"),
    ("11.02.2026", "+ 18 000,00\n₸", KASPI),
    ("27.02.2026", "+ 30 000,00\n₸", "Премия государства"),
]
PAGE2 = [
    ("10.03.2026", "+ 22 000,00\n₸", KASPI),
    ("15.03.2026", "- 4 000,00\n₸", "Изъятие денег со сберегательного счета по депозиту"),
    ("13.04.2026", "+ 3 000,00 ₸", KASPI),
]
ACCRUED = [
    ("30.01.2026", "+ 100,25 ₸", "Начисление процентов по вкладу № 00-0000-0000000-0000 от\n01.01.2025 за период с 01.01.26 по , ТЕСТОВ ТЕСТ\nТЕСТОВИЧ"),
    ("27.02.2026", "+ 110,75 ₸", "Начисление процентов по вкладу № 00-0000-0000000-0000 от\n01.01.2025 за период с 01.01.26 по , ТЕСТОВ ТЕСТ\nТЕСТОВИЧ"),
]
OPENING, CLOSING = "100 000,00", "195 200,60"  # 100 000 + 99 200,60 in − 4 000 out
TOTAL_IN, TOTAL_OUT = "99 200,60", "4 000,00"
IBAN = "KZ00000000000000ABCD"


def _cells(rows):
    # the date stands in the middle of a three-line cell, as pdfplumber sees the real one
    return [[f"\n{d}\n", amount, desc] for d, amount, desc in rows]


def otbasy_pdf(page1=PAGE1, page2=PAGE2, accrued=ACCRUED, closing: str = CLOSING, total_in: str = TOTAL_IN) -> bytes:
    def header(text):
        text(30, 30, "Документ сформирован системой")
        text(30, 42, "интернет банкинга АО «Отбасы")
        text(380, 42, "АО \"Отбасы банк\"")
        text(30, 54, "банк»")
        text(380, 54, "БИК: HCSKKZKA")
        text(30, 66, "Рег. № Е0000000-2026 от 01.05.2026 г.")
        text(30, 78, "Дата формирования справки: 01.05.2026 10:00")

    def footer(text):
        text(30, 790, "Данный документ согласно пункту 1 статьи 7 ЗРК от 7 января 2003 года")
        text(30, 802, "Адрес документа для подтверждения:")
        text(30, 814, "https://otbasybank.kz/Inquiry/DownloadInquiry/000000000001/00000000-0000")

    head = [["Дата", "Операция", "Описание"]]

    def draw(text, table, c):
        header(text)
        text(30, 100, "Выписка по депозиту c 01.01.2026г. по 01.05.2026г.")
        text(330, 118, "Краткая информация")
        text(330, 132, f"Входящий остаток {OPENING} ₸")
        text(30, 146, "Клиент: Тестов Тест Тестович")
        text(30, 158, "ИИН: 000000000001")
        text(330, 158, f"Итого приход {total_in} ₸")
        text(30, 170, "Валюта счета: KZT")
        text(330, 170, f"Итого расход {TOTAL_OUT} ₸")
        text(30, 182, "БИК: HCSKKZKA")
        text(330, 182, f"Исходящий остаток {closing} ₸")
        text(30, 194, f"Депозит: {IBAN}")
        text(330, 194, "Сумма не поощренная")
        text(330, 206, "12 345,67 ₸")
        text(330, 218, "премией государства")
        table([70, 90, 380], 236, head + _cells(page1))
        footer(text)
        c.showPage()
        header(text)
        table([70, 90, 380], 100, head + _cells(page2))
        top = 100 + 44 * (len(page2) + 1)
        text(30, top, "Вознаграждение за текущий год")
        text(30, top + 12, "*Сумма к начислению, фактическое зачисление осуществляется в конце года")
        if accrued:
            table([70, 90, 380], top + 24, head + _cells(accrued))
        footer(text)
        c.showPage()

    return _pdf(draw, (595, 842))
