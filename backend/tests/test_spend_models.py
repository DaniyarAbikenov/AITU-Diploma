"""Everyday-spending methods: level estimators, calendar factors, one-offs, per-category choice."""
from datetime import date, timedelta

import numpy as np
import pytest

from app.engine import spend_models as sm
from app.services.ledger import Tx

AS_OF = date(2026, 6, 1)


def _txs(values, start=None, category="food"):
    start = start or AS_OF - timedelta(days=len(values))
    return [Tx(start + timedelta(days=i), -v, category, merchant="Magnum") for i, v in enumerate(values) if v]


def test_series_cuts_at_the_forecast_day():
    txs = _txs([100] * 10) + [Tx(AS_OF, -999, "food"), Tx(AS_OF + timedelta(days=1), -999, "food"),
                              Tx(AS_OF - timedelta(days=2), -50, "housing"), Tx(AS_OF - timedelta(days=1), 500, "income")]
    s = sm.series(txs, AS_OF)
    assert s.n == 10 and s.values.sum() == 1000  # today, the future, housing and income are not everyday spending
    assert s.incomes == [(AS_OF - timedelta(days=1), 500)]
    assert s.until(AS_OF - timedelta(days=3)).n == 7


def test_level_estimators():
    v = np.array([100.0] * 27 + [3000.0])  # one big day in four weeks
    assert sm.level_of(v, "mean") == pytest.approx(v.mean())
    assert sm.level_of(v, "median_day") == 100
    assert sm.level_of(v, "median_week") == pytest.approx(100)  # three quiet weeks out of four
    assert sm.level_of(v, "trim5") == pytest.approx(100)
    # the recent weeks weigh more: a level that doubled lately pulls the estimate up
    rising = np.array([100.0] * 70 + [200.0] * 14)
    assert sm.level_of(rising, "ewm2") > sm.level_of(rising, "mean")
    assert sm.shrink(2.0, 0, 4) == 1.0 and sm.shrink(2.0, 1e9, 4) == pytest.approx(2.0)


def test_level_shape_keeps_the_level_and_the_week():
    days = 7 * 20
    values = [300 if (AS_OF - timedelta(days=days - i)).weekday() == 5 else 100 for i in range(days)]
    s = sm.series(_txs(values), AS_OF)
    fit = sm.LevelShapeFit(s, sm.Spec("mean", 140))
    future = sm.forecast_days(AS_OF, 14)
    mean = fit.mean(future)
    assert mean.sum() / 14 == pytest.approx(np.mean(values), rel=0.02)
    sat = [m for d, m in zip(future, mean, strict=True) if d.weekday() == 5]
    mon = [m for d, m in zip(future, mean, strict=True) if d.weekday() == 0]
    assert sat[0] > 2 * mon[0]
    draws = fit.draw(future, 4000, np.random.default_rng(0))
    assert draws.mean() == pytest.approx(mean.mean(), rel=0.05)


def test_every_method_survives_an_empty_history():
    s = sm.series([], AS_OF)
    for m in sm.METHODS.values():
        fit = m.fit(s)
        assert fit.draw(sm.forecast_days(AS_OF, 5), 3, np.random.default_rng(0)).shape == (3, 5)


def test_calendar_finds_what_the_synthetic_life_put_in():
    from app.parsers import synthetic_life as sl

    est = []
    for seed in range(3):
        life = sl.generate("salary", date(2016, 12, 1), date(2026, 11, 30), seed)
        s = sm.series(life.txs, date(2026, 12, 1), max_days=4000)
        est.append(sm._season(s.dates(), s.values, 0.0))
    dec = np.mean([e[12] for e in est])
    jan = np.mean([e[1] for e in est])
    assert dec > 1.15 and jan < 0.95  # the profile: December x1.3, January x0.85

    # the profile spends x1.3 for three days after pay: two years show it (half a year is still too noisy)
    life = sl.generate("salary", date(2024, 12, 1), date(2026, 11, 30), 1)
    s = sm.series(life.txs, date(2026, 12, 1))
    fit = sm.LevelShapeFit(s, sm.Spec("mean", 730, calendar=("payday",)))
    assert fit.pay_next and fit.factors["payday"]["after"] > 1.1
    # ahead of as_of the usual days count, behind it the real incomes
    assert all(d.day in (5, 20) for d in fit.pay_next if d > date(2026, 12, 1))


def test_season_needs_thirteen_months():
    v = np.ones(300)
    days = [AS_OF - timedelta(days=300 - i) for i in range(300)]
    assert sm._season(days, v) == {}


def test_category_choice_reads_only_the_past():
    # food steady, cafe doubles after the forecast day: the choice cannot know it
    start = AS_OF - timedelta(days=200)
    txs = [Tx(start + timedelta(days=i), -100, "food") for i in range(260)]
    txs += [Tx(start + timedelta(days=i), -(50 if i < 200 else 500), "cafe") for i in range(0, 260, 2)]
    s_now = sm.series(txs, AS_OF)
    s_cut = sm.series([t for t in txs if t.on < AS_OF], AS_OF)
    a, b = sm.ByCategoryFit(s_now, sm.CANDIDATES), sm.ByCategoryFit(s_cut, sm.CANDIDATES)
    assert a.choice == b.choice and set(a.choice) == {"food", "cafe"}
    days = sm.forecast_days(AS_OF, 30)
    assert a.mean(days).sum() == pytest.approx(30 * 100 + 15 * 50, rel=0.05)


def test_rare_categories_go_together():
    start = AS_OF - timedelta(days=120)
    txs = [Tx(start + timedelta(days=i), -100, "food") for i in range(120)]
    txs += [Tx(start + timedelta(days=i), -900, c) for i, c in ((5, "health"), (40, "leisure"), (90, "shopping"))]
    fit = sm.ByCategoryFit(sm.series(txs, AS_OF), sm.CANDIDATES)
    assert set(fit.choice) == {"food", "rest"}
