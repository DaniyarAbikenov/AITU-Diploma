"""Prices from people («народные цены»): a person gives the price of an item in their city, with no store.

Rules: one entry per person, city and item (a new one replaces the old); a single entry is seen only by its author;
the shared figure is the median of at least `MIN_PEOPLE` different people and is shown beside the official price,
never mixed into it; an entry far from the official price (a typo) stays the author's own and is left out of the
shared median. The city is matched loosely (`macro._city_key`)."""
from __future__ import annotations

from statistics import median

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import as_of
from app.core.errors import ApiError
from app.models import CityPrice, PeoplePrice, User
from app.schemas import PriceRowOut, PricesOut
from app.services import price_stats
from app.services.macro import _city_key

MIN_PEOPLE = 3
SANE = (0.3, 3.0)  # share of the official price outside which an entry is taken for a typo


def items() -> dict[str, str]:
    """Item -> unit: the items the bureau publishes, so each can be set against an official price."""
    out = {name: unit for wanted in price_stats.SCREEN_RETAIL.values() for _, name, unit in wanted}
    out[price_stats.RENT_ITEM] = price_stats.RENT_UNIT
    return out


def table(db: Session, u: User, city: str) -> PricesOut:
    key = _city_key(city)
    official = {r.item: r for r in db.scalars(select(CityPrice)) if _city_key(r.city) == key
                and r.source == price_stats.SOURCE}
    given = list(db.scalars(select(PeoplePrice).where(PeoplePrice.city_key == key)))
    rows = []
    for item, unit in items().items():
        off = official.get(item)
        mine = next((g.price for g in given if g.item == item and g.user_id == u.id), None)
        same = [g for g in given if g.item == item]
        ok = [g.price for g in same if off is None or SANE[0] * off.price <= g.price <= SANE[1] * off.price]
        rows.append(PriceRowOut(
            item=item, unit=unit, official=round(off.price, 2) if off else None,
            officialAsOf=off.as_of.isoformat() if off else None,
            people=round(median(ok), 2) if len(ok) >= MIN_PEOPLE else None, peopleCount=len(same), mine=mine))
    return PricesOut(city=city, minPeople=MIN_PEOPLE, rows=rows)


def put(db: Session, u: User, city: str, item: str, price: float) -> PricesOut:
    if item not in items():
        raise ApiError(422, "Такого товара нет в списке")
    key = _city_key(city)
    if not key:
        raise ApiError(422, "Укажите город")
    row = db.scalar(select(PeoplePrice).where(PeoplePrice.user_id == u.id, PeoplePrice.city_key == key,
                                              PeoplePrice.item == item))
    if row is None:
        row = PeoplePrice(user_id=u.id, city_key=key, item=item, price=price, entered_on=as_of(u))
        db.add(row)
    else:
        row.price, row.entered_on = price, as_of(u)
    db.commit()
    return table(db, u, city)


def remove(db: Session, u: User, city: str, item: str) -> PricesOut:
    db.execute(delete(PeoplePrice).where(PeoplePrice.user_id == u.id, PeoplePrice.city_key == _city_key(city),
                                         PeoplePrice.item == item))
    db.commit()
    return table(db, u, city)
