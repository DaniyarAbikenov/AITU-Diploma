"""Accounts, balances on a date, rates."""
from typing import Literal

from pydantic import BaseModel, Field

from app.core.inputs import IsoDate
from app.schemas.common import Currency, InModel

AccountKind = Literal["current", "savings", "deposit", "cash"]


Early = Literal["yes", "no", "lose_interest"]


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
