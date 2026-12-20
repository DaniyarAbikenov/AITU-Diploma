"""Bank CenterCredit (BCC) deposit PDF statement parser ("Выписка по сберегательному счету").

The header gives the account number, the currency of the deposit, the period ("01.12.26 - 09.12.26") and the balances
("Остаток на 01.12.26 453 218.13 KZT" at the start and at the end). The table is Дата | Описание операции |
Сумма в KZT | Остаток в KZT; the amount is printed without a sign, so the sign comes from the running balance after
each operation. The currency is repeated on its own line under the numbers. Deposit top-ups and withdrawals move
money between the owner's accounts; interest is income."""
import re
from datetime import date

from app.parsers.base import ParsedRow, ParsedStatement
from app.parsers.pdf import LOOSE, day, opened

NUM = r"-?\d+(?: \d{3})*(?:\.\d{1,2})?"
ROW_RE = re.compile(rf"^(\d{{2}}\.\d{{2}}\.\d{{2}})\s+(.+?)\s+({NUM})(?:\s*[A-Z]{{3}})?\s+({NUM})(?:\s*[A-Z]{{3}})?$")
BALANCE_RE = re.compile(rf"Остаток на (\d{{2}}\.\d{{2}}\.\d{{2}})\s+({NUM})\s*([A-Z]{{3}})?")
PERIOD_RE = re.compile(r"Период выписки\s+(\d{2}\.\d{2}\.\d{2})\s*-\s*(\d{2}\.\d{2}\.\d{2})")
IBAN_RE = re.compile(r"\bKZ\d{2}[0-9A-Z]{9,}(\d{4})\b")
CURRENCY_RE = re.compile(r"Валюта вклада\s+([A-Z]{3})")
INTEREST_WORDS = ("вознагражд", "капитализ")
OUT_WORDS = ("списан", "изъят", "снят", "налог", "перевод", "выплата суммы", "закрыт")


def _minor(s: str) -> int:
    value = s.replace(" ", "")
    sign = -1 if value.startswith("-") else 1
    whole, _, cents = value.lstrip("-").partition(".")
    return sign * (int(whole) * 100 + int((cents + "00")[:2]))


def _row(booked: date, amount: int, desc: str) -> ParsedRow:
    low = desc.lower()
    if "налог" in low:
        return ParsedRow(booked, amount, "Налог на вознаграждение")
    if any(w in low for w in INTEREST_WORDS):
        return ParsedRow(booked, amount, "Вознаграждение по депозиту", category="income" if amount > 0 else None)
    # the statement does not name the other side: a top-up or a withdrawal is a move between own accounts
    merchant = "Пополнение депозита" if amount > 0 else "Снятие с депозита"
    return ParsedRow(booked, amount, merchant, internal=True, category="transfers")


def parse_text(text: str) -> ParsedStatement:
    balances = [(day(d), _minor(v)) for d, v, _ in BALANCE_RE.findall(text)]
    opening = balances[0][1] if balances else None
    closing = balances[-1][1] if len(balances) > 1 else None
    rows: list[ParsedRow] = []
    warnings: list[str] = []
    running = opening
    for line in text.splitlines():
        m = ROW_RE.match(line.strip())
        if not m:
            continue
        when, desc, amount_s, after_s = m.groups()
        amount, after = abs(_minor(amount_s)), _minor(after_s)
        if running is not None and running + amount == after:
            signed = amount
        elif running is not None and running - amount == after:
            signed = -amount
        else:
            signed = -amount if any(w in desc.lower() for w in OUT_WORDS) else amount
            if running is not None:
                warnings.append(f"{when}: сумма не сходится с остатком после операции")
        running = after
        rows.append(_row(day(when), signed, " ".join(desc.split())))
    mask = IBAN_RE.search(text)
    currency = CURRENCY_RE.search(text)
    st = ParsedStatement(bank="Bank CenterCredit", account_name="BCC Депозит" + (f" *{mask.group(1)}" if mask else ""),
                         rows=rows, warnings=warnings, account_mask=f"*{mask.group(1)}" if mask else None,
                         currency=currency.group(1) if currency else None,
                         opening_balance_minor=opening, closing_balance_minor=closing)
    if m := PERIOD_RE.search(text):
        st.period_from, st.period_to = day(m.group(1)), day(m.group(2))
    if opening is None or closing is None:
        st.warnings.append("Не найдены остатки в шапке выписки")
    elif not warnings and opening + sum(r.amount_minor for r in rows) != closing:
        st.warnings.append("Сумма операций не сходится с остатками в шапке выписки")
    return st


class BccParser:
    bank = "Bank CenterCredit"

    @staticmethod
    def detects(first_page_text: str) -> bool:
        upper = first_page_text.upper()
        return "ЦЕНТРКРЕДИТ" in upper and "ВЫПИСКА ПО СБЕРЕГАТЕЛЬНОМУ" in upper

    def parse(self, data: bytes) -> ParsedStatement:
        with opened(data) as pdf:
            parts = []
            for page in pdf.pages:
                parts.append(page.extract_text(**LOOSE) or "")
                page.close()
        text = "\n".join(parts)
        if not self.detects(parts[0] if parts else ""):
            raise ValueError("Это не выписка Банка ЦентрКредит по депозиту")
        st = parse_text(text)
        if not st.rows and st.closing_balance_minor is None:
            raise ValueError("В выписке не найдено ни одной операции")
        return st
