"""Resilience, scenarios and the comparison of two options."""
from typing import Literal

from pydantic import BaseModel, Field

from app.core.inputs import MAX_MONEY, IsoDate
from app.schemas.common import InModel, Status
from app.schemas.forecast import BalancePointOut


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
    # by real spending; None under 90 days of history (ADR-0003): the score is then built without it
    pShortfall: float | None = None
    pShortfallPlan: float | None = None  # the same by the stated daily needs; None when none are stated
    dailySpend: int | None = None  # everyday spending a day behind pShortfall
    dailyPlan: int | None = None  # the stated needs a day behind pShortfallPlan
    probabilistic: bool = True
    historyDays: int = 0
    needDays: int = 90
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
