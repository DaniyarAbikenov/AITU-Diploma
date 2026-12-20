"""Property and capital."""
from typing import Literal

from pydantic import BaseModel, Field

from app.core.inputs import MAX_MONEY, IsoDate
from app.schemas.common import InModel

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
