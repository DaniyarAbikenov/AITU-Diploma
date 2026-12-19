"""Statement parsers by bank. The bank is detected from the PDF itself; the name sent by the client is only a
fallback, so choosing the wrong bank in the UI does not break an upload."""
import io

from app.parsers.bcc import BccParser
from app.parsers.eurasian import EurasianParser
from app.parsers.forte import ForteParser
from app.parsers.forte_deposit import ForteDepositParser
from app.parsers.freedom import FreedomParser
from app.parsers.halyk import HalykParser
from app.parsers.kaspi_debt import KaspiDebtParser
from app.parsers.kaspi import KaspiParser
from app.parsers.kaspi_business import KaspiBusinessParser
from app.parsers.otbasy import OtbasyParser

PARSERS = {"kaspi": KaspiParser, "freedom": FreedomParser, "halyk": HalykParser, "kaspi_business": KaspiBusinessParser,
           "forte": ForteParser, "fortebank": ForteParser, "eurasian": EurasianParser, "bcc": BccParser,
           "otbasy": OtbasyParser}


def first_page_text(data: bytes) -> str:
    import pdfplumber

    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            return pdf.pages[0].extract_text(x_tolerance=1.5) or ""
    except Exception as e:  # pdfminer raises many different errors for broken files
        raise ValueError("файл не читается как PDF") from e


def pick_parser(data: bytes, bank_hint: str = ""):
    """Parser class for this PDF. Raises ValueError for unreadable files, LookupError for unsupported banks."""
    text = first_page_text(data)
    if KaspiDebtParser.detects(text):  # first: a certificate, not a statement of any account
        return KaspiDebtParser
    if OtbasyParser.detects(text):  # first: its top-ups name Kaspi and Halyk as the source of the money
        return OtbasyParser
    if KaspiBusinessParser.detects(text):  # first: other banks may be named among its counterparties
        return KaspiBusinessParser
    # before the others: the operations of these name other banks
    if ForteParser.detects(text):
        return ForteParser
    if ForteDepositParser.detects(text):
        return ForteDepositParser
    if BccParser.detects(text):
        return BccParser
    if EurasianParser.detects(text):
        return EurasianParser
    if FreedomParser.detects(text):
        return FreedomParser
    if HalykParser.detects(text):
        return HalykParser
    if KaspiParser.detects(text):
        return KaspiParser
    key = bank_hint.lower().split()[0] if bank_hint else ""
    if key in PARSERS:
        return PARSERS[key]
    raise LookupError("Не удалось определить банк: сейчас поддерживаются выписки Kaspi Gold, Kaspi Депозит, Kaspi Pay, "
                      "Halyk, Freedom Bank, ForteBank (карта и депозит), Евразийского банка, депозиты Банка ЦентрКредит и Отбасы банка, а также справка Kaspi о задолженности, в PDF")
