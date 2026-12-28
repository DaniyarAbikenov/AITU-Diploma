"""Statement imports, their coverage, debt certificates."""
from typing import Literal

from pydantic import BaseModel, Field

from app.core.inputs import IsoDate
from app.schemas.common import InModel


class GoalProposalOut(BaseModel):
    """Tie a goal to the deposit: link `goalId` when the user has such a goal without an account, else create `name`."""
    accountId: str
    accountName: str
    name: str
    goalId: str | None = None
    goalName: str | None = None


class TopupPaymentOut(BaseModel):
    """The monthly top-up proposed as a payment of the plan; `estimated`: the top-ups vary, «уточните сумму»."""
    id: str
    name: str
    amount: int | float
    dayOfMonth: int
    currency: str = "KZT"
    estimated: bool = False


class LoanOptionOut(BaseModel):
    id: str
    name: str
    payment: int | float
    debtLeft: int | float | None = None


class LoanQuestionOut(BaseModel):
    """A payment of this statement that fits several loans alike: the person says whose it is."""
    transactionId: str
    date: str
    merchant: str
    amount: int | float
    loans: list[LoanOptionOut]


class ImportReportOut(BaseModel):
    id: str
    status: Literal["processing", "done", "failed"]
    parsed: int
    needsReview: int
    period: dict[str, str]
    bank: str
    warnings: list[str] = []
    skipped: int = 0  # rows that could not be imported (named in warnings); the rest went in
    duplicates: int = 0  # rows loaded before: not added twice
    accountId: str | None = None
    accountName: str | None = None
    notes: list[str] = []  # information from the statement that is not a problem (interest accrued for the year)
    # a deposit that expects a top-up every month (services/regular_topup.py): what the user is asked to decide
    goalProposal: GoalProposalOut | None = None
    topupPayment: TopupPaymentOut | None = None
    hinted: int = 0  # operations of this statement waiting for review that have a hint from other people
    loanQuestions: list[LoanQuestionOut] = []  # payments of this statement whose loan is not clear


class CoverageSpan(BaseModel):
    start: str
    end: str
    days: int


class AccountCoverageOut(BaseModel):
    accountId: str
    bank: str
    name: str
    coveredFrom: str
    coveredTo: str
    coveredDays: int
    daysSinceLast: int  # days from the end of the newest statement to today
    gaps: list[CoverageSpan] = []  # days between statements: their operations are missing
    quiet: list[CoverageSpan] = []  # a current account with no operation for 30+ days inside its statements


class CoverageOut(BaseModel):
    """Which days the statements cover (DP-23). Accounts kept by hand are not listed."""
    accounts: list[AccountCoverageOut]
    historyDays: int  # days covered by at least one statement
    needDays: int  # the history the probabilities of the forecast need
    enough: bool


class ImportAccountOption(BaseModel):
    id: str
    bank: str
    name: str
    currency: str
    numberMask: str | None = None


class CertificateLoanOut(BaseModel):
    """A loan of the user a contract of the certificate may be: what the app knows now, to compare."""
    id: str
    name: str
    payment: int | float
    dayOfMonth: int  # the usual payment day: offered for the loans the certificate adds
    debtLeft: int | float | None = None  # now, by the app; None = not stated
    debtTypedOn: str | None = None


class CertificateContractOut(BaseModel):
    key: str
    title: str
    mask: str | None = None
    signedOn: str | None = None
    limit: int | float | None = None
    overdue: int | float | None = None
    debt: int | float
    closed: bool = False
    closedOn: str | None = None
    loanId: str | None = None  # the suggested loan of this contract
    matchedBy: Literal["contract", "limit", "debt"] | None = None


class CertificateOut(BaseModel):
    issuedOn: str
    contracts: list[CertificateContractOut]
    loans: list[CertificateLoanOut]
    missing: list[CertificateLoanOut] = []  # loans an earlier certificate named that this one does not: closed? the person says


class CertificateItemIn(InModel):
    """What the person confirmed for one contract. "update" writes the certificate into the chosen loan, "create"
    adds a loan; the monthly payment and its day are the person's: the certificate does not state them."""
    key: str = Field(min_length=1, max_length=120)
    action: Literal["update", "create"]
    loanId: str | None = None
    name: str | None = Field(default=None, min_length=1, max_length=200)
    kind: Literal["credit", "installment"] | None = None
    payment: float | None = Field(default=None, gt=0, le=1e12)
    dayOfMonth: int | None = Field(default=None, ge=1, le=31)
    debt: float = Field(ge=0, le=1e12)
    overdue: float | None = Field(default=None, ge=0, le=1e12)
    closedOn: IsoDate | None = None


class CertificateIn(InModel):
    issuedOn: IsoDate
    items: list[CertificateItemIn] = Field(default=[], max_length=50)
    closedLoans: list[str] = Field(default=[], max_length=50)  # loans the person confirmed closed (the contract is absent)


class CertificateDoneOut(BaseModel):
    updated: int
    created: int
    closed: int = 0


class ImportPreviewOut(BaseModel):
    """What the statement is and which account it would go to. Nothing is written yet."""
    bank: str
    accountName: str
    numberMask: str | None = None  # "*1234" from the header; null = the header has no number
    currency: str
    periodFrom: str | None = None
    periodTo: str | None = None
    operations: int
    openingBalance: int | float | None = None
    closingBalance: int | float | None = None
    suggestedAccountId: str | None = None
    matchedBy: Literal["number", "name", "saved"] | None = None
    # true when the account could not be identified by number: the user must pick an account or "new"
    needsChoice: bool
    accounts: list[ImportAccountOption]
    warnings: list[str] = []
    certificate: "CertificateOut | None" = None  # a debt certificate instead of a statement: POST /loans/certificate


class StatementLinkOut(BaseModel):
    """A remembered answer: statements with this key go to this account."""
    id: str
    bank: str
    label: str  # "*1234" or the name from the statement header
    currency: str | None = None
    accountId: str
    accountName: str


class StatementLinkIn(InModel):
    accountId: str


class ImportUndoOut(BaseModel):
    """What undoing an import removes (services/import_undo.py): shown before, returned after."""
    operations: int
    edited: int  # operations the person changed: their changes go too
    linked: int  # operations tied to a payment, an income, a one-off item or a goal
    transfers: int  # sides of a transfer pair: the other side stays, without a pair
    checkpoint: bool  # the balance from the statement header leaves the account
    removesAccount: bool  # the import created the account and nothing else is in it
    legacy: bool = False  # made before 2026-12-10: check the account's balance and link after undoing


class ImportItemOut(BaseModel):
    """One uploaded statement, for «Загруженные выписки»."""
    id: str
    bank: str
    source: str
    accountId: str | None = None
    accountName: str | None = None
    periodFrom: str | None = None
    periodTo: str | None = None
    parsed: int  # operations it added
    duplicates: int = 0
    createdAt: str


class ImportJsonIn(InModel):
    bank: str


MAX_PARSED_ROWS = 50_000


class ParsedRowIn(InModel):
    """One operation read from a statement on the person's device."""
    bookedOn: IsoDate
    amountMinor: int = Field(ge=-(10**14), le=10**14)
    merchant: str = Field(max_length=300)
    currency: str = Field(default="KZT", pattern=r"^[A-Z]{3}$")
    internal: bool = False
    ref: str | None = Field(default=None, max_length=64)
    category: str | None = Field(default=None, max_length=40)
    deal: str | None = Field(default=None, max_length=64)


class ParsedStatementIn(InModel):
    """What the browser read from the PDF instead of the file itself. The server checks every field as it checks a
    typed one: the data is the person's own, but it must never break a report or write a made-up category."""
    bank: str = Field(min_length=1, max_length=40)
    accountName: str = Field(min_length=1, max_length=120)
    rows: list[ParsedRowIn] = Field(max_length=MAX_PARSED_ROWS)
    closingBalanceMinor: int | None = Field(default=None, ge=-(10**14), le=10**14)
    openingBalanceMinor: int | None = Field(default=None, ge=-(10**14), le=10**14)
    periodFrom: IsoDate | None = None
    periodTo: IsoDate | None = None
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    accountMask: str | None = Field(default=None, pattern=r"^\*[0-9A-Za-z]{1,10}$")
    accountKind: Literal["current", "savings", "deposit", "cash"] | None = None
    regularTopup: bool = False
    warnings: list[str] = Field(default_factory=list, max_length=50)
    notes: list[str] = Field(default_factory=list, max_length=20)
    accountId: str | None = Field(default=None, max_length=20)  # "auto" | "new" | an account id: used by the import only
