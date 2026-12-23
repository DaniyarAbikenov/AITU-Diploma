"""Prices of the city: official, from people, and the person's own."""
from pydantic import BaseModel, Field

from app.schemas.common import InModel


class PriceIn(InModel):
    city: str = Field(min_length=1, max_length=80)
    item: str = Field(min_length=1, max_length=80)
    price: float = Field(gt=0, le=100_000_000)


class PriceRowOut(BaseModel):
    item: str
    unit: str
    official: float | None = Field(description="stat.gov.kz, tenge per unit; null = the bureau has no figure for the city")
    officialAsOf: str | None = None
    people: float | None = Field(description="Median of several different people; null while fewer than `minPeople` gave a price")
    peopleCount: int = Field(description="How many different people gave a price (shown even when it is below the threshold)")
    mine: float | None = Field(description="The person's own entry; visible only to them")


class PricesOut(BaseModel):
    city: str
    minPeople: int
    rows: list[PriceRowOut]
