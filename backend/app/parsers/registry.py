"""Statement parsers by bank. The bank is detected from the PDF itself; the name sent by the client is only a
fallback, so choosing the wrong bank in the UI does not break an upload."""
from app.parsers.base import StatementParser
from app.parsers.bcc import BccParser
from app.parsers.eurasian import EurasianParser
from app.parsers.forte import ForteParser
from app.parsers.forte_deposit import ForteDepositParser
from app.parsers.freedom import FreedomParser
from app.parsers.halyk import HalykParser
from app.parsers.kaspi import KaspiParser
from app.parsers.kaspi_business import KaspiBusinessParser
from app.parsers.kaspi_debt import KaspiDebtParser
from app.parsers.otbasy import OtbasyParser
from app.parsers.pdf import first_page_text

# asked in this order. First the documents whose text names other banks (a certificate, then the statements whose
# operations mention Kaspi or Halyk as the other side), last the banks recognised by their name alone
DETECTION_ORDER: tuple[type[StatementParser], ...] = (
    KaspiDebtParser,  # a certificate, not a statement of any account
    OtbasyParser,  # its top-ups name Kaspi and Halyk as the source of the money
    KaspiBusinessParser,  # other banks may be named among its counterparties
    ForteParser, ForteDepositParser, BccParser, EurasianParser, FreedomParser, HalykParser, KaspiParser)

# what the client calls the bank -> the parser to try when the file itself did not say
BY_HINT: dict[str, type[StatementParser]] = {
    "kaspi": KaspiParser, "freedom": FreedomParser, "halyk": HalykParser, "kaspi_business": KaspiBusinessParser,
    "forte": ForteParser, "fortebank": ForteParser, "eurasian": EurasianParser, "bcc": BccParser, "otbasy": OtbasyParser}


def pick_parser(data: bytes, bank_hint: str = "") -> type[StatementParser]:
    """Parser class for this PDF. Raises ValueError for unreadable files, LookupError for unsupported banks."""
    text = first_page_text(data)
    for parser in DETECTION_ORDER:
        if parser.detects(text):
            return parser
    key = bank_hint.lower().split()[0] if bank_hint else ""
    if key in BY_HINT:
        return BY_HINT[key]
    raise LookupError("Не удалось определить банк: сейчас поддерживаются выписки Kaspi Gold, Kaspi Депозит, Kaspi Pay, "
                      "Halyk, Freedom Bank, ForteBank (карта и депозит), Евразийского банка, депозиты Банка ЦентрКредит и Отбасы банка, а также справка Kaspi о задолженности, в PDF")
