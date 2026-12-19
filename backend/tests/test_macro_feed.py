"""Macro in the live forecast: only fresh official facts, off by default, reasons kept (services/macro_feed.py)."""
from datetime import date, timedelta

from app.core.db import SessionLocal
from app.models import FxRateHistory, MacroSeries
from app.services import macro_feed, sysvars

AS_OF = date(2026, 10, 20)


def _seed(db, cpi_month=date(2026, 9, 1), fx_day=AS_OF):
    db.query(MacroSeries).filter(MacroSeries.code.in_(macro_feed.CPI_CODES + ("usdkzt",))).delete()
    db.query(FxRateHistory).filter(FxRateHistory.currency == "USD").delete()
    db.add(MacroSeries(code="cpi", as_of=cpi_month, value=11.0, source="bns"))
    db.add(MacroSeries(code="cpi_food", as_of=cpi_month, value=13.0, source="bns"))
    db.add(FxRateHistory(currency="USD", rate_date=fx_day, rate=500.0))
    db.commit()


def _switch(db, on: int):
    sysvars.put(db, "macro.forecast", on, None, category="other")
    db.commit()


def test_off_by_default_but_reports(client):
    with SessionLocal() as db:
        macro_feed.ensure_variables(db)
        _seed(db)
        macro, used = macro_feed.prepare(db, AS_OF)
        assert macro is None and not used.enabled and used.cpi_used and used.fx_used


def test_on_with_fresh_series(client):
    with SessionLocal() as db:
        _seed(db)
        _switch(db, 1)
        macro, used = macro_feed.prepare(db, AS_OF)
        assert macro is not None and used.cpi == 11.0 and used.fx == 500.0
        assert macro.inflation(AS_OF)["cpi_food"] == 13.0
        _switch(db, 0)


def test_stale_series_are_left_out_with_reason(client):
    with SessionLocal() as db:
        _seed(db, cpi_month=date(2026, 3, 1), fx_day=AS_OF - timedelta(days=30))
        _switch(db, 1)
        macro, used = macro_feed.prepare(db, AS_OF)
        assert macro is None and not used.cpi_used and not used.fx_used and len(used.reasons) == 2
        _switch(db, 0)


def test_unpublished_month_is_not_read(client):
    with SessionLocal() as db:
        _seed(db, cpi_month=date(2026, 10, 1))  # October is published on 5 November
        _, used = macro_feed.prepare(db, AS_OF)
        assert not used.cpi_used


def test_switch_changes_the_forecast_method(client, auth):
    with SessionLocal() as db:
        _seed(db)
        _switch(db, 1)
    on = client.get("/api/v1/forecast/balance", headers=auth).json()
    with SessionLocal() as db:
        _switch(db, 0)
    off = client.get("/api/v1/forecast/balance", headers=auth).json()
    assert on["macro"]["cpiUsed"] and on["macro"]["fxUsed"] and off["macro"] is None
