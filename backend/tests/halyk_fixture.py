"""A synthetic Halyk statement: the layout of Homebank's «Выписка по счету» with invented people, numbers and sums."""
from tests.forte_fixture import _pdf

CARD = "400000******1234"
KZT_ACC = "KZ000000000000000001\n(KZT)"
USD_ACC = "KZ000000000000000002\n(USD)"
# description, amount, currency, income, expense, fee, card or account
ROWS = [
    ("Операция оплаты у\nкоммерсанта YANDEX.GO", "-1 800,00", "KZT", "0,00", "-1 800,00", "0,00", CARD),
    ("Поступление на счет ТОО\nРаботодатель", "48 500,00", "KZT", "48 500,00", "0,00", "0,00", KZT_ACC),
    ("Перевод на другую карту", "-30 000,00", "KZT", "0,00", "-30 200,00", "0,00", CARD),
    ("Ежемесячная комиссия за\nобслуживание карточки\nRegular Charge", "0,00", "", "0,00", "0,00", "-150,00", CARD),
    ("Автоконвертация дополнительной\nсуммы по операциям", "-1 100,00", "KZT", "0,00", "-2,10", "0,00", USD_ACC),
]
HEAD = ["Дата\nпроведения", "Дата\nобработки", "Описание", "Сумма\nоперации", "Валюта", "Приход", "Расход", "Комиссия",
        "№ карты/счета"]


def halyk_pdf(rows=ROWS, closing: str = "116 350,00", spent: str = "-32 000,00") -> bytes:
    def draw(text, table, c):
        text(30, 30, "АО «Народный Банк Казахстана»")
        text(30, 45, "Выписка по счету")
        text(30, 60, "Период выписки: с 01.12.2025 по 31.12.2025")
        text(30, 75, "Входящий остаток: 100 000,00 KZT")
        text(30, 90, f"Исходящий остаток: {closing} KZT")
        totals = ["KZT", "", "Всего:", "", "", "48 500,00", spent, "-150,00", ""]
        body = [["21.12.2025", "21.12.2025", *r] for r in rows]
        table([62, 62, 150, 65, 45, 60, 65, 55, 120], 110, [HEAD, totals, *body])
        c.showPage()

    return _pdf(draw, (740, 560))
