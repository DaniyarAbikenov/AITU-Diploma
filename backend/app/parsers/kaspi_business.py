"""Kaspi Pay (Kaspi Business) PDF statement of a sole proprietor's account, one file per account (KZT or USD).

Header: "Лицевой счет" (IBAN), "Валюта счета", "Период", "ИИН/БИН", "Входящий остаток", "Исходящий остаток" (a foreign
account repeats the balances in KZT). Table: № документа | дата и время | Дебет | Кредит | получатель/отправитель |
ИИК | БИК | КНП | назначение платежа. Debit = money out, credit = money in; the currency is that of the account.
The payment code (КНП) tells what the operation is, see `classify`. Rows are checked against both balances."""
import io
import re
from datetime import date
from decimal import Decimal

from app.parsers.base import ParsedRow, ParsedStatement, find_mask

DATE_RE = re.compile(r"(\d{2})\.(\d{2})\.(\d{4})")
AMOUNT_RE = re.compile(r"^(-)?([\d\s]+)(?:[,.](\d{2}))?$")
AMOUNT = r"-?\d[\d \u00a0\u202f]*(?:[,.]\d{1,2})?"
OWN_KNP = {"342"}
FX_KNP = {"213", "223"}  # 223 on the currency account, 213 on the tenge account
FEE_KNP = {"841"}
TAX_KNP = {"010", "012", "089", "911"}  # pension, social, employer's pension contributions; income tax
DEPOSIT_KNP = {"390"}
DEAL_RE = re.compile(r"заявк\S*[\s-]+обязательств\S*\s*№?\s*(\d+)\s+от\s+(\d{2}/\d{2}/\d{4})", re.I)
QR_RE = re.compile(r"\.?\s*(?:Оплата с Kaspi QR|Платежи на Kaspi\.kz)\s*$", re.I)
RATE_RE = re.compile(r"по\s+курсу\s*:?\s*(\d+(?:[.,]\d+)?)", re.I)
SOLD_RE = re.compile(rf"за\s+проданные\s+({AMOUNT})\s*([A-Z]{{3}})", re.I)


def _minor(text: str | None) -> int:
    s = (text or "").strip()
    if not s:
        return 0
    m = AMOUNT_RE.match(s)
    if not m:
        raise ValueError(f"сумма {s!r}")
    value = int(re.sub(r"\s", "", m.group(2))) * 100 + int(m.group(3) or 0)
    return -value if m.group(1) else value


def _date(text: str) -> date:
    m = DATE_RE.search(text)
    if not m:
        raise ValueError(f"дата {text!r}")
    d, mo, y = (int(x) for x in m.groups())
    return date(y, mo, d)


def _flat(text: str | None) -> str:
    return " ".join((text or "").split())


def _clean(purpose: str) -> str:
    """Purpose without account numbers, the client's ИИН and the bank's technical notes."""
    s = re.sub(r"\.?\s*Перечислено на счет.*$", "", purpose)
    s = re.sub(r"\s*(?:сч\.?|№)?\s*KZ\d{2}[A-Z0-9]{10,}", "", s)
    s = re.sub(r"\s*(?:ИИН/?БИН|ИИН|БИН)?\s*:?\s*\b\d{12}\b", "", s)
    return _flat(s)


def deal_key(purpose: str) -> str | None:
    """Number, date and rate of the conversion request: the same in the KZT and the USD statement. The numbers alone
    repeat."""
    no, rate = DEAL_RE.search(purpose), RATE_RE.search(purpose)
    if not no or not rate:
        return None
    return f"fx:{no.group(1)}/{no.group(2)}@{Decimal(rate.group(1).replace(',', '.')).normalize():f}"


def classify(knp: str, purpose: str, party: str, amount_minor: int) -> dict:
    """Payment code and purpose -> merchant, category hint (None = by keywords) and the own-transfer flag."""
    purpose = _clean(purpose)
    low = purpose.lower()
    if knp in FX_KNP or "ин.валют" in low or "за проданные" in low:
        return {"merchant": f"Конвертация валюты: {purpose}", "category": "transfers", "internal": True,
                "deal": deal_key(purpose)}
    if knp in OWN_KNP or (amount_minor < 0 and "перевод собственных средств" in low):
        return {"merchant": purpose or "Перевод собственных средств", "category": "transfers", "internal": True}
    if knp in DEPOSIT_KNP and "депозит" in low and re.search(r"kaspi\s*pay", low):
        return {"merchant": purpose, "category": "transfers", "internal": True}
    if knp in FEE_KNP and amount_minor < 0:
        if "ведение счета" in low:
            return {"merchant": "Комиссия банка: ведение счёта Kaspi Pay", "category": "other"}
        return {"merchant": f"Комиссия банка: {purpose}", "category": "other"}
    if knp in TAX_KNP and amount_minor < 0:
        return {"merchant": f"Налоги и взносы: {purpose}", "category": "other"}
    if amount_minor > 0:
        if "возврат" in low:
            return {"merchant": f"{party}: {purpose}" if party else purpose}
        return {"merchant": f"Поступление на счет: {party or purpose}", "category": "income"}
    if QR_RE.search(purpose):  # the recipient cell holds the bank, the shop is in the purpose
        # savings at Отбасы are the user's own money, as in the Halyk parser
        return {"merchant": QR_RE.sub("", purpose) or purpose, "internal": "пополнение депозита" in low}
    return {"merchant": f"{party}: {purpose}" if party and purpose else party or purpose or "Платёж"}


def _is_start(cells: list[str]) -> bool:
    return len(cells) >= 9 and bool(cells[0]) and bool(DATE_RE.match(cells[1]))


def join_rows(tables: list[list[list[str | None]]]) -> list[list[str]]:
    """Table rows of all pages; a row cut by a page break continues in a row without its own number and date."""
    out: list[list[str]] = []
    for table in tables:
        for raw in table:
            cells = [_flat(c) for c in raw]
            if _is_start(cells):
                out.append(cells)
            elif out and len(cells) >= 9 and not cells[0] and not DATE_RE.match(cells[1]) and not cells[2] and not cells[3]:
                out[-1] = [f"{a} {b}".strip() for a, b in zip(out[-1], cells, strict=False)]
    return out


def parse_rows(tables: list[list[list[str | None]]], currency: str) -> tuple[list[ParsedRow], list[str]]:
    rows: list[ParsedRow] = []
    warnings: list[str] = []
    for cells in join_rows(tables):
        no, when, debit, credit, party, _, _, knp, purpose = cells[:9]
        try:
            amount = _minor(credit) - _minor(debit)
            booked = _date(when)
        except ValueError:
            warnings.append(f"{when[:10]}: не удалось прочитать строку")
            continue
        if not amount:
            warnings.append(f"{when[:10]}: операция без суммы пропущена")
            continue
        c = classify(knp.strip(), purpose, _party(party), amount)
        rows.append(ParsedRow(booked, amount, c["merchant"][:200], currency, internal=c.get("internal", False),
                              ref=no, category=c.get("category"), deal=c.get("deal")))
        if "deal" in c:
            if c["deal"] is None:
                warnings.append(f"{when[:10]}: у конвертации не найден номер заявки или курс, пара не будет связана")
            _check_deal(purpose, amount, currency, when, warnings)
    return rows, warnings


def _check_count(tables: list[list[list[str | None]]], rows: list[ParsedRow], warnings: list[str]) -> None:
    """The last table row prints how many debit and credit operations the statement has."""
    for raw in (r for t in tables for r in t if _flat(r[0] or "").startswith("Итого операций")):
        want = [int(re.sub(r"\s", "", c)) for c in raw[1:] if c and re.fullmatch(r"[\d\s]+", c)]
        got = [sum(r.amount_minor < 0 for r in rows), sum(r.amount_minor > 0 for r in rows)]
        if len(want) == 2 and want != got:
            warnings.append(f"Прочитано операций: {sum(got)}, в итогах выписки: {sum(want)}")
        return


def _check_deal(purpose: str, amount: int, currency: str, when: str, warnings: list[str]) -> None:
    """The printed sum and rate must give the amount of the row (1% for rounding and fees)."""
    sold, rate = SOLD_RE.search(purpose), RATE_RE.search(purpose)
    if not sold or not rate:
        return
    expected = round(Decimal(re.sub(r"\s", "", sold.group(1)).replace(",", ".")) * 100)
    if sold.group(2).upper() != currency:
        expected = round(expected * Decimal(rate.group(1).replace(",", ".")))
    if abs(abs(amount) - expected) > max(expected / 100, 1):
        warnings.append(f"{when[:10]}: сумма конвертации не совпадает с указанным курсом")


def _party(text: str) -> str:
    """Counterparty name without its ИИН/БИН."""
    return _flat(re.sub(r"(?:ИИН/?БИН|БИН/?ИИН|ИИН|БИН)?\s*:?\s*\b\d{12}\b", " ", text)).strip(" ,;")


def _balance(text: str, label: str) -> int | None:
    """The first amount after the label: the balance in the account currency (its KZT equivalent goes second)."""
    m = re.search(rf"{label}\s*(?:\([^)]*\))?\s*:?\s*(?:[A-Z]{{3}}\s*)?({AMOUNT})", text, re.I)
    return _minor(m.group(1)) if m else None


def build(text: str, tables: list[list[list[str | None]]]) -> ParsedStatement:
    """Header text of the first page + tables of all pages -> statement."""
    cur = re.search(r"Валюта\s+сч[её]та\s*:?\s*([A-Z]{3}|тенге)", text, re.I)
    if not cur:
        raise ValueError("в выписке не найдена валюта счёта")
    currency = "KZT" if cur.group(1).lower() == "тенге" else cur.group(1).upper()
    rows, warnings = parse_rows(tables, currency)
    _check_count(tables, rows, warnings)
    st = ParsedStatement(bank="Kaspi Bank", account_name=f"Kaspi Pay {currency}", rows=rows, warnings=warnings,
                         currency=currency, account_mask=find_mask(text.split("Входящий")[0]))
    period = re.search(r"Период\s*:?\s*(?:с\s*)?(\d{2}\.\d{2}\.\d{4})\s*(?:-|–|—|по)\s*(\d{2}\.\d{2}\.\d{4})", text)
    if period:
        st.period_from, st.period_to = _date(period.group(1)), _date(period.group(2))
    st.opening_balance_minor = _balance(text, r"Входящий\s+остаток")
    st.closing_balance_minor = _balance(text, r"Исходящий\s+остаток")
    if st.opening_balance_minor is None or st.closing_balance_minor is None:
        st.warnings.append("Не найден остаток на начало или конец периода: сверка не выполнена")
    elif diff := st.closing_balance_minor - st.opening_balance_minor - sum(r.amount_minor for r in rows):
        st.warnings.append(f"Сумма операций не сходится с остатками на {abs(diff) / 100:,.2f} {currency}")
    return st


class KaspiBusinessParser:
    bank = "Kaspi Bank"

    @staticmethod
    def detects(first_page_text: str) -> bool:
        flat = re.sub(r"\s+", "", first_page_text).lower().replace("ё", "е")
        # 722 is Kaspi's code inside the IBAN: names of other banks may stand among the counterparties
        return ("лицевойсчет" in flat and "входящийостаток" in flat and "наименованиеклиента" in flat
                and re.search(r"kz\d{2}722", flat) is not None)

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
            raise ValueError("это не выписка Kaspi Pay")
        st = build(text, tables)
        if not st.rows:
            raise ValueError("в выписке не найдено ни одной операции")
        return st
