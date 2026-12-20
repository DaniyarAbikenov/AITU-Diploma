"""City food prices behind the subsistence-minimum needs (services/city_level.py) and the «Откуда это число» page of
the macro factors (explain `forecast_macro`)."""
from datetime import date

import pytest

from app.core.db import SessionLocal
from app.models import CityPrice, FxRateHistory, MacroSeries
from app.services import city_level, macro_feed, sysvars

API = "/api/v1"
TODAY = date(2026, 10, 20)
AS_OF = date(2026, 9, 1)


@pytest.fixture(autouse=True)
def shared_prices_and_series_come_back(client):
    """City prices and macro series are shared by every test of a worker: what this file clears is put back."""
    def rows(db, model):
        return [{c.name: getattr(r, c.name) for c in model.__table__.columns} for r in db.query(model)]

    with SessionLocal() as db:
        before = {m: rows(db, m) for m in (CityPrice, MacroSeries)}
    yield
    with SessionLocal() as db:
        for m, old in before.items():
            db.query(m).delete()
            db.add_all(m(**r) for r in old)
        db.commit()


def _prices(db, factors: dict[str, float], items=len(city_level.FOOD), source="stat.gov.kz", as_of=AS_OF):
    db.query(CityPrice).delete()
    for city, k in factors.items():
        for item in city_level.FOOD[:items]:
            db.add(CityPrice(city=city, item=item, unit="кг", price=1000 * k, change=0.0, no_change=True, as_of=as_of, source=source))
    db.commit()


def test_level_against_the_median_city_without_a_national_row(client):
    with SessionLocal() as db:
        _prices(db, {"Астана": 1.1, "Алматы": 1.0, "Шымкент": 0.9})
        got = city_level.level(db, "астана", TODAY)
        assert got.city == "Астана" and abs(got.level - 1.1) < 1e-9 and got.items == len(city_level.FOOD)
        assert city_level.level(db, "Караганда", TODAY) is None and city_level.level(db, None, TODAY) is None


def test_the_country_average_is_the_base_when_the_bureau_gives_it(client):
    with SessionLocal() as db:
        _prices(db, {"Астана": 1.1, "Алматы": 1.0, city_level.NATIONAL: 1.05})
        assert abs(city_level.level(db, "Астана", TODAY).level - 1.1 / 1.05) < 1e-9
        db.query(CityPrice).delete()
        db.commit()


def test_level_is_bounded_and_needs_enough_fresh_official_items(client):
    with SessionLocal() as db:
        _prices(db, {"Астана": 3.0, "Алматы": 1.0, "Шымкент": 1.0})
        assert city_level.level(db, "Астана", TODAY).level == city_level.HIGHEST
        _prices(db, {"Астана": 1.1, "Алматы": 1.0}, items=city_level.MIN_ITEMS - 1)
        assert city_level.level(db, "Астана", TODAY) is None
        _prices(db, {"Астана": 1.1, "Алматы": 1.0}, as_of=date(2025, 1, 1))
        assert city_level.level(db, "Астана", TODAY) is None
        _prices(db, {"Астана": 1.1, "Алматы": 1.0}, source="demo-seed")
        assert city_level.level(db, "Астана", TODAY) is None
        db.query(CityPrice).delete()
        db.commit()


def test_needs_from_the_minimum_follow_the_city_only_when_switched_on(client, new_user):
    client.patch(f"{API}/me", headers=new_user, json={"city": "Астана"})
    client.post(f"{API}/accounts", headers=new_user, json={"bank": "Kaspi", "name": "Карта", "kind": "current", "balance": 500_000})
    with SessionLocal() as db:
        _prices(db, {"Астана": 1.2, "Алматы": 1.0, "Шымкент": 1.0})

    def limit():
        return client.get(f"{API}/explain/safe_daily", headers=new_user).json()

    off = limit()
    assert any("поправка на город выключена" in n for n in off["notes"])
    with SessionLocal() as db:
        sysvars.put(db, "limit.city_prices", 1, None, category="threshold")
        db.commit()
    try:
        on = limit()

        def needs(r):
            return next(i["amount"] for i in r["inputs"] if i["key"] == "needs")

        assert abs(needs(on) / needs(off) - 1.2) < 0.01
        assert any("умножен" in n for n in on["notes"])
    finally:
        with SessionLocal() as db:
            sysvars.put(db, "limit.city_prices", 0, None, category="threshold")
            db.query(CityPrice).delete()
            db.commit()


def test_forecast_macro_page_lists_the_factors(client, auth):
    with SessionLocal() as db:
        db.query(MacroSeries).filter(MacroSeries.code.in_(macro_feed.CPI_CODES)).delete()
        db.query(FxRateHistory).filter(FxRateHistory.currency == "USD").delete()
        db.add(MacroSeries(code="cpi", as_of=AS_OF, value=10.0, source="bns"))
        db.add(FxRateHistory(currency="USD", rate_date=TODAY, rate=500.0))
        db.commit()
    off = client.get(f"{API}/explain/forecast_macro", headers=auth).json()
    assert off["value"] == 0 and {i["key"] for i in off["inputs"]} == {"cpi", "fx"}
    assert all(i["note"].startswith("не учит") for i in off["inputs"])
    client.patch(f"{API}/me", headers=auth, json={"indexPayments": True})
    try:
        on = client.get(f"{API}/explain/forecast_macro", headers=auth).json()
        assert "index" in {i["key"] for i in on["inputs"]} and on["value"] < 0  # dearer rent leaves less
    finally:
        client.patch(f"{API}/me", headers=auth, json={"indexPayments": False})
