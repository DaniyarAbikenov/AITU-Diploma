"""ForteBank deposit PDF statement parser ("Выписка по сберегательному счету").

The header has the account number with its currency ("№ KZ...3212, (KZT)"), the client, the period and a line of
totals: opening balance, money in, interest paid, money out, closing balance, available sum. A ruled table follows:
Дата операции | Описание операции | Поступления | Расходы, one of the two amounts is "-". The description names the
other side ("ФИО\\Наименование: ..., ИИН\\БИН: ..., Банк: ..., Счёт-корреспондент: KZ...") and ends with the operation
("Пополнение счёта", "Списание со счёта"). Money from and to an account of the same person (same ИИН) is a move
between own accounts, not income or spending."""
import io
import re
from datetime import date

from app.parsers.base import ParsedRow, ParsedStatement

DATE_RE = re.compile(r"^\d{2}\.\d{2}\.\d{4}$")
MONEY = r"\d{1,3}(?: \d{3})*,\d{2}"
AMOUNT_RE = re.compile(rf"^({MONEY})$")
ACCOUNT_RE = re.compile(r"№\s*KZ\d{2}[0-9A-Z]{9,}(\d{4}),?\s*\(([A-Z]{3})\)")
PERIOD_RE = re.compile(r"За период:\s*(\d{2}\.\d{2}\.\d{4})\s*-\s*(\d{2}\.\d{2}\.\d{4})")
CLIENT_IIN_RE = re.compile(r"Клиент:.*?ИИН:\s*(\d{12})")
TOTALS_RE = re.compile(rf"^({MONEY})\s+({MONEY})\s+({MONEY})\s+({MONEY})\s+({MONEY})(?:\s+({MONEY}))?$", re.M)
OTHER_IIN_RE = re.compile(r"ИИН\\?БИН:\s*(\d{12})")
OTHER_NAME_RE = re.compile(r"ФИО\\?Наименование:\s*(.+?),\s*ИИН")
OTHER_ACCOUNT_RE = re.compile(r"корреспондент:\s*KZ\d{2}[0-9A-Z]{9,}(\d{4})")
FORTE_IBAN_RE = re.compile(r"№\s*KZ\d{2}965")  # 965: ForteBank's code inside a Kazakh IBAN
INTEREST_WORDS = ("вознагражд", "капитализ")


def _date(s: str) -> date:
    d, m, y = (int(x) for x in s.split("."))
    return date(y, m, d)


def _minor(s: str) -> int:
    whole, cents = s.replace(" ", "").split(",")
    return int(whole) * 100 + int(cents)


def _row(booked: date, amount: int, text: str, client_iin: str | None) -> ParsedRow:
    low = text.lower()
    if any(w in low for w in INTEREST_WORDS):
        merchant = "Вознаграждение по депозиту" if amount > 0 else "Налог на вознаграждение"
        return ParsedRow(booked, amount, merchant, category="income" if amount > 0 else None)
    iin, name, other = OTHER_IIN_RE.search(text), OTHER_NAME_RE.search(text), OTHER_ACCOUNT_RE.search(text)
    tail = f" *{other.group(1)}" if other else ""
    if client_iin and iin and iin.group(1) == client_iin:
        merchant = ("Пополнение со своего счёта" if amount > 0 else "Перевод на свой счёт") + tail
        return ParsedRow(booked, amount, merchant, internal=True, category="transfers")
    if name:
        merchant = f"{'Пополнение' if amount > 0 else 'Перевод'}: {name.group(1).strip()}"
        return ParsedRow(booked, amount, merchant[:200], category="transfers")
    return ParsedRow(booked, amount, (text or ("Пополнение" if amount > 0 else "Списание"))[:200])


def parse_tables(tables: list[list[list[str | None]]], text: str) -> ParsedStatement:
    client = CLIENT_IIN_RE.search(text)
    client_iin = client.group(1) if client else None
    rows: list[ParsedRow] = []
    warnings: list[str] = []
    for table in tables:
        for cells in table:
            if len(cells) != 4:
                continue
            when, desc, cell_in, cell_out = ((c or "").strip() for c in cells)
            if not DATE_RE.match(when):
                continue
            m_in, m_out = AMOUNT_RE.match(" ".join(cell_in.split())), AMOUNT_RE.match(" ".join(cell_out.split()))
            if bool(m_in) == bool(m_out):
                warnings.append(f"{when}: не удалось прочитать сумму")
                continue
            amount = _minor(m_in.group(1)) if m_in else -_minor(m_out.group(1))
            rows.append(_row(_date(when), amount, " ".join(desc.split()), client_iin))
    acc = ACCOUNT_RE.search(text)
    mask = f"*{acc.group(1)}" if acc else None
    st = ParsedStatement(bank="ForteBank", account_name="Forte Депозит" + (f" {mask}" if mask else ""), rows=rows,
                         warnings=warnings, account_mask=mask, currency=acc.group(2) if acc else None)
    if m := PERIOD_RE.search(text):
        st.period_from, st.period_to = _date(m.group(1)), _date(m.group(2))
    if m := TOTALS_RE.search(text):
        st.opening_balance_minor, st.closing_balance_minor = _minor(m.group(1)), _minor(m.group(5))
        if not warnings and st.opening_balance_minor + sum(r.amount_minor for r in rows) != st.closing_balance_minor:
            st.warnings.append("Сумма операций не сходится с остатками в шапке выписки")
    else:
        st.warnings.append("Не найдены остатки в шапке выписки")
    return st


class ForteDepositParser:
    bank = "ForteBank"

    @staticmethod
    def detects(first_page_text: str) -> bool:
        return "Выписка по сберегательному счету" in first_page_text and (
            "ForteBank" in first_page_text or bool(FORTE_IBAN_RE.search(first_page_text)))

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
            raise ValueError("Это не выписка ForteBank по депозиту")
        st = parse_tables(tables, text)
        if not st.rows and st.opening_balance_minor is None:
            raise ValueError("В выписке не найдено ни одной операции")
        return st
