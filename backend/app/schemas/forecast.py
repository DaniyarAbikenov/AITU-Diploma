"""The overview and the forecast."""
from typing import Literal

from pydantic import BaseModel

from app.schemas.common import Status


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
    dateFrom: str = ""  # the period the figures cover (prevMonth: the period of the same length before it)
    dateTo: str = ""


class BalancePointOut(BaseModel):
    date: str
    p10: int | float
    p25: int | float
    p50: int | float
    p75: int | float
    p90: int | float


class RiskDay(BaseModel):
    date: str  # the first day of the period
    until: str | None = None  # its last day; the same as `date` for a single day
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
    """What one pace of everyday spending leads to in the horizon (domain/plan_summary.py)."""
    daily: int
    firstNegative: str | None = None  # the first day the median balance is below zero
    shortfall: int = 0  # the deepest median below zero from that day until it is back at zero (or the horizon's end)
    recovers: bool = True  # the median is back at zero or above later in the horizon
    minBalance: int
    minDate: str
    nextIncome: str | None = None
    cause: list[PaymentOut] = []  # the largest payments between the last income and that day
    pShortfall: float | None = None  # None under 90 days of history (ADR-0003)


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
    # ADR-0003: false under needDays of history. Then every percentile of `days` and `history` is the median, there are no
    # risk days and no chances: only the line and the first day below zero
    probabilistic: bool = True
    needDays: int = 90
    summary: PlanSummaryOut | None = None
    macro: MacroUseOut | None = None


class InsightOut(BaseModel):
    id: str
    status: Status
    title: str
    why: str
    action: str
    to: str
