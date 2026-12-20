"""Macro indicators, personal inflation, prices."""
from typing import Literal

from pydantic import BaseModel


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
