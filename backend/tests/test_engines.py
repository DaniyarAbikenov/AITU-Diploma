import calendar
from datetime import date, timedelta

import numpy as np
import pytest

from app.domain import forecast as fc
from app.domain import montecarlo as mc
from app.domain import resilience as res
from app.domain.context import Context, Inc, Ob, _fill_variable_spend
from app.domain.montecarlo import Shocks
from app.services import goals as goal_svc
from app.services import macro as macro_svc

AS_OF = date(2026, 10, 20)


def make_ctx(balance=500_000.0, daily=10_000.0, incomes=True, jitter=1000.0) -> Context:
    from app.domain.context import Tx

    txs = [Tx(AS_OF - timedelta(days=i), -daily - (i % 5) * jitter, "food") for i in range(1, 91)]
    ctx = Context(as_of=AS_OF, balance=balance, obligations=[Ob("Аренда", "rent", 200_000, 1)],
                  incomes=[Inc("Зарплата", 600_000, 5)] if incomes else [], txs=txs, cat_names={"food": "Продукты"},
                  cat_fx={"food": 0.25}, cpi_now=9.3)
    _fill_variable_spend(ctx)
    return ctx


def test_simulation_is_deterministic_and_starts_at_balance():
    ctx = make_ctx()
    a, b = mc.simulate(ctx, 60, 300, seed=1), mc.simulate(ctx, 60, 300, seed=1)
    assert np.array_equal(a, b)
    assert (a[:, 0] == ctx.balance).all()


def test_known_flows_are_applied_on_their_day():
    ctx = make_ctx(daily=0.0, jitter=0.0)  # no variable spend -> only income and rent move the balance
    paths = mc.simulate(ctx, 30, 50, seed=3)
    # 2026-10-20 + 12 days = 11-01 rent, 11-05 salary
    assert paths[0, 12] == pytest.approx(500_000 - 200_000)
    assert paths[0, 16] == pytest.approx(500_000 - 200_000 + 600_000)


@pytest.mark.parametrize("shocks", [Shocks(fx=15), Shocks(inflation=15), Shocks(income_cut=20), Shocks(job_loss_months=3)])
def test_shocks_never_improve_the_outcome(shocks):
    ctx = make_ctx()
    base, scen = mc.simulate(ctx, 90, 400, seed=5), mc.simulate(ctx, 90, 400, seed=5, shocks=shocks)
    assert scen[:, -1].mean() <= base[:, -1].mean() + 1e-6
    assert mc.p_shortfall(scen) >= mc.p_shortfall(base) - 1e-9


def test_zero_shocks_equal_base():
    ctx = make_ctx()
    assert np.array_equal(mc.simulate(ctx, 30, 100, 9), mc.simulate(ctx, 30, 100, 9, Shocks()))


def test_percentiles_are_ordered():
    ctx = make_ctx()
    for p in mc.percentile_points(ctx, mc.simulate(ctx, 30, 400, 2)):
        assert p["p10"] <= p["p25"] <= p["p50"] <= p["p75"] <= p["p90"]


def test_month_end_interval_and_naive_baseline():
    ctx = make_ctx()
    me = fc.month_end(ctx, user_id=1, n=500)
    assert me.low <= me.median <= me.high
    assert me.naive > 0 and me.pace_per_day > 0


def test_resilience_score_bounds_and_job_loss_lowers_it():
    ctx = make_ctx()
    paths = mc.simulate(ctx, 90, 400, 4)
    base = res.compute(ctx, mc.p_shortfall(paths))
    job = Shocks(job_loss_months=3)
    stressed = res.compute(ctx, mc.p_shortfall(mc.simulate(ctx, 90, 400, 4, job)), job)
    assert 0 <= stressed.score <= base.score <= 100
    assert {c["key"] for c in base.components} == {"buffer", "dti", "volatility", "income", "fx"}


def test_no_data_does_not_crash():
    ctx = make_ctx(balance=0.0, daily=0.0, incomes=False)
    ctx.txs.clear()
    _fill_variable_spend(ctx)
    paths = mc.simulate(ctx, 30, 50, 1)
    assert res.compute(ctx, mc.p_shortfall(paths)).score >= 0


def test_goal_projection():
    p = goal_svc.reach(1_000_000_00, 400_000_00, 100_000_00, "2027-03", AS_OF)
    assert p["eta_month"] == "2027-04" and p["on_track"] is False and p["required_minor"] == 120_000_00
    assert goal_svc.reach(1_000_000_00, 400_000_00, 100_000_00, "2027-06", AS_OF)["on_track"] is True


NBK_XML = """<?xml version="1.0" encoding="utf-8"?><rates><item><title>USD</title><pubDate>20.10.2026</pubDate>
<description>452.59</description><quant>1</quant><index>UP</index><change>+0.47</change><link></link></item>
<item><title>JPY</title><pubDate>20.10.2026</pubDate><description>290.10</description><quant>100</quant></item></rates>"""


def test_nbk_rates_parser():
    published, rates = macro_svc.parse_nbk_rates(NBK_XML)
    assert published == date(2026, 10, 20)
    assert rates["USD"] == pytest.approx(452.59) and rates["JPY"] == pytest.approx(2.901)


def test_credit_cluster_ignores_one_off_payments_near_the_regular_amount():
    from datetime import date
    from types import SimpleNamespace as N

    from app.services.imports import _best_cluster

    def pay(m, d, amount):
        return N(booked_on=date(2026, m, d), amount_minor=-amount * 100)

    items = [pay(10, 19, 30_000), pay(10, 7, 28_562), pay(9, 7, 9_200), pay(9, 7, 28_562), pay(7, 7, 33_430), pay(6, 7, 33_430)]
    assert sorted(t.amount_minor for t in _best_cluster(items)) == [-2_856_200, -2_856_200]


NBK_ARCHIVE = """<?xml version="1.0" encoding="utf-8"?><rates><date>{day}</date>
<item><title>USD</title><description>{rate}</description><quant>1</quant></item></rates>"""


def test_nbk_refresh_replaces_demo_points(client, monkeypatch):
    from app.core.db import SessionLocal
    from app.models import MacroSeries
    from app.services import nbk

    # the archive requests for the days of foreign operations depend on what other tests of this worker imported;
    # they have their own test (tests/test_fx_date_tz.py), here only the monthly points are counted
    monkeypatch.setattr(nbk, "backfill", lambda db, get: 0)
    asked = []

    def get(url):
        asked.append(url)
        if url == nbk.LATEST_URL:
            return NBK_XML
        day = url.rsplit("=", 1)[1]
        return NBK_ARCHIVE.format(day=day, rate=400 + int(day[3:5]))

    with SessionLocal() as db:
        assert nbk.refresh(db, get) == pytest.approx(452.59)
        rows = db.query(MacroSeries).filter_by(code="usdkzt").order_by(MacroSeries.as_of).all()
        last12 = rows[-12:]
        assert {r.source for r in last12} == {"nbk"}
        assert (last12[-1].as_of, last12[-1].value) == (date(2026, 10, 1), pytest.approx(452.59))
        assert (last12[-2].as_of, last12[-2].value) == (date(2026, 9, 1), pytest.approx(409))  # rate on 30.09
        assert "fdate=30.09.2026" in asked[1] and len(asked) == 12
        asked.clear()
        nbk.refresh(db, get)
        assert asked == [nbk.LATEST_URL]  # past months are fetched once


def test_month_end_band_is_not_zero_when_daily_needs_are_stated():
    """Regression: with stated daily needs every path drew the same number a day, so low == median == high. The card
    forecasts what will be spent; with enough history it draws from it, the stated needs lead only without one."""
    ctx = make_ctx(jitter=4000.0)
    ctx.planned_daily = 6_000.0
    me = fc.month_end(ctx, user_id=1, n=2000)
    assert me.basis == "history"
    assert me.low < me.median < me.high
    from dataclasses import replace

    plain = fc.month_end(replace(ctx, planned_daily=None), user_id=1, n=2000)
    assert (me.low, me.median, me.high) == (plain.low, plain.median, plain.high)


def test_month_end_with_short_history_uses_the_stated_needs_and_says_so():
    from app.domain.context import Tx

    ctx = make_ctx()
    ctx.txs = [Tx(AS_OF - timedelta(days=i), -5_000.0, "food") for i in range(1, 6)]  # 5 days: too short
    _fill_variable_spend(ctx)
    ctx.planned_daily = 6_000.0
    me = fc.month_end(ctx, user_id=1, n=500)
    assert me.basis == "stated" and me.low == me.median == me.high


def test_month_end_names_the_loan_payments_inside_the_spending():
    from app.domain.context import Tx

    ctx = make_ctx()
    ctx.txs += [Tx(AS_OF - timedelta(days=2), -30_000.0, "credit", True), Tx(AS_OF - timedelta(days=1), -50_000.0, "credit"),
                Tx(date(2026, 9, 10), -40_000.0, "credit")]
    me = fc.month_end(ctx, user_id=1, n=200)
    assert me.credit_so_far == 80_000.0 and me.prev_credit == 40_000.0
    assert me.spent_so_far >= me.credit_so_far


def test_month_end_drivers_leave_out_linked_payments():
    from app.domain.context import Tx

    ctx = make_ctx()
    ctx.cat_names["taxes"] = "Налоги и взносы"
    ctx.txs.append(Tx(AS_OF - timedelta(days=1), -50_000.0, "taxes", True))  # a linked payment: known, not a habit
    me = fc.month_end(ctx, user_id=1, n=100)
    assert "Налоги и взносы" not in [n for n, _ in me.drivers]


def test_month_end_default_period_is_the_current_month():
    ctx = make_ctx()
    today = ctx.as_of
    last = today.replace(day=calendar.monthrange(today.year, today.month)[1])
    default = fc.month_end(ctx, user_id=1, n=300)
    explicit = fc.month_end(ctx, user_id=1, n=300, date_from=today.replace(day=1), date_to=last)
    assert (default.median, default.low, default.high, default.spent_so_far) == (explicit.median, explicit.low, explicit.high, explicit.spent_so_far)
    assert (default.date_from, default.date_to) == (today.replace(day=1).isoformat(), last.isoformat())


def test_month_end_custom_period_past_is_fact_and_ahead_is_forecast():
    ctx = make_ctx()
    today = ctx.as_of
    past = fc.month_end(ctx, user_id=1, n=300, date_from=today - timedelta(days=20), date_to=today - timedelta(days=5))
    assert past.low == past.median == past.high  # nothing ahead: fact only, no band
    ahead = fc.month_end(ctx, user_id=1, n=300, date_from=today + timedelta(days=1), date_to=today + timedelta(days=30))
    assert ahead.spent_so_far == 0 and ahead.low <= ahead.median <= ahead.high and ahead.median > 0
    longer = fc.month_end(ctx, user_id=1, n=300, date_from=today + timedelta(days=1), date_to=today + timedelta(days=90))
    assert longer.median > ahead.median
