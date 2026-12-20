"""Subcategories and the survey about spending."""
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import InModel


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
