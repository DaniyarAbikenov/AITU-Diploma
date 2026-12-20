"""How dear food is in the user's city against the country's average (stat.gov.kz retail prices).

The level is the geometric mean, over the food items the screen keeps, of the city's price divided by the country's
average price of that item (the bureau's own row «Республика Казахстан»; without it, the median of the cities). It is our estimate from a short basket, not an official cost-of-living index, so it only moves the
one figure that is itself a country-wide norm (the subsistence minimum taken as the needs of a person without history),
only while `limit.city_prices` is on (the default, owner's decision of 2026-12-20), and only within narrow bounds."""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from statistics import median

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CityPrice
from app.services.macro import _city_key
from app.services.price_stats import SCREEN_RETAIL, SOURCE

FOOD = tuple(item for _label, item, _unit in SCREEN_RETAIL["1"])
MIN_ITEMS = 8  # of the food basket: fewer and one odd price would decide the level
LOWEST, HIGHEST = 0.8, 1.3
MAX_AGE_DAYS = 200
NATIONAL = "Республика Казахстан"


@dataclass(frozen=True)
class CityLevel:
    city: str
    level: float  # 1.0 = the country's average
    items: int
    as_of: date


def level(db: Session, city: str | None, today: date) -> CityLevel | None:
    """None: no city, no official prices for it, too few items, or prices older than MAX_AGE_DAYS."""
    if not city:
        return None
    rows = db.scalars(select(CityPrice).where(CityPrice.source == SOURCE, CityPrice.item.in_(FOOD))).all()
    key = _city_key(city)
    mine = {r.item: r for r in rows if _city_key(r.city) == key}
    if len(mine) < MIN_ITEMS:
        return None
    as_of = max(r.as_of for r in mine.values())
    if (today - as_of).days > MAX_AGE_DAYS:
        return None
    ratios = []
    for item, row in mine.items():
        same = [r for r in rows if r.item == item and r.price > 0]
        mid = next((r.price for r in same if r.city == NATIONAL), None) or median(r.price for r in same)
        if row.price > 0:
            ratios.append(math.log(row.price / mid))
    if len(ratios) < MIN_ITEMS:
        return None
    value = math.exp(sum(ratios) / len(ratios))
    return CityLevel(mine[next(iter(mine))].city, min(HIGHEST, max(LOWEST, value)), len(ratios), as_of)
