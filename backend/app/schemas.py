"""API contract. Field names intentionally mirror the frontend's src/api/types.ts (camelCase, plus
snake_case as_of / model_version on forecast payloads). Amounts are tenge (major units)."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.inputs import MAX_MONEY, IsoDate, Month
from app.core.passwords import MAX_LEN

Status = Literal["ok", "warn", "risk"]
Currency = Literal["KZT", "USD", "EUR", "RUB"]  # account currencies (rates from nationalbank.kz)


# ---- auth / profile

class InModel(BaseModel):
    """Anything a client sends: no endless strings, no NaN or Infinity."""
    model_config = ConfigDict(str_max_length=1000, allow_inf_nan=False)


class RegisterIn(InModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=254)
    password: str = Field(max_length=MAX_LEN)
    name: str = Field(min_length=1, max_length=120)
    city: str | None = Field(default=None, max_length=80)
    consent: bool = False  # consent to personal data processing; registration is refused without it
    role: Literal["user"] = "user"  # other roles are given only by an administrator


class LoginIn(InModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=MAX_LEN)


class PasswordIn(InModel):
    password: str = Field(max_length=MAX_LEN)


class PasswordChangeIn(InModel):
    current: str = Field(max_length=MAX_LEN)
    new: str = Field(max_length=MAX_LEN)


class UserOut(BaseModel):
    id: str
    email: str
    name: str
    city: str
    currency: Literal["KZT"] = "KZT"
    timezone: str = "Asia/Almaty"
    tourDone: bool = False  # the guided tour was finished or skipped
    pinnedToday: str | None = None  # fixed date of the demo account (or of tests); null = the real date
    # null = not provided yet; the UI asks for it instead of showing zero
    plannedIncome: int | float | None = None
    essentialExpenses: int | float | None = None
    workHours: int | None = None
    dependents: int | None = None  # people the user supports
    indexPayments: bool = False
    indexIncome: bool = False
    role: str = "user"
    mustChangePassword: bool = False
    consentAt: str | None = None
    consentVersion: str | None = None
    phone: str | None = None
    language: str = "ru"
    avatar: str | None = None  # data URL of a small image, null = initials
    # category choices help other people as anonymous hints (services/merchant_hints.py)
    shareCategoryVotes: bool = True


class SessionOut(BaseModel):
    id: str
    device: str | None = None
    createdAt: str
    expiresAt: str
    current: bool = False


class AuthOut(BaseModel):
    """The session itself is in the httpOnly cookie; token stays null (it was the Bearer token before the cookie)."""
    token: str | None = None
    csrf: str
    user: UserOut
    onboarded: bool
    impersonating: bool = False  # an administrator works in this account (POST /admin/users/{id}/impersonate)


class CsrfOut(BaseModel):
    csrf: str


class ProfilePatch(InModel):
    """Only the fields sent are changed. Sending null for a plan field marks it as unknown again."""
    name: str | None = Field(default=None, min_length=1, max_length=120)
    city: str | None = Field(default=None, max_length=80)
    timezone: str | None = Field(default=None, max_length=40)
    plannedIncome: float | None = Field(default=None, ge=0, le=1e12)
    essentialExpenses: float | None = Field(default=None, ge=0, le=1e12)
    workHours: int | None = Field(default=None, ge=1, le=744)
    dependents: int | None = Field(default=None, ge=0, le=20)
    indexPayments: bool | None = None  # forecast: payments (not loans) grow by official inflation; off by default
    indexIncome: bool | None = None
    tourDone: Literal[True] | None = None  # only ever set: replaying the tour changes nothing on the server
    phone: str | None = Field(default=None, max_length=32)
    language: Literal["ru", "kk", "en"] | None = None
    avatar: str | None = Field(default=None, max_length=200_000)  # "" or null removes it
    shareCategoryVotes: bool | None = None


class Ok(BaseModel):
    ok: bool = True


# ---- subcategories and the survey
class CatSubOut(BaseModel):
    id: str
    category: str
    label: str
    emoji: str
    custom: bool
    hidden: bool
    keywords: list[str] = []


class SubCategoryGroupOut(BaseModel):
    category: str
    subcategories: list[CatSubOut]


class SubIn(InModel):
    category: str = Field(max_length=40)
    label: str = Field(min_length=1, max_length=24)
    keywords: list[str] = Field(default_factory=list, max_length=10)


class SubPatch(InModel):
    label: str | None = Field(default=None, max_length=24)
    hidden: bool | None = None
    keywords: list[str] | None = Field(default=None, max_length=10)


class SubChoice(InModel):
    subId: str = Field(max_length=60)
    level: int = Field(ge=0, le=2)
    ticket: float | None = Field(default=None, gt=0, le=100_000_000)


class SubAnswerIn(InModel):
    choices: list[SubChoice] = Field(max_length=60)


class SubChipOut(BaseModel):
    id: str
    label: str
    emoji: str
    custom: bool
    level: int
    ticket: float | None = None
    typical: float | None = None
    hint: list[float] | None = None


class SubPlaceOut(BaseModel):
    merchant: str
    ops: int
    amount: float


class SubCardOut(BaseModel):
    category: str
    name: str
    monthly: float
    firstChips: int
    chips: list[SubChipOut]
    places: list[SubPlaceOut]


class SubNextOut(BaseModel):
    card: SubCardOut | None = None


class MerchantSubIn(InModel):
    merchant: str = Field(min_length=1, max_length=200)
    subId: str | None = Field(default=None, max_length=60)


class TxSubIn(InModel):
    subId: str | None = Field(default=None, max_length=60)


class SubNotThisIn(InModel):
    subId: str = Field(max_length=60)


class SubLineOut(BaseModel):
    subId: str
    label: str
    emoji: str
    share: float
    low: float
    high: float
    amount: float
    factShare: float
    source: Literal["data", "answers", "typical"]
    places: list[str] = []
    ticket: float | None = None
    visits: int | None = None


class SubBreakdownOut(BaseModel):
    category: str
    months: int
    monthly: float
    ops: int
    hasSubcategories: bool
    answered: bool
    top: str | None = None
    restShare: float
    unnamedOps: int
    unknownOps: int
    lines: list[SubLineOut]


# ---- accounts / transactions
AccountKind = Literal["current", "savings", "deposit", "cash"]
Early = Literal["yes", "no", "lose_interest"]
TxKind = Literal["expense", "income", "income_salary", "income_other", "income_interest", "transfer_own",
                 "transfer_third_party"]


class AccountOut(BaseModel):
    id: str
    bank: str
    name: str
    currency: Currency
    balance: int | float
    kind: AccountKind | None = None
    confirmed: bool = False
    # false when no checkpoint or statement balance exists: `balance` is then a placeholder, not a real 0
    balanceKnown: bool = False
    balanceAsOf: str | None = None
    balanceSource: Literal["manual", "statement"] | None = None
    # checkpoint balance plus manual operations dated after it (null when the balance is unknown)
    currentBalance: int | float | None = None
    # tenge equivalents at the latest official rate (null for an unknown balance or a currency without a rate);
    # `balance` and `currentBalance` stay in the account currency
    rate: float | None = None
    rateDate: str | None = None
    rateStale: bool = False
    balanceKzt: int | float | None = None
    currentBalanceKzt: int | float | None = None
    # change of the tenge equivalent since the balance date caused by the rate alone (not income or spending)
    revaluationKzt: int | float | None = None
    # availability: frozen money stays in capital but not in the liquid pool until frozenUntil
    frozenUntil: str | None = None
    countTopups: bool = False  # transfers into this savings or deposit account count as spending
    frozenAmount: int | float | None = None  # in the account currency, 0 when nothing is frozen today
    availableBalance: int | float | None = None
    frozenKzt: int | float | None = None
    availableKzt: int | float | None = None
    interestRate: float | None = None
    creditLimit: int | float | None = None  # the bank's limit inside the balance, in the account currency
    creditDebt: int | float | None = None  # what of that limit is used now
    earlyWithdrawal: Early | None = None
    numberMask: str | None = None  # last digits of the card/account number from statements


class AccountIn(InModel):
    bank: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=120)
    kind: AccountKind
    currency: Currency = "KZT"
    frozenUntil: IsoDate | None = None
    frozenAmount: float | None = Field(default=None, ge=0, le=1e12)
    interestRate: float | None = Field(default=None, ge=0, le=100)
    creditLimit: float | None = Field(default=None, gt=0, le=1e12)
    earlyWithdrawal: Early | None = None
    balance: float | None = Field(default=None, ge=-1e12, le=1e12)
    balanceAsOf: IsoDate | None = None
    countTopups: bool = False


class AccountPatch(InModel):
    """Availability fields: sending null clears them (the money becomes available)."""
    bank: str | None = Field(default=None, min_length=1, max_length=80)
    name: str | None = Field(default=None, min_length=1, max_length=120)
    kind: AccountKind | None = None
    currency: Currency | None = None
    confirmed: bool | None = None
    countTopups: bool | None = None
    goalId: str | None = None  # sent: link this goal to the account; null: no goal; not sent: unchanged
    frozenUntil: IsoDate | None = None
    frozenAmount: float | None = Field(default=None, ge=0, le=1e12)
    interestRate: float | None = Field(default=None, ge=0, le=100)
    creditLimit: float | None = Field(default=None, gt=0, le=1e12)
    earlyWithdrawal: Early | None = None


class TransferIn(InModel):
    """Move money between two own accounts: two linked operations, neither income nor expense. requestId makes a
    repeated submit return the first transfer instead of creating a duplicate."""
    fromAccountId: str
    toAccountId: str
    amount: float = Field(gt=0, le=1e12)  # in the source account currency
    toAmount: float | None = Field(default=None, gt=0, le=1e12)  # in the target currency when currencies differ
    date: IsoDate
    note: str | None = Field(default=None, max_length=200)
    requestId: str = Field(min_length=8, max_length=40)
    goalId: str | None = Field(default=None, max_length=20)  # this move is money put towards the goal


class TransferCandidate(BaseModel):
    outId: str
    inIds: list[str]


class LinkIn(InModel):
    outId: str
    inId: str


class TransferPairIn(InModel):
    """Name the account on the other side of an operation that is a move between own accounts."""
    transactionId: str
    accountId: str  # the other account: where the money went to, or where it came from
    amount: float | None = Field(default=None, gt=0, le=1e12)  # on that account, when the currencies differ
    createMissing: bool = False  # record that side by hand when the account has no matching operation


class CheckpointIn(InModel):
    balance: float = Field(ge=-1e12, le=1e12)
    asOf: IsoDate
    source: Literal["manual", "statement"] = "manual"


class CheckpointOut(BaseModel):
    id: str
    accountId: str
    balance: int | float
    asOf: str
    source: Literal["manual", "statement"]


class CategoryOut(BaseModel):
    id: str
    name: str
    color: str
    custom: bool = False  # created by this user: it can be deleted
    hidden: bool = False  # not offered when choosing a category; operations keep it
    system: bool = False  # the app fills it itself: it cannot be hidden
    builtinName: str | None = None  # the usual name of a built-in category the user renamed
    used: int = 0  # operations, rules and payments of this user that name it
    essential: bool = False  # necessary for the spending strategies ("hard saving" still pays for it), SoT-015
    essentialDefault: bool = False  # the value before the user switched it


class CategoryIn(InModel):
    name: str = Field(min_length=1, max_length=80)


class CategoryOrderIn(InModel):
    ids: list[str] = Field(max_length=200)


class CategoryPatch(InModel):
    name: str | None = Field(default=None, max_length=80)  # null: the usual name of a built-in category
    hidden: bool | None = None
    essential: bool | None = None  # null: back to the default


class CategoryHintOut(BaseModel):
    categoryId: str
    share: float | None  # of the people who marked this merchant, rounded to 10 %; None for the catalogue
    basis: Literal["people", "catalog"] = "people"  # catalog: a well-known merchant, people have not decided yet


class TransactionOut(BaseModel):
    id: str
    date: str
    amount: int | float  # in `currency`, the currency of the operation
    currency: str
    merchant: str
    categoryId: str
    accountId: str | None = None  # null = an operation without an account (its account was deleted)
    needsReview: bool
    # why it is in the review queue: no rule or word fits (unknown), or several categories fit (ambiguous)
    reviewReason: Literal["unknown", "ambiguous"] | None = None
    reviewCandidates: list[str] = []  # ambiguous: the categories that fit, the suggested one first
    internal: bool = False
    # effective operation type: the user's decision if any, otherwise derived from the import
    kind: TxKind = "expense"
    kindSource: Literal["user", "auto"] = "auto"
    source: Literal["import", "manual"] = "import"
    note: str | None = None
    voided: bool = False
    unplanned: bool = False  # a one-off expense: not a habit
    transferGroup: str | None = None
    counterAccountId: str | None = None  # the account on the other side of the transfer, when it is known
    obligationId: str | None = None  # the payment this operation is linked to by a mask
    obligationName: str | None = None
    goalId: str | None = None  # the goal this move between own accounts was put towards
    goalName: str | None = None
    # imported values when the user corrected them (null = no correction)
    original: dict | None = None
    # review queue only: what most people choose for this merchant (services/merchant_hints.py). A suggestion:
    # categoryId above and every total stay as they are until the person accepts it
    hint: CategoryHintOut | None = None


class TxHintIn(InModel):
    accept: bool  # true: take the hinted category; false: «Не то», hide the hint for this merchant


class TransactionEditOut(BaseModel):
    action: str
    before: dict | None = None
    after: dict | None = None
    at: str


class TransactionIn(InModel):
    """A manual operation. amount is signed: negative = money out of the account, positive = money in."""
    accountId: str
    date: IsoDate
    amount: float = Field(ge=-1e12, le=1e12)
    merchant: str = Field(min_length=1, max_length=200)
    category: str | None = None
    kind: TxKind | None = None
    note: str | None = Field(default=None, max_length=200)
    unplanned: bool = False


class TxKindIn(InModel):
    """null removes the user's decision and returns to the imported classification."""
    kind: TxKind | None
    saveRule: bool = False


class RecategorizeIn(InModel):
    """Imported operations accept only `category`; manual ones accept every field."""
    category: str | None = None
    accountId: str | None = None
    date: IsoDate | None = None
    amount: float | None = Field(default=None, ge=-1e12, le=1e12)
    merchant: str | None = Field(default=None, min_length=1, max_length=200)
    note: str | None = Field(default=None, max_length=200)
    unplanned: bool | None = None


class BulkCategorizeIn(InModel):
    merchant: str
    category: str


class MerchantRuleOut(BaseModel):
    id: str
    merchant: str
    categoryId: str
    kind: str | None = None


class PeriodOut(BaseModel):
    from_: str = Field(serialization_alias="from")
    to: str

    model_config = {"populate_by_name": True}


class RateOut(BaseModel):
    currency: str
    rate: float  # tenge per 1 unit
    rateDate: str  # NBK publication date
    fetchedAt: str | None = None
    source: str  # nbk | demo-seed
    stale: bool


class RatesOut(BaseModel):
    base: Literal["KZT"] = "KZT"
    source: str = "Национальный банк РК, официальный курс (nationalbank.kz)"
    rates: list[RateOut]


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
    items: list[CertificateItemIn] = Field(min_length=1, max_length=50)


class CertificateDoneOut(BaseModel):
    updated: int
    created: int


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


class MoveOperationsIn(InModel):
    targetAccountId: str


class AttachOperationsIn(InModel):
    """Attach operations without an account to one of the user's accounts: the listed ones, or all when omitted."""
    accountId: str
    ids: list[str] | None = Field(default=None, max_length=5000)


class AttachOperationsOut(BaseModel):
    attached: int


class AccountUsageOut(BaseModel):
    """What hangs on an account: shown before it is deleted, so the person knows what each choice touches."""
    operations: int
    transferLegs: int  # operations that are one side of a move between own accounts
    imports: int
    plannedPayments: int  # planned payments that pay from this account
    shares: int  # observers who can read it
    checkpoints: int
    goalMoves: int  # operations put towards a goal


class AccountDeleteOut(BaseModel):
    operations: int  # how many operations the choice touched
    mode: Literal["none", "detach", "move", "delete"]
    dissolvedTransfers: int = 0  # moves whose two sides ended on one account: they are plain history now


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


# ---- dashboard / forecast
class TopCategory(BaseModel):
    categoryId: str
    amount: int | float
    prev: int | float


class DashboardSummaryOut(BaseModel):
    month: str
    income: int | float
    expense: int | float
    net: int | float
    prevExpense: int | float
    prevIncome: int | float = 0
    debtExtra: int | float = 0  # early loan repayments of the month: not in expense (services/loans, SoT-014)
    topCategories: list[TopCategory]


class Driver(BaseModel):
    label: str
    delta: int | float


class MonthEndForecastOut(BaseModel):
    as_of: str
    model_version: str
    month: str
    spentSoFar: int | float
    median: int | float
    low: int | float
    high: int | float
    prevMonth: int | float
    pacePerDay: int | float
    drivers: list[Driver]
    # "stated": everyday spending from the user's daily needs, no band (low == high); "history": from operations
    basis: Literal["history", "stated"] = "history"
    creditSoFar: int | float = 0  # of spentSoFar: loan and instalment payments, early repayments included
    prevCredit: int | float = 0  # the same in prevMonth


class BalancePointOut(BaseModel):
    date: str
    p10: int | float
    p25: int | float
    p50: int | float
    p75: int | float
    p90: int | float


class RiskDay(BaseModel):
    date: str
    reason: str
    pBelowZero: float


class PaymentOut(BaseModel):
    date: str
    name: str
    amount: int | float
    confirmed: bool = True  # false: found in the statements and not confirmed yet, the forecast still counts it


class ForecastQualityOut(BaseModel):
    """How well the method of the everyday spending did on the backtest (ADR-0008), not on this user's data."""
    method: str
    version: str
    source: str  # synthetic-backtest: held-out synthetic lives with known truth
    origins: int
    baseline: str | None = None
    baselineWape30: float  # error of the 30-day spending sum of the old method, share of what was spent
    wape30: float  # the same for this method
    intervalCoverage: dict[str, float]  # horizon in days -> share of cases the 80% band of the balance held the truth


class PaceOutcomeOut(BaseModel):
    """What one pace of everyday spending leads to in the horizon (services/plan_summary.py)."""
    daily: int
    firstNegative: str | None = None  # the first day the median balance is below zero
    shortfall: int = 0  # the deepest median below zero from that day until it is back at zero (or the horizon's end)
    recovers: bool = True  # the median is back at zero or above later in the horizon
    minBalance: int
    minDate: str
    nextIncome: str | None = None
    cause: list[PaymentOut] = []  # the largest payments between the last income and that day
    pShortfall: float


class SummaryFixesOut(BaseModel):
    dailyCap: int | None = None  # everyday spending a day that keeps the median at zero or above; None: the pace is not the cause
    setAside: int = 0  # tenge to keep aside so that the median never goes below zero in the horizon
    paymentsExceed: bool = False  # even with no everyday spending the payments are more than the money and the income


class PlanSummaryOut(BaseModel):
    basis: Literal["stated", "history"]
    plan: PaceOutcomeOut  # the pace `days` is drawn at
    fact: PaceOutcomeOut | None = None  # the pace of the last months, when the forecast leads with stated needs
    focus: Literal["plan", "fact"]  # the pace the summary speaks of first: the one that goes below zero earlier
    fixes: SummaryFixesOut | None = None
    runwayMonths: float | None = None
    dti: float | None = None


class MacroUseOut(BaseModel):
    """Which official facts the forecast's spending level took (services/macro_feed.py) and why one was left out."""
    enabled: bool
    cpiUsed: bool
    fxUsed: bool
    cpiMonth: str | None = None
    cpiPublished: str | None = None
    cpi: float | None = None  # headline inflation, % to a year ago
    fxDate: str | None = None
    fx: float | None = None  # tenge per dollar
    indexRate: float | None = None  # annual % the plan's payments and incomes were indexed by (the user's switch)
    reasons: list[str] = []


class BalanceForecastOut(BaseModel):
    as_of: str
    model_version: str
    days: list[BalancePointOut]
    riskDays: list[RiskDay]
    payments: list[PaymentOut]
    spendBasis: Literal["stated", "history"] = "history"  # what the everyday spending of `days` comes from
    dailySpend: int | float = 0
    history: list[BalancePointOut] | None = None  # the same forecast at the pace of the last months, next to `stated`
    historyDaily: int | float | None = None
    uncoveredMonthly: int | float = 0  # loan and housing payments seen in the statement, not entered as obligations
    quality: ForecastQualityOut | None = None  # only for spending from history with calibrated bands, not a short one
    historyDays: int = 0  # days of operations the everyday spending is taken from
    shortHistory: bool = False  # spending from history shorter than 30 days: a rough forecast, bands hold less often
    historyRiskDays: list[RiskDay] | None = None  # risk days at the pace of the last months
    summary: PlanSummaryOut | None = None
    macro: MacroUseOut | None = None


class InsightOut(BaseModel):
    id: str
    status: Status
    title: str
    why: str
    action: str
    to: str


# ---- obligations / income
RuleKind = Literal["per_day", "percent_income", "percent_of", "fixed_plus", "formula"]


class RuleInfoOut(BaseModel):
    """How the amount is computed and what it is this month and the next ones (null = not computed, never 0)."""
    kind: RuleKind
    params: dict
    expression: str
    validFrom: str
    amountThisMonth: int | float | None
    explanation: str
    estimate: bool
    overridden: bool = False
    missing: str | None = None
    amountsByMonth: dict[str, int | float | None] = {}


class RuleIn(InModel):
    kind: RuleKind
    params: dict = {}
    expression: str | None = Field(default=None, max_length=300)


class RulePreviewIn(RuleIn):
    month: Month | None = None


class RulePreviewOut(BaseModel):
    amount: int | float | None = None
    explanation: str | None = None
    estimate: bool = False
    missing: str | None = None
    expression: str | None = None
    error: str | None = None
    errorPos: int | None = None


class OverrideIn(InModel):
    """null removes the override (the rule applies again)."""
    amount: float | None = Field(default=None, ge=0, le=1e12)


class RuleVariableOut(BaseModel):
    name: str
    description: str


class MatchRuleIn(InModel):
    """A mask: text searched anywhere in the description, case-insensitive; * stands for any text."""
    pattern: str = Field(min_length=1, max_length=200)


class MatchRuleOut(BaseModel):
    id: str
    pattern: str
    operations: int = 0  # operations linked by this mask now


class MatchPreviewIn(MatchRuleIn):
    obligationId: str | None = None  # the payment being edited: its own links are not reported as taken


class MatchPreviewItem(BaseModel):
    transactionId: str
    date: str
    amount: int | float
    currency: str
    merchant: str
    linkedTo: str | None = None  # name of another payment this operation is linked to
    linked: bool = False  # linked to the payment being edited


class MatchPreviewOut(BaseModel):
    error: str | None = None
    total: int = 0
    skipped: int = 0  # the text fits, but it is an income, an own transfer, a cancelled or a planned-item operation
    items: list[MatchPreviewItem] = []  # the newest ones


class LinkCandidatesOut(BaseModel):
    total: int
    items: list[MatchPreviewItem] = []


class SavingsMaskIn(InModel):
    pattern: str = Field(min_length=1, max_length=200)


class SavingsMaskOut(BaseModel):
    id: str
    pattern: str
    operations: int  # outgoing operations counted as spending that the mask fits


class PaymentHistoryItemOut(BaseModel):
    obligationId: str
    name: str
    date: str  # the due date
    amount: int | float
    paid: int | float  # by linked operations
    left: int | float
    # unknown: no operations of that month are loaded, so nothing can be said
    status: Literal["paid", "marked", "partial", "unpaid", "unknown", "upcoming"]


class PaymentHistoryMonthOut(BaseModel):
    month: str
    coveredDays: int  # days of the month the loaded data speaks about
    items: list[PaymentHistoryItemOut] = []


class PickPaymentIn(InModel):
    transactionId: str = Field(max_length=20)


class ObligationPaymentOut(BaseModel):
    transactionId: str
    date: str
    amount: int | float
    currency: str
    merchant: str
    month: str  # the due month it pays
    pattern: str | None = None
    rejected: bool = False
    manual: bool = False  # picked by the user, not linked by a mask


class ObligationAmountOut(BaseModel):
    from_: str = Field(serialization_alias="from", validation_alias="from")
    amount: int | float


class ObligationAmountIn(InModel):
    amount: float = Field(gt=0, le=1e12)


MAX_SUB_ITEMS = 20


class SubItemIn(InModel):
    name: str = Field(min_length=1, max_length=120)
    amount: float = Field(gt=0, le=1e12)


# savings: a monthly top-up of the user's own savings account (a housing savings deposit), not a debt
ObligationKind = Literal["credit", "installment", "rent", "subscription", "utility", "tax", "education", "savings",
                         "alimony", "private"]  # private: a debt to a person without a schedule, paid by choice


class SubcategoryOut(BaseModel):
    name: str
    amount: int | float


# 12 multipliers of an amount by calendar month, January first
Season = Annotated[list[Annotated[float, Field(ge=0, le=5)]], Field(min_length=12, max_length=12)]


class ObligationOut(BaseModel):
    id: str
    name: str
    kind: ObligationKind
    amount: int | float
    dayOfMonth: int
    payUntil: int | None = None
    endsAt: str | None = None
    startsAt: str | None = None
    baseAmount: int | float = 0  # applies before the first change of `amountHistory`
    amountHistory: list["ObligationAmountOut"] = []  # changes of the entered amount, oldest first
    confirmed: bool
    rejected: bool = False
    detected: bool = False  # found in a statement (a proposal to confirm); false = the user entered it
    categoryId: str | None = None
    debtLeft: int | float | None = None  # the debt as typed on `debtLeftOn`; the debt left now is GET /loans
    debtLeftOn: str | None = None
    principal: int | float | None = None  # loans: the amount borrowed
    interestRate: float | None = None  # % a year, typed by the user; used by the debt payoff plan
    lateFee: int | float | None = None  # loans: fixed fine for a missed payment; None = not stated
    lateRateDay: float | None = None  # loans: penalty, % of the payment per day overdue; None = not stated
    limitLevel: int | None = None  # the user's own place when the money does not cover all; None = by its kind
    subItems: list[SubcategoryOut] | None = None  # utilities: the parts the amount is the sum of
    currency: Currency = "KZT"  # the currency of amount, baseAmount, amountHistory and debtLeft
    rate: float = 1  # tenge per unit of that currency today; rule and paid/left-by-month figures are already in tenge
    rule: RuleInfoOut | None = None
    matchRules: list[MatchRuleOut] = []
    linkedOperations: int = 0
    # months with linked operations: what is paid (tenge) and what is left (0 = paid)
    markedPaid: list[str] = []  # months the user marked as paid by hand
    paidByMonth: dict[str, int | float] = {}
    leftByMonth: dict[str, int | float] = {}
    accountId: str | None = None  # savings: the own account it tops up; top-ups of that account pay the month
    amountEstimated: bool = False  # guessed from irregular top-ups: «уточните сумму»
    stepAmount: int | float = 0  # the amount of this month without the season: what an edit form changes
    season: list[float] | None = None
    # an item with a season or an end: the amount of each of 24 months from this one; a missing month pays nothing
    monthly: dict[str, int | float] | None = None


class ObligationIn(InModel):
    name: str = Field(min_length=1, max_length=200)
    kind: ObligationKind
    amount: float = Field(gt=0, le=1e12)
    dayOfMonth: int = Field(ge=1, le=31)
    payUntil: int | None = Field(default=None, ge=1, le=31)
    endsAt: Month | None = None
    startsAt: Month | None = None
    category: str | None = None
    debtLeft: float | None = Field(default=None, ge=0, le=1e12)
    debtLeftOn: IsoDate | None = None  # the day the debt was true; today when not sent
    principal: float | None = Field(default=None, gt=0, le=1e12)  # loans: the amount borrowed
    interestRate: float | None = Field(default=None, ge=0, le=300)
    lateFee: float | None = Field(default=None, ge=0, le=1e12)  # loans: fixed fine for a missed payment
    lateRateDay: float | None = Field(default=None, ge=0, le=100)  # loans: penalty, % of the payment per day overdue
    subItems: list[SubItemIn] | None = Field(default=None, max_length=MAX_SUB_ITEMS)  # utilities: amount = their sum
    currency: Currency = "KZT"
    season: Season | None = None
    limitLevel: int | None = Field(default=None, ge=1, le=5)


class ObligationPatch(InModel):
    """Edit a regular payment and/or decide on it. endsAt: null clears the end month."""
    name: str | None = Field(default=None, min_length=1, max_length=200)
    kind: ObligationKind | None = None
    amount: float | None = Field(default=None, gt=0, le=1e12)
    dayOfMonth: int | None = Field(default=None, ge=1, le=31)
    payUntil: int | None = Field(default=None, ge=1, le=31)
    endsAt: Month | None = None
    startsAt: Month | None = None
    category: str | None = None
    debtLeft: float | None = Field(default=None, ge=0, le=1e12)
    debtLeftOn: IsoDate | None = None  # the day the debt was true; a changed debt without it is true today
    principal: float | None = Field(default=None, gt=0, le=1e12)
    interestRate: float | None = Field(default=None, ge=0, le=300)
    lateFee: float | None = Field(default=None, ge=0, le=1e12)
    lateRateDay: float | None = Field(default=None, ge=0, le=100)
    subItems: list[SubItemIn] | None = Field(default=None, max_length=MAX_SUB_ITEMS)  # [] or null drops the breakdown
    currency: Currency | None = None
    season: Season | None = None
    limitLevel: int | None = Field(default=None, ge=1, le=5)
    confirmed: bool | None = None
    rejected: bool | None = None


PlannedStatus = Literal["planned", "partial", "paid", "cancelled"]
DATE = r"^\d{4}-\d{2}-\d{2}$"


class PlannedPaymentIn(InModel):
    name: str = Field(min_length=1, max_length=200)
    direction: Literal["expense", "income"] = "expense"
    amount: float = Field(gt=0, le=1e12)
    currency: Currency = "KZT"
    dueOn: IsoDate
    dueTo: IsoDate | None = None
    repeat: Literal["once", "yearly"] = "once"
    category: str | None = None
    accountId: str | None = None
    mandatory: bool = True
    movable: bool = False
    reservedAccountId: str | None = None
    reserved: float | None = Field(default=None, gt=0, le=1e12)


class PlannedPaymentPatch(InModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    direction: Literal["expense", "income"] | None = None
    amount: float | None = Field(default=None, gt=0, le=1e12)
    currency: Currency | None = None
    dueOn: IsoDate | None = None
    dueTo: IsoDate | None = None
    repeat: Literal["once", "yearly"] | None = None
    category: str | None = None
    accountId: str | None = None
    mandatory: bool | None = None
    movable: bool | None = None
    cancelled: bool | None = None
    reservedAccountId: str | None = None
    reserved: float | None = Field(default=None, gt=0, le=1e12)


class SettleIn(InModel):
    """Pay a planned item: link an existing operation, or create one manual operation from these fields.
    amount may be less than what is left (partial payment)."""
    transactionId: str | None = None
    amount: float | None = Field(default=None, gt=0, le=1e12)
    accountId: str | None = None
    date: IsoDate | None = None


class SettlementOut(BaseModel):
    transactionId: str
    amount: int | float
    period: str


class PlannedPaymentOut(BaseModel):
    id: str
    name: str
    direction: Literal["expense", "income"]
    amount: int | float
    currency: Currency = "KZT"  # the currency of amount, baseAmount, paid, left and settlements
    rate: float = 1  # tenge per unit of that currency today (a rule amount is already in tenge)
    dueOn: str
    dueTo: str | None = None
    repeat: Literal["once", "yearly"]
    categoryId: str | None = None
    accountId: str | None = None
    mandatory: bool
    movable: bool
    status: PlannedStatus
    paid: int | float
    left: int | float
    settlements: list[SettlementOut] = []
    baseAmount: int | float | None = None  # the entered amount when a rule computes `amount`
    rule: RuleInfoOut | None = None
    reservedAccountId: str | None = None  # the account that holds money set aside for this payment
    reserved: int | float | None = None  # what is set aside in tenge: the typed part, or the whole payment left


class ConfirmIn(InModel):
    """confirmed=true accepts a detected item; rejected=true marks it as not real (it then leaves the plan)."""
    confirmed: bool | None = None
    rejected: bool | None = None


class CalendarMonth(BaseModel):
    month: str
    credit: int | float
    installment: int | float
    regular: int | float


class ObligationsCalendarOut(BaseModel):
    months: list[CalendarMonth]
    income: int | float


class DtiPointOut(BaseModel):
    """Debt payments of a month over income of the month. dti is null when the month has no usable income
    (none, or far below the confirmed expected income): no percentage is shown instead of dividing by almost 0."""
    month: str
    dti: float | None
    debt: int | float = 0
    extra: int | float = 0  # early loan repayments of the month: not in `debt` (services/loans, SoT-014)
    income: int | float = 0
    expectedIncome: int | float | None = None
    incomeSource: Literal["operations"] = "operations"
    status: Literal["ok", "no_income", "incomplete_income", "check"] = "ok"
    payments: int = 0
    level: Literal["ok", "warn", "risk"] | None = None  # services/dti.level of `dti`; null without a ratio
    okBelow: float = 0.30  # the thresholds of `level` (services/dti), for the chart and the simulation
    riskFrom: float = 0.50


class TxTotalsOut(BaseModel):
    """Income, spending and own moves of the operations a list shows, in tenge (services/analytics.totals)."""
    income: int | float = 0
    expense: int | float = 0
    own: int | float = 0
    unconverted: int = 0  # operations in a currency without any rate: not in the sums
    debtExtra: int | float = 0  # early loan repayments: not in expense (SoT-014)


class LoanPaymentOut(BaseModel):
    transactionId: str
    date: str
    merchant: str
    month: str  # the loan month it belongs to
    paid: int | float  # tenge
    planned: int | float  # of it: the planned payment
    extra: int | float  # of it: early repayment


class LoanScheduleRow(BaseModel):
    """One planned payment of the repayment schedule (an estimate: the bank's own schedule is not known)."""
    n: int
    month: str
    date: str
    payment: int | float
    interest: int | float
    principal: int | float
    left: int | float  # the debt after this payment


class LoanNext(BaseModel):
    date: str
    amount: int | float
    overdue: bool = False  # the due day has passed and no payment of the month is linked


class LoanOut(BaseModel):
    """A loan or an instalment (services/loans): every figure in tenge, computed by the server."""
    id: str
    name: str
    kind: Literal["credit", "installment"]
    confirmed: bool
    payment: int | float  # the planned payment of the current month
    dayOfMonth: int
    principal: int | float | None = None
    interestRate: float | None = None
    debtTyped: int | float | None = None  # the checkpoint
    debtTypedOn: str | None = None
    debtLeft: int | float | None = None  # now; None without a checkpoint
    debtEstimated: bool = False  # interest estimated from the rate
    certificateOn: str | None = None  # the day of the bank's debt certificate the loan was checked against
    overdue: int | float | None = None  # overdue debt on that day in tenge; 0 = none, None = not known
    plannedPaid: int | float = 0  # since the checkpoint
    extraPaid: int | float = 0  # since the checkpoint
    interest: int | float = 0  # estimated interest since the checkpoint
    extraThisMonth: int | float = 0
    extraTotal: int | float = 0  # all linked history
    endsAt: str | None = None
    closesAt: str | None = None  # projected month of the last planned payment at the current debt
    next: LoanNext | None = None
    schedule: list[LoanScheduleRow] = []  # empty without a debt, or when the payment does not cover the interest
    scheduleInterest: int | float | None = None  # interest still to pay by the schedule
    lateFee: int | float | None = None  # None = not stated
    lateRateDay: float | None = None  # None = not stated
    lateExample: int | float | None = None  # what 10 days of delay cost by the two numbers above; None when neither is stated
    payments: list[LoanPaymentOut] = []  # newest first, at most 24


class UnassignedLoanPaymentOut(BaseModel):
    transactionId: str
    date: str
    merchant: str
    amount: int | float  # tenge
    loans: list[str]  # ids of the loans whose masks it fits


class LoanPrepayIn(InModel):
    amount: float = Field(gt=0, le=1e12)
    afterPayments: int = Field(default=0, ge=0, le=600)  # the repayment comes after this many more planned payments
    mode: Literal["term", "payment"] = "term"


class LoanPrepayOut(BaseModel):
    debtAtRepayment: int | float
    paid: int | float
    paymentBefore: int | float
    paymentAfter: int | float
    monthsBefore: int | None  # None: the payment does not cover the interest
    monthsAfter: int | None
    interestBefore: int | float
    interestAfter: int | float
    interestSaved: int | float


class LoansOut(BaseModel):
    items: list[LoanOut]
    debtLeft: int | float | None = None  # sum of the known debts
    known: int = 0  # loans with a known debt
    extraThisMonth: int | float = 0
    unassigned: list[UnassignedLoanPaymentOut] = []


class DtiPaymentOut(BaseModel):
    id: str
    date: str
    merchant: str
    amount: int | float


class IncomeReceiptOut(BaseModel):
    """An income operation the user linked to a payout."""
    transactionId: str
    date: str
    amount: int | float
    currency: str
    merchant: str
    period: str  # the payout date it answers


IncomeKind = Literal["salary", "family_help", "rental", "alimony", "other"]


class IncomeSourceOut(BaseModel):
    id: str
    name: str
    amount: int | float
    dayOfMonth: int
    dayFrom: int | None = None
    confirmed: bool
    rejected: bool = False
    detected: bool = False  # found in a statement (a proposal to confirm); false = the user entered it
    amountMin: int | float | None = None
    amountMax: int | float | None = None
    kind: IncomeKind = "salary"
    currency: Currency = "KZT"  # the currency of amount, amountMin and amountMax
    rate: float = 1  # tenge per unit of that currency today
    receipts: list[IncomeReceiptOut] = []  # linked operations, the newest first
    startsAt: str | None = None
    endsAt: str | None = None  # the month of the last payout
    season: list[float] | None = None
    monthly: dict[str, int | float] | None = None  # as ObligationOut.monthly


class PickReceiptIn(InModel):
    transactionId: str = Field(max_length=20)
    period: IsoDate | None = None  # the payout date; empty = the one closest to the operation


class LateAnswerIn(InModel):
    """What the user says about a payout that did not come: it is delayed until a date, or this income is over."""
    period: IsoDate  # the payout date the question is about
    answer: Literal["delayed", "ended"]
    until: IsoDate | None = None


class IncomeSourceIn(InModel):
    name: str = Field(min_length=1, max_length=200)
    amount: float = Field(gt=0, le=1e12)
    dayOfMonth: int = Field(ge=1, le=31)
    dayFrom: int | None = Field(default=None, ge=1, le=31)  # arrives from this day to `dayOfMonth`
    amountMin: float | None = Field(default=None, gt=0, le=1e12)
    amountMax: float | None = Field(default=None, gt=0, le=1e12)
    kind: IncomeKind = "salary"
    currency: Currency = "KZT"
    startsAt: Month | None = None
    endsAt: Month | None = None
    season: Season | None = None


class IncomeSourcePatch(InModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    amount: float | None = Field(default=None, gt=0, le=1e12)
    dayOfMonth: int | None = Field(default=None, ge=1, le=31)
    dayFrom: int | None = Field(default=None, ge=1, le=31)
    amountMin: float | None = Field(default=None, gt=0, le=1e12)
    amountMax: float | None = Field(default=None, gt=0, le=1e12)
    kind: IncomeKind | None = None
    currency: Currency | None = None
    startsAt: Month | None = None
    endsAt: Month | None = None
    season: Season | None = None
    confirmed: bool | None = None
    rejected: bool | None = None


# ---- assets and capital
AssetKind = Literal["property", "vehicle", "other"]


class AssetIn(InModel):
    kind: AssetKind
    name: str = Field(min_length=1, max_length=200)
    value: float = Field(gt=0, le=MAX_MONEY)
    valuedOn: IsoDate
    producesIncome: bool = False
    monthlyIncome: float | None = Field(default=None, gt=0, le=MAX_MONEY)
    encumbered: bool = False
    debt: float | None = Field(default=None, ge=0, le=MAX_MONEY)


class AssetPatch(InModel):
    """monthlyIncome and debt: null clears them."""
    kind: AssetKind | None = None
    name: str | None = Field(default=None, min_length=1, max_length=200)
    value: float | None = Field(default=None, gt=0, le=MAX_MONEY)
    valuedOn: IsoDate | None = None
    producesIncome: bool | None = None
    monthlyIncome: float | None = Field(default=None, gt=0, le=MAX_MONEY)
    encumbered: bool | None = None
    debt: float | None = Field(default=None, ge=0, le=MAX_MONEY)


class AssetOut(BaseModel):
    id: str
    kind: AssetKind
    name: str
    value: int | float
    valuedOn: str
    producesIncome: bool
    monthlyIncome: int | float | None = None
    encumbered: bool
    debt: int | float | None = None
    equity: int | float  # value minus the lien


class CapitalOut(BaseModel):
    asOf: str
    accounts: int | float | None  # all confirmed accounts with a known balance, in tenge, frozen money included
    assets: int | float  # valuation of everything owned
    liens: int | float  # what is left to pay on pledged assets
    total: int | float | None  # accounts + assets - liens; None while no account balance is known


# ---- resilience / scenarios
class ResilienceComponentOut(BaseModel):
    key: str
    name: str
    status: Status
    value: str
    explain: str
    action: str


class ResilienceOut(BaseModel):
    as_of: str
    model_version: str
    score: int
    pShortfall: float
    runwayMonths: float
    components: list[ResilienceComponentOut]


class ResilienceHistoryPoint(BaseModel):
    month: str
    score: int


class Shock(InModel):
    type: Literal["fx", "inflation", "income", "jobloss"]
    value: float = Field(ge=0, le=100)


class ReferenceNumberOut(BaseModel):
    """A published number shown beside a scenario: what it is, the period, where it comes from (never an input)."""
    label: str
    value: str
    period: str
    source: str
    url: str
    old: bool = False
    note: str


class ScenarioPresetOut(BaseModel):
    id: str
    name: str
    description: str
    shocks: list[Shock]
    reference: list[ReferenceNumberOut] = []  # published numbers beside the scenario (labour market for loss of work)


class ScenarioRunIn(InModel):
    shocks: list[Shock] = Field(max_length=8)
    days: Literal[30, 60, 90] = 90


class Delta(BaseModel):
    label: str
    base: str
    scenario: str
    status: Status


class ScenarioResultOut(BaseModel):
    as_of: str
    model_version: str
    base: list[BalancePointOut]
    scenario: list[BalancePointOut]
    deltas: list[Delta]


class SavedScenarioIn(InModel):
    name: str = Field(min_length=1, max_length=200)
    shocks: list[Shock]


class SavedScenarioOut(BaseModel):
    id: str
    name: str
    shocks: list[Shock]
    createdAt: str


# ---- macro
class MacroIndicatorOut(BaseModel):
    code: str
    name: str
    value: str
    change: str
    trend: Literal["up", "down", "flat"]
    why: str
    series: list[float]


class Contribution(BaseModel):
    category: str
    categoryId: str
    share: float  # of the priced spending, 0..1
    rate: float  # price growth of the category's group over a year, %
    pp: float  # what it adds to the personal figure, percentage points


class PersonalInflationOut(BaseModel):
    as_of: str
    model_version: str
    personal: float | None
    official: float
    coverage: float
    uncategorizedMinor: int
    contributions: list[Contribution]


class CityPriceOut(BaseModel):
    item: str
    unit: str
    price: int | float
    change: float | None
    asOf: str
    source: str


# ---- goals
class GoalIn(InModel):
    name: str = Field(min_length=1, max_length=200)
    target: float = Field(gt=0, le=MAX_MONEY)
    saved: float = Field(ge=0, le=MAX_MONEY, default=0)
    monthly: float = Field(ge=0, le=MAX_MONEY, default=0)
    deadline: Month
    accountId: str | None = Field(default=None, max_length=20)  # where the money lies: saved = its balance
    why: str | None = Field(default=None, max_length=140)  # «зачем эта цель», personal, empty = not given
    isReserve: bool = False  # «это моя подушка»: the account stays in the calm reserve


class GoalPatch(InModel):
    """Only the fields sent change. `accountId: null` unlinks the goal from its account."""
    name: str | None = Field(default=None, min_length=1, max_length=200)
    target: float | None = Field(default=None, gt=0, le=MAX_MONEY)
    monthly: float | None = Field(default=None, ge=0, le=MAX_MONEY)
    deadline: Month | None = None
    accountId: str | None = Field(default=None, max_length=20)
    why: str | None = Field(default=None, max_length=140)  # null or "" clears it
    isReserve: bool | None = None


class GoalProjectionOut(BaseModel):
    """From services/goals.outlook only (SoT-013): nothing here is computed in the router or on the screen."""
    goalId: str
    etaMonth: str | None  # month the target is reached at the pace; null: the pace is 0, no date is made up
    requiredMonthly: int | float  # a month to reach the target by the deadline, rounded up to 1 000 ₸
    onTrack: bool
    pace: Literal["actual", "planned"] = "planned"  # actual: average of the last full months; planned: monthly plan
    paceMonthly: int | float = 0
    actualMonthly: int | float | None = None  # null: less than one full month of history
    actualMonths: int = 0
    plannedMonthly: int | float = 0
    monthsLeft: int = 0
    left: int | float = 0
    reached: bool = False


class GoalContributionIn(InModel):
    """Money the user has already set aside: no operation is booked and no balance changes."""
    amount: float = Field(gt=0, le=MAX_MONEY)
    date: IsoDate
    note: str | None = Field(default=None, max_length=200)


class TxGoalIn(InModel):
    goalId: str | None = Field(max_length=20)  # null takes the operation out of its goal


class GoalContributionOut(BaseModel):
    id: str
    date: str
    amount: int | float  # tenge counted in the goal now (0 for a cancelled transfer)
    transactionId: str | None = None
    fromAccountId: str | None = None
    toAccountId: str | None = None
    note: str | None = None


class GoalFundOut(BaseModel):
    """The sinking fund side of a goal (services/sinking.py)."""
    due: str  # the payment's date
    status: Literal["saving", "last_month", "overdue", "funded"]
    contribution: int | float  # to put aside this month
    monthsLeft: int


class GoalOut(BaseModel):
    id: str
    name: str
    target: int | float
    saved: int | float
    monthly: int | float
    deadline: str
    projection: GoalProjectionOut
    contributions: list[GoalContributionOut] = []  # newest first
    savedThisMonth: int | float = 0  # by contributions dated in the current month; a linked goal: net inflow to its account
    linked: bool = False  # saved is the balance of the account below, contributions are not added
    accountId: str | None = None
    accountName: str | None = None
    accountKind: str | None = None
    accountCurrency: str | None = None
    accountBalanceAsOf: str | None = None  # date of the balance; null for a linked goal: the balance is unknown
    why: str | None = None  # the user's own words, personal
    plannedId: str | None = None  # a sinking fund of this yearly mandatory payment: target and month follow it
    fund: GoalFundOut | None = None
    isReserve: bool = False


class PathSettingsIn(InModel):
    companionHidden: bool


class PathStationOut(BaseModel):
    id: str
    label: str
    skill: str
    xp: int
    hint: str
    status: str  # done | current | ahead
    doneOn: str | None


class PathAwardOut(BaseModel):
    id: str
    label: str
    xp: int


class PathEventIn(InModel):
    type: Literal["visit"]  # the only thing taken on the client's word


class PathActionOut(BaseModel):
    id: str
    label: str
    xp: int
    done: bool


class PathOut(BaseModel):
    xp: int  # all XP paid so far
    level: int
    levelXp: int  # XP inside the current level
    levelSize: int
    current: str | None  # the first station not passed yet
    today: list[PathActionOut]  # the daily actions and what of them is done
    todayXp: int
    capXp: int
    yesterday: list[PathAwardOut]
    stations: list[PathStationOut]
    companionHidden: bool
    model: str


class PathSyncOut(PathOut):
    new: list[PathAwardOut]  # stations paid by this very request
    newActions: list[PathAwardOut]  # daily actions paid by this very request
    levelUp: bool


# ---- «Проверить идею» (services/decisions, SoT-018)
class DecisionIn(InModel):
    type: Literal["purchase", "once", "monthly", "prepay", "exchange"]
    enabled: bool = True
    name: str = Field(default="", max_length=80)
    amount: float = Field(gt=0, le=MAX_MONEY)  # tenge
    date: IsoDate
    direction: Literal["expense", "income"] = "expense"  # once / monthly
    months: int | None = Field(default=None, ge=1, le=360)  # purchase: instalment months; monthly: how long (None: open)
    loanId: str | None = Field(default=None, pattern=r"^[0-9]{1,15}$")  # prepay
    mode: Literal["term", "payment"] = "term"  # prepay: shorten the loan or lower the payment
    # exchange: `amount` is in dollars, in hand on `date`, exchanged on `until` at `rate` tenge (today's when None)
    until: IsoDate | None = None
    rate: float | None = Field(default=None, gt=0, le=100_000)


class VariantIn(InModel):
    decisions: list[DecisionIn] = Field(default_factory=list, max_length=10)


class CompareIn(InModel):
    until: IsoDate  # the last day of the comparison, 7 to 180 days ahead
    variants: list[VariantIn] = Field(min_length=1, max_length=4)


class IdeaMetricsOut(BaseModel):
    firstNegative: str | None = None
    minBalance: int
    minDate: str
    endBalance: int
    pShortfall: float
    score: int
    runwayMonths: float
    dti: float


class IdeaLoanOut(BaseModel):
    index: int
    loanId: str
    name: str
    paid: float
    leftAt: float
    paymentBefore: float
    paymentAfter: float
    monthsBefore: int | None = None
    monthsAfter: int | None = None
    interestSaved: float


class VariantOut(BaseModel):
    result: IdeaMetricsOut
    points: list[BalancePointOut]
    loans: list[IdeaLoanOut] = []


class CompareOut(BaseModel):
    as_of: str
    until: str
    model_version: str
    variants: list[VariantOut]


# ---- the weekly challenge and its reminders
class ChallengeIn(InModel):
    category: str = Field(min_length=1, max_length=40)
    limit: float = Field(gt=0, le=MAX_MONEY)  # tenge for the seven days


class ChallengeStateOut(BaseModel):
    category: str
    name: str
    limit: float
    spent: float
    usual: float  # the average week of the four before the start
    startsOn: str
    endsOn: str
    daysLeft: int
    finished: bool
    known: bool  # the operations of the whole week have arrived
    saved: float | None = None
    reserveDays: int | None = None  # what the saved money is worth in days of essential expenses


class ChallengeChoiceOut(BaseModel):
    category: str
    name: str
    usual: float
    suggested: float


class ChallengeOut(BaseModel):
    current: ChallengeStateOut | None = None
    choices: list[ChallengeChoiceOut] = []


class PushKeyOut(BaseModel):
    key: str | None = None


class PushSubscriptionIn(InModel):
    endpoint: str = Field(min_length=10, max_length=600)


# ---- the assistant's chips
class AssistantQuestionOut(BaseModel):
    id: str
    text: str


class AssistantOut(BaseModel):
    questions: list[AssistantQuestionOut]
    model: bool  # a local model retells the answers; false: the answers of the code as they are


class AssistantAskIn(InModel):
    question: str = Field(min_length=1, max_length=20)


class AssistantAnswerOut(BaseModel):
    question: str
    answer: str
    source: Literal["model", "template"]
    asOf: str


# ---- proactive savings: the stream of the notification centre and the payday plan
class MessageOut(BaseModel):
    id: str
    kind: Literal["payday_plan", "milestone", "missed", "no_income"]
    level: str
    facts: dict
    status: str
    createdAt: str


class FeedOut(BaseModel):
    enabled: bool
    items: list[MessageOut]
    unread: int


class MessageActionIn(InModel):
    action: Literal["read", "saved", "later", "off", "dismiss"]
    plannedId: int | None = None
    amount: float | None = Field(default=None, gt=0, le=MAX_MONEY)


class NudgesIn(InModel):
    enabled: bool


class PaydayPayoutOut(BaseModel):
    date: str
    amount: float


class PaydayShareOut(BaseModel):
    pct: int
    reason: Literal["history", "stretch", "cut", "default"]
    periods: int


class PaydayHeavyOut(BaseModel):
    plannedId: str
    name: str
    due: str
    total: float
    saved: float
    left: float
    payouts: int
    amount: float
    asked: float
    status: Literal["full", "partial", "none"]


class PaydayGoalOut(BaseModel):
    goalId: str
    name: str
    amount: float


class PaydayVariantOut(BaseModel):
    sharePct: int
    saved: float
    living: float
    perDay: float
    goals: list[PaydayGoalOut]


class PaydayOut(BaseModel):
    status: Literal["ready", "gap", "no_payout", "no_needs", "no_limit", "off"]
    applied: bool = False
    payout: PaydayPayoutOut | None = None
    available: float | None = None
    mandatory: float | None = None
    needs: float | None = None
    cushion: float | None = None
    free: float | None = None
    shortfall: float | None = None
    until: str | None = None
    days: int | None = None
    share: PaydayShareOut | None = None
    heavy: list[PaydayHeavyOut] = []
    variants: dict[str, PaydayVariantOut] = {}


class PaydayLineIn(InModel):
    type: Literal["planned", "goal"]
    id: int
    amount: float = Field(gt=0, le=MAX_MONEY)


class PaydayApplyIn(InModel):
    lines: list[PaydayLineIn] = Field(max_length=50)
    suggested: float = Field(ge=0, le=MAX_MONEY)


class StoryCardOut(BaseModel):
    key: str
    title: str
    value: float | int | None = None
    unit: str | None = None
    text: str
    extra: dict = {}


class MonthStoryOut(BaseModel):
    period: str
    eligible: bool
    reason: str | None = None
    coverage: float = 0
    cards: list[StoryCardOut] = []


class StoryBannerOut(BaseModel):
    period: str | None = None


class StorySeenIn(InModel):
    period: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    completed: bool = False
