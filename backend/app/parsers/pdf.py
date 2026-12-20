"""What every statement parser needs from a PDF, and the few formats all the banks print the same way. How a bank writes
its amounts stays in its own parser: the differences are the rules of that bank."""
import io
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date

from app.parsers.base import needs_text

UNREADABLE = "файл не читается как PDF"
LOOSE = {"x_tolerance": 1.5}  # letters this close are one word: most banks print tighter than pdfplumber expects
TABLE = {"text_x_tolerance": 1.5}


@contextmanager
def opened(data: bytes) -> Iterator:
    """The open PDF. pdfminer raises many different errors for broken files: all of them become one ValueError."""
    import pdfplumber

    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            yield pdf
    except Exception as e:
        raise ValueError(UNREADABLE) from e


def first_page_text(data: bytes) -> str:
    with opened(data) as pdf:
        return pdf.pages[0].extract_text(**LOOSE) or ""


# Each page is closed as soon as it is read: that drops its parsed objects, so memory stays flat on long statements.

def text_and_tables(data: bytes, table: dict = TABLE) -> tuple[str, list]:
    """The text of the first page (the header) and the tables of every page."""
    with opened(data) as pdf:
        text, tables = pdf.pages[0].extract_text(**LOOSE) or "", []
        for page in pdf.pages:
            tables.extend(page.extract_tables(table))
            page.close()
    return text, tables


def words_and_text(data: bytes, **tolerance) -> tuple[list[list[dict]], str]:
    """The words of every page and the text of those pages that hold the header and the balances."""
    words, texts = [], []
    with opened(data) as pdf:
        pages = pdf.pages
        for i, page in enumerate(pages):
            words.append(page.extract_words(**tolerance))
            if needs_text(i, len(pages)):
                texts.append(page.extract_text(**tolerance) or "")
            page.close()
    return words, "\n".join(texts)


def day(s: str) -> date:
    """«31.12.2026» or «31.12.26»."""
    d, m, y = (int(x) for x in s.split("."))
    return date(y if y >= 100 else 2000 + y, m, d)


def comma_minor(s: str) -> int:
    """«12 345,67» as minor units."""
    whole, cents = s.replace(" ", "").split(",")
    return int(whole) * 100 + int(cents)
