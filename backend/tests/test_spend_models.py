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
