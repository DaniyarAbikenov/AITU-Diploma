"""Amount rules and the rules that match operations to payments."""
from typing import Literal

from pydantic import BaseModel, Field

from app.core.inputs import Month
from app.schemas.common import InModel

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
