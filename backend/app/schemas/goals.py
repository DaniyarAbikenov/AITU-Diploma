"""Goals and contributions."""
from typing import Literal

from pydantic import BaseModel, Field

from app.core.inputs import MAX_MONEY, IsoDate, Month
from app.schemas.common import InModel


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


class GoalWithdrawalIn(InModel):
    """Money taken out of a goal by the user's word (a hard month, a purchase): no operation is booked."""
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


class GoalPromoOut(BaseModel):
    """A store's promotion for what the goal is about, read off the store's own page (services/promos.py)."""
    id: str
    store: str
    title: str
    text: str
    validTo: str  # YYYY-MM-DD, the last day
    url: str
    pageIs: str
    checkedOn: str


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
    promos: list[GoalPromoOut] = []  # active store promotions for this goal's subject; empty = show nothing


class DreamIn(InModel):
    name: str = Field(min_length=1, max_length=200)
    why: str | None = Field(default=None, max_length=140)


class DreamPatch(InModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    why: str | None = Field(default=None, max_length=140)  # null clears it


class DreamStageIn(InModel):
    goalId: str = Field(max_length=20)


class DreamStageOut(BaseModel):
    goalId: str
    stage: int
    name: str
    target: int | float
    saved: int | float
    deadline: str
    reached: bool
    etaFrom: str | None = Field(description="Month the stage is reached at the pace of the goal (services/goals.outlook); null = no pace, no date.")
    etaTo: str | None = Field(description="The same if the pace falls by 30 %: the far end of the range; null = never at that pace.")


class DreamOut(BaseModel):
    """The dream with its stages in order and the timeline: when each stage is reached at the present pace, as a range."""
    id: str
    name: str
    why: str | None = None  # the person's own words, shown only to them
    stages: list[DreamStageOut]
    etaFrom: str | None = Field(description="When the last stage is reached at the pace; null while a stage has no pace or there is none.")
    etaTo: str | None
    reached: bool
