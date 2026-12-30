"""Obligations, planned payments, loans, the debt load."""
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.core.inputs import IsoDate, Month
from app.schemas.common import Currency, InModel
from app.schemas.rules import MatchRuleOut, RuleInfoOut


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
    minimum: float | None = Field(default=None, ge=0, le=1e12)  # income: what comes for sure (0 = nothing)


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
    minimum: float | None = Field(default=None, ge=0, le=1e12)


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
    minimum: int | float | None = None  # income: the part that comes for sure, in the currency of amount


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
    on: IsoDate | None = None  # the day of the repayment: sets afterPayments itself and asks for the gap check


class LoanCloseIn(InModel):
    on: IsoDate | None = None  # the day the loan was closed; today when not sent


class PrepayGapOut(BaseModel):
    """The forecast's own answer to «will the money last»: the median balance with the repayment, and without it."""
    until: str  # the last day looked at
    firstNegative: str | None  # the day the balance goes below zero with the repayment
    firstNegativeWithout: str | None  # the same without it: a gap that is there anyway
    minBalance: int | float  # the lowest point with the repayment
    minDate: str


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
    gap: PrepayGapOut | None = None  # only when `on` was sent and the forecast could run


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


class ObligationCandidateOut(BaseModel):
    """An expense that repeats weekly or monthly and is not among the payments yet."""
    merchant: str
    currency: Currency
    cadence: Literal["weekly", "monthly"]
    amount: int | float  # one operation
    monthlyAmount: int | float  # a week costs 52/12 of a month's worth
    dayOfMonth: int
    lastOn: str
    periods: int  # periods in a row, 2 or more


class ObligationCandidateDismissIn(InModel):
    merchant: str = Field(min_length=1, max_length=200)
    currency: Currency = "KZT"
