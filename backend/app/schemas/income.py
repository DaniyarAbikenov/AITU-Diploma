"""Income sources and received payouts."""
from typing import Literal

from pydantic import BaseModel, Field

from app.core.inputs import IsoDate, Month
from app.schemas.common import Currency, InModel
from app.schemas.obligations import Season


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
    # a salary due on a day off comes before it: month of the payout -> the day it comes, only where the days differ
    paidOn: dict[str, str] = {}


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
