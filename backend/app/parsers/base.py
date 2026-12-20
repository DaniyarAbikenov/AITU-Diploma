from dataclasses import dataclass, field
from datetime import date
from typing import Protocol


@dataclass(frozen=True)
class ParsedRow:
    booked_on: date
    amount_minor: int  # negative = expense
    merchant: str
    currency: str = "KZT"
    internal: bool = False  # moves money between the user's own accounts, not income or expense
    ref: str | None = None  # the bank's document number, when the statement prints one
    category: str | None = None  # category known from the payment code; None -> by keywords
    deal: str | None = None  # currency conversion id shared by both accounts' statements


@dataclass(frozen=True)
class DebtContract:
    """One contract of a debt certificate (parsers/kaspi_debt.py). Sums are tenge minor; None = not stated."""
    title: str  # «Кредит на Покупки от 14.03.2025»; «Договор» for a closed one known only by its number
    debt_minor: int
    overdue_minor: int | None = None
    limit_minor: int | None = None
    signed_on: date | None = None
    mask: str | None = None  # «*1234»: the end of the contract number
    closed: bool = False
    closed_on: date | None = None


@dataclass
class ParsedStatement:
    bank: str
    account_name: str
    rows: list[ParsedRow]
    closing_balance_minor: int | None = None
    period_from: date | None = None  # statement period from the header; None -> taken from the operation dates
    period_to: date | None = None
    warnings: list[str] = field(default_factory=list)
    opening_balance_minor: int | None = None
    currency: str | None = None  # account currency from the header; None -> taken from the operations
    account_mask: str | None = None  # "*1234": last 4 digits of the card/account number in the header, if printed
    # what the bank's product is, when the statement says it: the type of a new account (None -> by its name), money
    # for goals (housing savings), and whether the product expects a top-up every month (services/regular_topup.py)
    account_kind: str | None = None
    regular_topup: bool = False
    notes: list[str] = field(default_factory=list)  # information for the report that is not a problem of the file

    # a debt certificate is not a statement: it has contracts instead of rows and creates no operations
    contracts: list[DebtContract] = field(default_factory=list)
    issued_on: date | None = None

    @property
    def statement_key(self) -> str:
        """Stable identity of the statement's account: by number when the header has one, else by its name."""
        return f"{self.bank}|{self.account_mask}" if self.account_mask else f"{self.bank}|name:{self.account_name}"


def needs_text(index: int, pages: int) -> bool:
    """Plain text is only needed for the header and the balances: the first pages and the last one. Words of every
    page are extracted anyway; extracting the text of all of them again would take as long a second time."""
    return pages <= 6 or index < 2 or index == pages - 1


MASK_RE = r"(?:KZ\d{2}[A-Z0-9]{9,}(\d{4})|\*{1,}\s?(\d{4})|\b\d{4}\s?\*+\s?(\d{4})\b)"


def find_mask(text: str) -> str | None:
    """Last 4 digits of an IBAN or a masked card number in the header text, as "*1234"."""
    import re

    m = re.search(MASK_RE, text)
    if not m:
        return None
    return "*" + next(g for g in m.groups() if g)


class StatementParser(Protocol):
    """One implementation per bank product, listed in registry.py. Unknown lines must not abort the import: collect them
    and report."""

    bank: str

    @staticmethod
    def detects(first_page_text: str) -> bool:
        """Whether the first page says the file is this bank's document."""

    def parse(self, data: bytes) -> ParsedStatement:
        """Raises ValueError, with words for the person, when the file is not this document or has no operations."""
