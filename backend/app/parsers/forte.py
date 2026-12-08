"""ForteBank PDF statement parser ("Выписка по карточному счету").

A ruled table: Дата | Сумма | Описание | Детализация, repeated on every page. The amount is signed, with a dot for
cents ("-740.00 KZT"). The details of a purchase are "<shop>, <address>, <bank>, MCC: <code>" cut by characters over
several lines. The header has the period, the account number and the money available on the statement date; there are
no totals or opening balance, so the rows cannot be reconciled."""
import io
import re
from datetime import date

from app.engine.categorization import categorize
from app.parsers.base import ParsedRow, ParsedStatement

DATE_RE = re.compile(r"^\d{2}\.\d{2}\.\d{4}$")
AMOUNT_RE = re.compile(r"^([+-])?(\d+)\.(\d{2})([A-Z]{3})$")
MCC_RE = re.compile(r"MCC:\s*(\d{4})")
PERIOD_RE = re.compile(r"За период:\s*с\s*(\d{2}\.\d{2}\.\d{4})\s*по\s*(\d{2}\.\d{2}\.\d{4})")
BALANCE_RE = re.compile(r"Доступно на \d{2}\.\d{2}\.\d{4}:\s*(-?)([\d\s]+)\.(\d{2})\s*([A-Z]{3})")
IBAN_RE = re.compile(r"Номер счета:\s*KZ[A-Z0-9]*?(\d{4})\b")
OWN_DEPOSIT = "снятие со вклада"
MCC_CATEGORIES = {
    "food": ("5411", "5422", "5441", "5451", "5462", "5499"),
    "cafe": ("5811", "5812", "5813", "5814"),
    "transport": ("4111", "4121", "4131", "5541", "5542", "7523"),
    "health": ("5912", "8011", "8021", "8062", "8071", "8099"),
    "shopping": ("5262", "5311", "5611", "5621", "5631", "5641", "5651", "5661", "5691", "5712", "5722", "5732", "5942", "5977"),
    "leisure": ("5815", "5816", "7011", "7832", "7922", "7997"),
    "subscriptions": ("4814", "4899"),
    "education": ("8211", "8220", "8241", "8244", "8249", "8299", "8351"),
    "housing": ("4900",),
}
MCC = {code: category for category, codes in MCC_CATEGORIES.items() for code in codes}


def _date(s: str) -> date:
    d, m, y = (int(x) for x in s.split("."))
    return date(y, m, d)


def _row(booked: date, amount: int, currency: str, op: str, lines: list[str]) -> ParsedRow:
    text = " ".join(lines)
    glued = "".join(lines)  # a word or a code may be cut between two lines
    low_op, low = op.lower(), text.lower()
    internal, category = False, None
    if low_op == "перевод":
        if "между своими счетами" in low:
            internal, category = True, "transfers"
            other = re.search(r"насчет:\*+(\d{4})" if amount < 0 else r"сосчета:\*+(\d{4})", re.sub(r"\s", "", glued))
            merchant = "Перевод между своими счетами" + (f" *{other.group(1)}" if other else "")
        else:
            name = re.sub(r"^Получатель:\s*", "", text).strip()
            merchant, category = f"Перевод: {name}" if name else "Перевод", "transfers"
    elif low_op == "пополнение счета":
        if OWN_DEPOSIT in low:
            merchant, internal, category = "Снятие со своего вклада", True, "transfers"
        else:  # a transfer from another card: of the user or of another person
            merchant = "Входящий перевод P2P" if "p2p" in low else f"Входящий перевод: {text}".rstrip(": ")
            category = "transfers"
    else:  # Покупка, Покупка бонусами, Возврат денег and anything new: the shop is the first part of the details
        shop = text.split(",")[0].strip() or op
        merchant = {"покупка бонусами": f"Оплата бонусами: {shop}", "возврат денег": f"Возврат: {shop}"}.get(low_op, shop)
        code = MCC_RE.search(glued)
        if code and categorize(merchant).source == "none":
            category = MCC.get(code.group(1))
    return ParsedRow(booked, amount, merchant[:200], currency, internal=internal, category=category)


def parse_tables(tables: list[list[list[str | None]]], text: str) -> ParsedStatement:
    rows: list[ParsedRow] = []
    warnings: list[str] = []
    for table in tables:
        for cells in table:
            if len(cells) != 4:
                continue
            when, amount_cell = ((c or "").strip() for c in cells[:2])
            if not DATE_RE.match(when):
                if AMOUNT_RE.match(re.sub(r"[\s*]", "", amount_cell)):
                    warnings.append("Строка с суммой без даты пропущена")
                continue
            m = AMOUNT_RE.match(re.sub(r"[\s*]", "", amount_cell))
            if not m:
                warnings.append(f"{when}: не удалось прочитать сумму")
                continue
            sign, whole, cents, currency = m.groups()
            amount = int(whole) * 100 + int(cents)
            lines = [" ".join(x.split()) for x in (cells[3] or "").split("\n") if x.strip()]
            rows.append(_row(_date(when), -amount if sign == "-" else amount, currency,
                             " ".join((cells[2] or "").split()), lines))
    mask = IBAN_RE.search(text)
    st = ParsedStatement(bank="ForteBank", account_name="Forte карта" + (f" *{mask.group(1)}" if mask else ""), rows=rows,
                         warnings=warnings, account_mask=f"*{mask.group(1)}" if mask else None)
    if m := BALANCE_RE.search(text):
        sign, whole, cents, currency = m.groups()
        value = int(re.sub(r"\s", "", whole)) * 100 + int(cents)
        st.closing_balance_minor, st.currency = -value if sign else value, currency
    else:
        st.warnings.append("Не найден остаток в шапке выписки")
    if m := PERIOD_RE.search(text):
        # operations may be booked inside the period but dated a few days before it
        st.period_from = min([_date(m.group(1)), *(r.booked_on for r in rows)])
        st.period_to = _date(m.group(2))
    return st


class ForteParser:
    bank = "ForteBank"

    @staticmethod
    def detects(first_page_text: str) -> bool:
        return "Выписка по карточному счету" in first_page_text and "Детализация выписки по" in first_page_text

    def parse(self, data: bytes) -> ParsedStatement:
        import pdfplumber

        try:
            with pdfplumber.open(io.BytesIO(data)) as pdf:
                text = pdf.pages[0].extract_text(x_tolerance=1.5) or ""
                tables = []
                for page in pdf.pages:
                    tables.extend(page.extract_tables({"text_x_tolerance": 1.5}))
                    page.close()
        except Exception as e:  # pdfminer raises many different errors for broken files
            raise ValueError("файл не читается как PDF") from e
        if not self.detects(text):
            raise ValueError("Это не выписка ForteBank по карточному счёту")
        st = parse_tables(tables, text)
        if not st.rows:
            raise ValueError("В выписке не найдено ни одной операции")
        return st
