"""Indexation of plan amounts by official inflation in the forecast (engine/montecarlo.py, task 5.3): off by default,
loans stay nominal, needs a fresh official figure."""
from datetime import date

import numpy as np

from app.core.db import SessionLocal
from app.engine import montecarlo as mc
from app.models import FxRateHistory, MacroSeries
from app.services import macro_feed
from app.services.ledger import Context, Ob
from app.engine.income_model import monthly_payout

AS_OF = date(2026, 10, 20)


def _ctx(pay=0.0, inc=0.0):
    obs = [Ob("Аренда", "rent", 100_000.0, 5, None, {}, "KZT", True, 1), Ob("Кредит", "credit", 50_000.0, 5, None, {}, "KZT", True, 2)]
    return Context(as_of=AS_OF, balance=0, obligations=obs, incomes=[], txs=[], cat_names={}, cat_fx={},
                   payouts=[monthly_payout("Зарплата", 400_000.0, 10, True, False)], index_payments=pay, index_income=inc)


def test_off_is_exactly_the_plan():
    ctx = _ctx()
    assert mc.obligation_flow(ctx, date(2027, 10, 5)) == -150_000.0


def test_rent_grows_loan_stays():
    ctx = _ctx(pay=10.0)
    flow = -mc.obligation_flow(ctx, date(2027, 10, 5))
    year = (1.10) ** ((date(2027, 10, 5) - AS_OF).days / 365)
    assert abs(flow - (100_000 * year + 50_000)) < 1e-6
    assert -mc.obligation_flow(ctx, date(2026, 11, 5)) < 100_000 * 1.01 + 50_000  # a month ahead: about one percent


def test_income_grows_when_switched_on():
    base = mc.draw_income(_ctx(), 400, 4, 1).sum()
    up = mc.draw_income(_ctx(inc=10.0), 400, 4, 1).sum()
    assert up > base * 1.05


def test_switch_needs_a_fresh_official_figure(client, auth):
    with SessionLocal() as db:
        db.query(MacroSeries).filter(MacroSeries.code.in_(macro_feed.CPI_CODES)).delete()
        db.query(FxRateHistory).filter(FxRateHistory.currency == "USD").delete()
        db.commit()
    assert client.patch("/api/v1/me", json={"indexPayments": True, "indexIncome": True}, headers=auth).status_code == 200
    try:
        stale = client.get("/api/v1/forecast/balance", headers=auth).json()
        assert stale["macro"] is None  # no figure: not indexed, and nothing is claimed
        with SessionLocal() as db:
            db.add(MacroSeries(code="cpi", as_of=date(2026, 9, 1), value=10.0, source="bns"))
            db.commit()
        fresh = client.get("/api/v1/forecast/balance", headers=auth).json()
        assert fresh["macro"]["indexRate"] == 10.0
    finally:
        client.patch("/api/v1/me", json={"indexPayments": False, "indexIncome": False}, headers=auth)
