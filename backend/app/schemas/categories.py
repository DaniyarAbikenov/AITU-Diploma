"""Categories and merchant rules."""
from pydantic import BaseModel, Field

from app.schemas.common import InModel


class CategoryOut(BaseModel):
    id: str
    name: str
    color: str
    custom: bool = False  # created by this user: it can be deleted
    hidden: bool = False  # not offered when choosing a category; operations keep it
    system: bool = False  # the app fills it itself: it cannot be hidden
    builtinName: str | None = None  # the usual name of a built-in category the user renamed
    used: int = 0  # operations, rules and payments of this user that name it
    essential: bool = False  # necessary for the spending strategies ("hard saving" still pays for it), SoT-015
    essentialDefault: bool = False  # the value before the user switched it


class CategoryIn(InModel):
    name: str = Field(min_length=1, max_length=80)


class CategoryOrderIn(InModel):
    ids: list[str] = Field(max_length=200)


class CategoryPatch(InModel):
    name: str | None = Field(default=None, max_length=80)  # null: the usual name of a built-in category
    hidden: bool | None = None
    essential: bool | None = None  # null: back to the default


class MerchantRuleOut(BaseModel):
    id: str
    merchant: str
    categoryId: str
    kind: str | None = None
