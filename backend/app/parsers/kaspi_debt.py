"""Kaspi Bank certificate «СПРАВКА о задолженности»: what is left on each loan contract on the day of the certificate.

It is not a statement: it has no operations, no schedule and no monthly payments. Its header carries personal data
(name, IIN, contract number): nothing of it is returned but the certificate's date and the last 4 characters of a
contract number. Error messages never quote the file."""
import io
import re
from datetime import date

from app.parsers.base import DebtContract, ParsedStatement

_DATE = r"(\d{2}\.\d{2}\.\d{4})"
_MONTHS = ("января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября",
           "ноября", "декабря")
_LONG_DATE = rf"«?(\d{{1,2}})»?\s+({'|'.join(_MONTHS)})\s+(\d{{4}})"
# «12 345,67 ₸»: a currency sign or two decimals, so that dates and contract numbers are never read as money
_MONEY = re.compile(r"(?<![\d.,])(\d{1,3}(?: \d{3})+|\d+)(?:[.,](\d{2}))?(?![\d.,])\s*(₸|тг\b|тенге|KZT)?", re.I)
_BLOCK = re.compile(rf"(?P<title>(?:Кредит(?!ования)|Карта|Рассрочка|Автокредит|Ипотека)[^\n№]{{0,80}}?)\s+от\s+{_DATE}")
_CLOSED = re.compile(r"По\s+[Дд]оговору\s*№\s*(?P<no>[\w\-/]+)\s+задолженность\s+отсутствует", re.I)
_NUMBER = re.compile(r"[Дд]оговор\w*\s*№\s*([\w\-/]+)")
_LABELS = (("limit", r"Лимит\s+кредитования"),
           ("overdue", r"(?:Размер\s+)?[Пп]росроченн\w+\s+задолженност\w+"),
           ("debt", r"Остаток\s+(?:основного\s+)?долга"))
_REQUISITES = re.compile(r"БИК|БИН\b|Реквизит|www\.|QR", re.I)


def _date(s: str) -> date:
    d, m, y = s.split(".")
    return date(int(y), int(m), int(d))


def _issued_on(head: str) -> date | None:
    """The day the certificate speaks about; a birth date in the header is never taken for it."""
    for pat in (rf"по\s+состоянию\s+на\s+{_DATE}", rf"[Дд]ата(?:\s+(?:выдачи|формирования|справки))?\s*:?\s*{_DATE}"):
        for m in re.finditer(pat, head):
            if "рожд" not in head[max(0, m.start() - 20):m.start()].lower():
                return _date(m.group(1))
    if m := re.search(_LONG_DATE, head, re.I):
        return date(int(m.group(3)), _MONTHS.index(m.group(2).lower()) + 1, int(m.group(1)))
    for m in re.finditer(_DATE, head):
        before = head[max(0, m.start() - 30):m.start()].lower()
        if "рожд" not in before and not before.rstrip().endswith(" от"):
            return _date(m.group(1))
    return None


def _amounts(text: str) -> list[tuple[int, int]]:
    """(position, tenge minor) of every sum of money in the text."""
    return [(m.start(), int(m.group(1).replace(" ", "")) * 100 + int(m.group(2) or 0))
            for m in _MONEY.finditer(text) if m.group(2) or m.group(3)]


def _fields(block: str) -> dict[str, int]:
    """The sum of each label: the first one between it and the next label. When the labels stand in a row and the
    sums in the row below, the sums are taken in the order of the labels."""
    found = sorted((m.start(), m.end(), key) for key, pat in _LABELS if (m := re.search(pat, block)))
    money = _amounts(block)
    out = {}
    for i, (_start, end, key) in enumerate(found):
        stop = found[i + 1][0] if i + 1 < len(found) else len(block)
        if here := [v for at, v in money if end <= at < stop]:
            out[key] = here[0]
    if len(out) < len(found):
        row = [v for at, v in money if at >= found[-1][1]]
        if len(row) == len(found):
            out = {key: v for (_s, _e, key), v in zip(found, row, strict=False)}
    return out


def _mask(number: str) -> str:
    return "*" + number[-4:]


def parse_text(text: str) -> ParsedStatement:
    text = re.sub(r"[^\S\n]+", " ", text.replace("\xa0", " "))
    blocks, closed = list(_BLOCK.finditer(text)), list(_CLOSED.finditer(text))
    starts = sorted([m.start() for m in blocks] + [m.start() for m in closed])
    head = text[:starts[0]] if starts else text
    issued = _issued_on(head)
    if issued is None:
        raise ValueError("в справке о задолженности не найдена дата")

    def body(m: re.Match) -> str:
        end = next((s for s in starts if s > m.start()), len(text))
        if (stop := _REQUISITES.search(text, m.end(), end)):
            end = stop.start()
        return text[m.start():end]

    contracts: list[DebtContract] = []
    unread = 0
    for m in blocks:
        chunk = body(m)
        f = _fields(chunk)
        if "debt" not in f:
            # a title repeated in another place, or a contract whose sums were not read
            unread += any(re.search(pat, chunk) for _k, pat in _LABELS)
            continue
        since = _date(m.group(2))
        number = _NUMBER.search(chunk)
        title = " ".join(m.group("title").split())
        contracts.append(DebtContract(title=f"{title} от {m.group(2)}", signed_on=since,
                                      mask=_mask(number.group(1)) if number else None,
                                      limit_minor=f.get("limit"), overdue_minor=f.get("overdue"),
                                      debt_minor=f["debt"]))
    for m in closed:
        when = re.search(rf"закрыт\w*\s+{_DATE}", body(m))
        contracts.append(DebtContract(title="Договор", mask=_mask(m.group("no")), debt_minor=0, overdue_minor=0,
                                      closed=True, closed_on=_date(when.group(1)) if when else None))
    if not contracts:
        raise ValueError("в справке о задолженности не найдены договоры")
    warnings = [f"Не прочитано договоров: {unread}. Сверьте их со справкой"] if unread else []
    return ParsedStatement(bank="Kaspi Bank", account_name="Справка о задолженности", rows=[], issued_on=issued,
                           contracts=contracts, warnings=warnings)


class KaspiDebtParser:
    bank = "Kaspi Bank"

    @staticmethod
    def detects(first_page: str) -> bool:
        t = " ".join(first_page.split()).lower()
        return ("справка" in t and "о задолженности" in t
                and any(k in t for k in ("kaspi", "каспи", "caspkzka", "кредит на покупки", "карта для платежей")))

    def parse(self, data: bytes) -> ParsedStatement:
        import pdfplumber

        with pdfplumber.open(io.BytesIO(data)) as pdf:
            pages = []
            for page in pdf.pages:
                pages.append(page.extract_text(x_tolerance=1.5) or "")
                page.close()
        return parse_text("\n".join(pages))
