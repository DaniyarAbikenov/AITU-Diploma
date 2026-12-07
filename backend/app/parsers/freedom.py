"""Freedom Bank PDF statement parser ("Выписка по карте ...", Kaspi-like table).

Columns: Дата | Сумма | Валюта | Операция | Детали. Amounts use a dot for cents and commas for thousands
("-1,090.00 ₸"). Long details wrap onto lines above and below the date line, so every word is assigned to the nearest
date line. Rows are checked against the category totals of the "Краткое содержание операций" block on page 1. The total of
operations "in processing" is printed without a sign, and the bank subtracts currency conversions and cancelled purchases
from its totals although the rows show them as money coming in.
The statement period and the KZT account balance are read from the header ("за период с .. по ..", "KZ.. KZT 589.00 ₸")."""
import io
import re
from datetime import date

from app.parsers.base import ParsedRow, ParsedStatement, find_mask, needs_text

DATE_RE = re.compile(r"^\d{2}\.\d{2}\.\d{4}$")
AMOUNT_RE = re.compile(r"^([+-])\s*([\d,]+)\.(\d{2})\s*[₸$€]?$")
PERIOD_RE = re.compile(r"за\s+период\s+с\s+(\d{2}\.\d{2}\.\d{4})\s+по\s+(\d{2}\.\d{2}\.\d{4})")
BALANCE_RE = re.compile(r"\bKZT\s+(-?[\d,]+)\.(\d{2})\s*₸")
SUMMARY_RE = re.compile(r"^([А-Яа-я ]+?)\s+([+-]?[\d,]+\.\d{2})\s*₸$", re.M)
PENDING = "Сумма в обработке"
CONVERSION = "Перевод валюты"
STOP_STARTS = ("Подлинность справки",)
# x0 borders (pt) between date | amount | currency | operation | details
BORDERS = (150.0, 258.0, 300.0, 372.0)
COLUMNS = ("date", "amount", "currency", "op", "details")


def _minor(sign: str, whole: str, cents: str) -> int:
    value = int(whole.replace(",", "")) * 100 + int(cents)
    return -value if sign == "-" else value


def _column(x0: float) -> str:
    for border, name in zip(BORDERS, COLUMNS, strict=False):
        if x0 < border:
            return name
    return COLUMNS[-1]


def parse_pages(pages_words: list[list[dict]], text: str = "") -> ParsedStatement:
    rows: list[dict] = []
    for words in pages_words:
        stop = min((w["top"] for w in words if w["text"] == "Подлинность"), default=None)
        # an operation line has a date and a signed amount; header lines like "за период с <date> по <date>" do not
        anchors = [w for w in words if DATE_RE.match(w["text"]) and _column(w["x0"]) == "date"
                   and any(_column(o["x0"]) == "amount" and o["text"][:1] in "+-" and abs(o["top"] - w["top"]) < 3
                           for o in words)]
        if not anchors:
            continue
        page_rows = [{"date": a["text"], "top": a["top"], **{c: [] for c in COLUMNS if c != "date"}} for a in anchors]
        head = [w["top"] for w in words if w["text"] == "Детали" and w["top"] < anchors[0]["top"]]
        first = max(head) + 5 if head else anchors[0]["top"] - 14
        for w in words:
            if (stop is not None and w["top"] >= stop - 1) or w in anchors:
                continue
            if w["top"] < first:
                continue  # statement header above the table
            if _column(w["x0"]) == "details":
                continue
            nearest = min(page_rows, key=lambda r: abs(r["top"] - w["top"]))
            column = _column(w["x0"])
            if column != "date":
                nearest[column].append(w)
        details = [w for w in words if _column(w["x0"]) == "details" and w["top"] >= first
                   and (stop is None or w["top"] < stop - 1)]
        _assign_details(page_rows, details)
        rows.extend(page_rows)
    parsed: list[ParsedRow] = []
    warnings: list[str] = []
    for r in rows:
        def cell(name: str, r=r) -> str:
            return " ".join(w["text"] for w in sorted(r[name], key=lambda w: (round(w["top"] / 3), w["x0"])))

        m = AMOUNT_RE.match(cell("amount"))
        if not m:
            warnings.append(f"{r['date']}: не удалось прочитать сумму")
            continue
        details = cell("details")
        op = cell("op")
        # a conversion moves money between the sub-accounts of the same card: neither income nor spending
        parsed.append(ParsedRow(booked_on=_date(r["date"]), amount_minor=_minor(*m.groups()),
                                merchant=details or op, currency=cell("currency") or "KZT",
                                internal=details.startswith(CONVERSION)))
    st = ParsedStatement(bank="Freedom Bank", account_name=_account_name(text), rows=parsed, warnings=warnings,
                         account_mask=find_mask(text.split("Краткое содержание")[0]))
    _header(st, text)
    _reconcile(st, text)
    return st


def _assign_details(rows: list[dict], words: list[dict]) -> None:
    """The details of a row are a block of tightly spaced lines centred on its date line; blocks of different rows are
    further apart. Taking the nearest date for every word would cut a long block between its neighbours."""
    blocks: list[list[dict]] = []
    for w in sorted(words, key=lambda w: w["top"]):
        if blocks and w["top"] - blocks[-1][-1]["top"] < 16:
            blocks[-1].append(w)
        else:
            blocks.append([w])
    for block in blocks:
        low, high = block[0]["top"] - 3, block[-1]["top"] + 3
        inside = [r for r in rows if low <= r["top"] <= high]
        for w in block:
            near = inside or rows
            min(near, key=lambda r: abs(r["top"] - w["top"]))["details"].append(w)


def _date(s: str) -> date:
    d, mo, y = (int(x) for x in s.split("."))
    return date(y, mo, d)


def _header(st: ParsedStatement, text: str) -> None:
    """Period and KZT balance on the statement date, as printed in the header (not derived from the operations)."""
    if m := PERIOD_RE.search(text):
        st.period_from, st.period_to = _date(m.group(1)), _date(m.group(2))
    if m := BALANCE_RE.search(text):
        whole, cents = m.groups()
        value = int(whole.lstrip("-").replace(",", "")) * 100 + int(cents)
        st.closing_balance_minor = -value if whole.startswith("-") else value


def _account_name(text: str) -> str:
    m = re.search(r"Выписка по карте ([^\n]+)", text)
    return f"Freedom {m.group(1).strip()}" if m else "Freedom карта"


def _reconcile(st: ParsedStatement, text: str) -> None:
    head = text.split("Краткое содержание операций по карте:")[-1].split("Подлинность")[0] if "Краткое содержание" in text else ""
    totals = [(-1 if v.startswith("-") or name == PENDING else 1) * int(v.lstrip("+-").replace(".", "").replace(",", ""))
              for name, v in SUMMARY_RE.findall(head)]
    if not totals:
        st.warnings.append("Не найдено краткое содержание операций: сверка не выполнена")
        return
    got = sum(r.amount_minor for r in st.rows if r.currency == "KZT")
    reversed_by_bank = sum(r.amount_minor for r in st.rows if r.currency == "KZT" and r.amount_minor > 0
                           and (r.merchant.startswith(CONVERSION) or "Отмена покупки" in r.merchant))
    if sum(totals) not in (got, got - 2 * reversed_by_bank):
        st.warnings.append(f"Сумма операций не сходится с итогами выписки на {abs(sum(totals) - got) / 100:,.2f} ₸")


class FreedomParser:
    bank = "Freedom Bank"

    @staticmethod
    def detects(first_page_text: str) -> bool:
        return "Фридом Банк" in first_page_text or "bankffin" in first_page_text.lower()

    def parse(self, data: bytes) -> ParsedStatement:
        import pdfplumber

        pages_words: list[list[dict]] = []
        texts: list[str] = []
        try:
            with pdfplumber.open(io.BytesIO(data)) as pdf:
                pages = pdf.pages
                for i, page in enumerate(pages):
                    pages_words.append(page.extract_words(x_tolerance=1.5))
                    if needs_text(i, len(pages)):
                        texts.append(page.extract_text(x_tolerance=1.5) or "")
                    page.close()
        except Exception as e:  # pdfminer raises many different errors for broken files
            raise ValueError("файл не читается как PDF") from e
        text = "\n".join(texts)
        if not self.detects(text) or "Выписка по карте" not in text:
            raise ValueError("Это не выписка Freedom Bank")
        st = parse_pages(pages_words, text)
        if not st.rows:
            raise ValueError("В выписке не найдено ни одной операции")
        return st
