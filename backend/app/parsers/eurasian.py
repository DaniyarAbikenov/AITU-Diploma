"""Eurasian Bank PDF statement parser ("Выписка по счёту", eubank.kz).

Page 1 is the header: period, account number, money available on both dates and the income and expense totals. The next
pages hold a ruled table: Дата и время | Тип операции | Детали | Сумма операции | Валюта операции | Сумма в валюте
счета | Номер карты/счёта. Amounts use a dot and may have one decimal or none ("-7658.1", "+3000"). The time under a
date may move to the next page. Rows are checked against the two balances."""
import io
import re
from datetime import date

from app.parsers.base import ParsedRow, ParsedStatement

DATE_RE = re.compile(r"^(\d{2})\.(\d{2})\.(\d{4})\b")
AMOUNT_RE = re.compile(r"^([+-])?(\d+)(?:[.,](\d{1,2}))?$")
NUMBER = r"(-?\d[\d ]*(?:\.\d{1,2})?)\s*"
PERIOD_RE = re.compile(r"Период\s*:\s*(\d{2}\.\d{2}\.\d{4})\s*-\s*(\d{2}\.\d{2}\.\d{4})")
BALANCE_RE = re.compile(r"Доступно на (\d{2}\.\d{2}\.\d{4})\s*:?\s*" + NUMBER + "[₸$€]")
IBAN_RE = re.compile(r"Номер сч[её]та\s*KZ[A-Z0-9]*?(\d{4})\b")
CARD_RE = re.compile(r"Номер карты\s*:\s*\d*\*+(\d{4})")
CURRENCY_RE = re.compile(r"Валюта сч[её]та\s*:\s*([A-Z]{3})")


def _minor(text: str) -> int | None:
    m = AMOUNT_RE.match(re.sub(r"[\s*₸]", "", text))
    if not m:
        return None
    value = int(m.group(2)) * 100 + int((m.group(3) or "").ljust(2, "0"))
    return -value if m.group(1) == "-" else value


def _date(s: str) -> date:
    d, m, y = (int(x) for x in DATE_RE.match(s).groups())
    return date(y, m, d)


def _row(booked: date, amount: int, currency: str, op: str, details: str) -> ParsedRow:
    category = None
    low = details.lower()
    if op.lower().startswith("покупк"):
        merchant = details or op
    elif amount > 0 and "бонус" in low:
        merchant = "Бонусы банка"
    elif amount > 0:  # a top-up from the user's other account or from another person
        merchant = f"Входящий перевод: {details}" if details else "Входящий перевод"
        if not any(word in low for word in ("зарплат", "аванс")):
            category = "transfers"
    else:
        merchant = f"{op}: {details}" if details else op
    return ParsedRow(booked, amount, merchant[:200], currency, category=category)


def parse_tables(tables: list[list[list[str | None]]], text: str) -> ParsedStatement:
    currency = m.group(1) if (m := CURRENCY_RE.search(text)) else "KZT"
    rows: list[ParsedRow] = []
    warnings: list[str] = []
    for table in tables:
        for raw in table:
            if len(raw) != 7:
                continue
            cells = [" ".join((c or "").split()) for c in raw]
            when, op, details, amount_cell = cells[0], cells[1], cells[2], cells[5]
            if not DATE_RE.match(when):
                if _minor(amount_cell) is not None:
                    warnings.append("Строка с суммой без даты пропущена")
                continue  # the header or the time left over from the previous page
            amount = _minor(amount_cell)
            if amount is None:
                warnings.append(f"{when[:10]}: не удалось прочитать сумму")
                continue
            rows.append(_row(_date(when), amount, currency, op, details))
    mask = IBAN_RE.search(text) or CARD_RE.search(text)
    card = CARD_RE.search(text)
    st = ParsedStatement(bank="Eurasian Bank", account_name="Eurasian карта" + (f" *{card.group(1)}" if card else ""),
                         rows=rows, warnings=warnings, currency=currency,
                         account_mask=f"*{mask.group(1)}" if mask else None)
    if m := PERIOD_RE.search(text):
        st.period_from, st.period_to = _date(m.group(1)), _date(m.group(2))
    balances = sorted((_date(d), _minor(v)) for d, v in dict(BALANCE_RE.findall(text)).items())
    if len(balances) < 2:
        st.warnings.append("Не найден остаток на начало или конец периода: сверка не выполнена")
        return st
    st.opening_balance_minor, st.closing_balance_minor = balances[0][1], balances[-1][1]
    diff = st.closing_balance_minor - st.opening_balance_minor - sum(r.amount_minor for r in rows)
    if diff:
        st.warnings.append(f"Сумма операций не сходится с остатками на {abs(diff) / 100:,.2f} (возможны заблокированные суммы)")
    return st


class EurasianParser:
    bank = "Eurasian Bank"

    @staticmethod
    def detects(first_page_text: str) -> bool:
        return "eubank.kz" in first_page_text.lower() and "Выписка по сч" in first_page_text

    def parse(self, data: bytes) -> ParsedStatement:
        import pdfplumber

        try:
            with pdfplumber.open(io.BytesIO(data)) as pdf:
                texts, tables = [], []
                for i, page in enumerate(pdf.pages):
                    if i == 0:
                        texts.append(page.extract_text(x_tolerance=1.5) or "")
                    tables.extend(page.extract_tables({"text_x_tolerance": 1.5}))
                    page.close()
        except Exception as e:  # pdfminer raises many different errors for broken files
            raise ValueError("файл не читается как PDF") from e
        text = "\n".join(texts)
        if not self.detects(text):
            raise ValueError("Это не выписка Евразийского банка по счёту")
        st = parse_tables(tables, text)
        if not st.rows:
            raise ValueError("В выписке не найдено ни одной операции")
        return st
