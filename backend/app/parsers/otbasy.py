"""Otbasy Bank (housing construction savings) deposit PDF statement parser ("Выписка по депозиту").

Every page has the same header (the bank's name, БИК HCSKKZKA, the registration number and the date of the document)
and a footer with a link to otbasybank.kz. The first page holds the client block (ИИН, account currency, the deposit's
IBAN) and the "Краткая информация" block: opening balance, total in, total out, closing balance and the sum not yet
rewarded by the state premium. A ruled table Дата | Операция | Описание follows; the amount is signed ("+ 34 000,00 ₸",
the ₸ often wraps to its own line) and the description takes several lines.

Operations: a top-up ("Внесение денег на сберегательный счет по депозиту ... от АО "Kaspi bank"") is the owner's money
moved from another own account; interest ("Выплата вознаграждения по депозиту") and the state premium ("Премия
государства") are income of the deposit. After the operations the section "Вознаграждение за текущий год" lists the
interest accrued so far, with the same columns: it is paid at the end of the year, so these lines are not operations
(and are not in "Итого приход"); their sum is reported as a note."""
import io
import re
from datetime import date

from app.parsers.base import ParsedRow, ParsedStatement

BANK = "Otbasy Bank"
DATE_RE = re.compile(r"^\d{2}\.\d{2}\.\d{4}$")
MONEY = r"\d{1,3}(?: \d{3})*,\d{2}"
AMOUNT_RE = re.compile(rf"^([+-])\s*({MONEY})\s*₸?$")
PERIOD_RE = re.compile(r"Выписка по депозиту\s+[cс]\s*(\d{2}\.\d{2}\.\d{4})\s*г?\.?\s*по\s*(\d{2}\.\d{2}\.\d{4})")
IBAN_RE = re.compile(r"Депозит:\s*(KZ\d{2}[0-9A-Z]{14,})")
CURRENCY_RE = re.compile(r"Валюта сч[её]та:\s*([A-Z]{3})")
ACCRUED_TITLE = "Вознаграждение за текущий год"
TOTALS = {"opening": "Входящий остаток", "in": "Итого приход", "out": "Итого расход", "closing": "Исходящий остаток"}
NOT_REWARDED_RE = re.compile(rf"Сумма не поощренная\s+(?:премией государства\s+)?({MONEY})\s*₸")
SOURCE_RE = re.compile(r"(?:принятые\s+)?от\s+(.+)$")


def _date(s: str) -> date:
    d, m, y = (int(x) for x in s.split("."))
    return date(y, m, d)


def _minor(s: str) -> int:
    whole, cents = s.replace(" ", "").split(",")
    return int(whole) * 100 + int(cents)


def _flat(s: str | None) -> str:
    return " ".join((s or "").replace("\xa0", " ").split())


def _total(text: str, label: str) -> int | None:
    m = re.search(rf"{label}\s+({MONEY})\s*₸", text)
    return _minor(m.group(1)) if m else None


def _source(desc: str) -> str | None:
    """Where a top-up came from: 'АО "Kaspi bank"', 'Народного банка'."""
    tail = desc.split("по депозиту", 1)[-1].strip()
    m = SOURCE_RE.search(tail)
    return m.group(1).strip() if m else None


def is_accrual(desc: str) -> bool:
    return desc.lower().startswith("начисление процентов")


def classify(booked: date, amount: int, desc: str) -> ParsedRow:
    low = desc.lower()
    if "премия государства" in low:
        return ParsedRow(booked, amount, "Премия государства", category="income" if amount > 0 else None)
    if "налог" in low:
        return ParsedRow(booked, amount, "Налог на вознаграждение")
    if "вознагражд" in low or "процент" in low:
        return ParsedRow(booked, amount, "Вознаграждение по депозиту", category="income" if amount > 0 else None)
    if amount > 0 and ("внесение" in low or "пополнен" in low):
        src = _source(desc)
        merchant = "Пополнение депозита" + (f" от {src}" if src else "")
        return ParsedRow(booked, amount, merchant[:200], internal=True, category="transfers")
    if amount < 0:
        # the money goes back to the owner (a withdrawal or the payout of the savings), as in the other deposit parsers
        return ParsedRow(booked, amount, "Снятие с депозита", internal=True, category="transfers")
    return ParsedRow(booked, amount, (desc or "Поступление")[:200])


def parse_pages(pages: list[tuple[str, list[list[list[str | None]]], list[bool]]]) -> ParsedStatement:
    """pages: (text, tables, accrued) per page; accrued[i] says whether table i lies in the accrued interest section."""
    text = pages[0][0] if pages else ""
    rows: list[ParsedRow] = []
    warnings: list[str] = []
    accrued = 0
    for _, tables, flags in pages:
        for table, in_accrued in zip(tables, flags, strict=True):
            for cells in table:
                if len(cells) != 3:
                    continue
                when, amount_s, desc = _flat(cells[0]), _flat(cells[1]), _flat(cells[2])
                if not DATE_RE.match(when):
                    continue
                m = AMOUNT_RE.match(amount_s)
                if not m:
                    warnings.append(f"{when}: не удалось прочитать сумму")
                    continue
                amount = _minor(m.group(2)) * (-1 if m.group(1) == "-" else 1)
                if in_accrued or is_accrual(desc):
                    accrued += amount
                    continue
                rows.append(classify(_date(when), amount, desc))
    iban = IBAN_RE.search(text)
    mask = f"*{iban.group(1)[-4:]}" if iban else None
    currency = CURRENCY_RE.search(text)
    st = ParsedStatement(bank=BANK, account_name="Отбасы Депозит" + (f" {mask}" if mask else ""), rows=rows,
                         warnings=warnings, account_mask=mask, currency=currency.group(1) if currency else "KZT",
                         account_kind="deposit", for_goals=True, regular_topup=True)
    if m := PERIOD_RE.search(text):
        st.period_from, st.period_to = _date(m.group(1)), _date(m.group(2))
    totals = {k: _total(text, label) for k, label in TOTALS.items()}
    st.opening_balance_minor, st.closing_balance_minor = totals["opening"], totals["closing"]
    if None in totals.values():
        st.warnings.append("Не найдены остатки и итоги в шапке выписки")
    elif not warnings:
        net = sum(r.amount_minor for r in rows)
        if totals["opening"] + totals["in"] - totals["out"] != totals["closing"]:
            st.warnings.append("Итоги в шапке выписки не сходятся: входящий остаток + приход − расход ≠ исходящий остаток")
        elif net != totals["in"] - totals["out"]:
            st.warnings.append("Сумма операций не сходится с итогами прихода и расхода в шапке выписки")
    if accrued:
        st.notes.append(f"Вознаграждение за текущий год начислено {_money(accrued)} ₸: банк зачислит его в конце года, "
                        "в операции оно не входит")
    if m := NOT_REWARDED_RE.search(text):
        st.notes.append(f"Сумма, не поощрённая премией государства: {m.group(1)} ₸")
    return st


def _money(minor: int) -> str:
    return f"{minor / 100:,.2f}".replace(",", " ").replace(".", ",")


class OtbasyParser:
    bank = BANK

    @staticmethod
    def detects(first_page_text: str) -> bool:
        """By the bank's own link in the footer, or its БИК next to the title of a deposit statement. The bank's name
        alone is not enough: other banks' statements name it in top-ups of these deposits ("Отбасы банк. Пополнение
        депозита"). Checked before Kaspi, whose name is in the descriptions of the top-ups here."""
        return "otbasybank.kz" in first_page_text.lower() or (
            "HCSKKZKA" in first_page_text and "Выписка по депозиту" in first_page_text)

    def parse(self, data: bytes) -> ParsedStatement:
        import pdfplumber

        pages = []
        try:
            with pdfplumber.open(io.BytesIO(data)) as pdf:
                in_accrued = False  # the section goes on over the next pages
                for page in pdf.pages:
                    text = page.extract_text(x_tolerance=1.5) or ""
                    found = page.find_tables({"text_x_tolerance": 1.5})
                    title = page.search(ACCRUED_TITLE, regex=False)
                    start = title[0]["top"] if title else None
                    flags = [in_accrued or (start is not None and t.bbox[1] > start) for t in found]
                    in_accrued = in_accrued or start is not None
                    pages.append((text, [t.extract() for t in found], flags))
                    page.close()
        except Exception as e:  # pdfminer raises many different errors for broken files
            raise ValueError("файл не читается как PDF") from e
        if not pages or not self.detects(pages[0][0]):
            raise ValueError("Это не выписка Отбасы банка")
        if "Выписка по депозиту" not in pages[0][0]:
            raise ValueError("Из Отбасы банка поддерживается только выписка по депозиту")
        st = parse_pages(pages)
        if not st.rows and st.closing_balance_minor is None:
            raise ValueError("В выписке не найдено ни одной операции")
        return st
