"""General level + personal correction (engine/hierarchy.py): off until fitted, and the weight follows the history."""
from datetime import date, timedelta

import numpy as np

from app.engine import hierarchy as hi
from app.engine import spend_models as sm
from app.services.ledger import Tx


def _series(days: int, spend: float, income: float | None):
    start = date(2026, 1, 1)
    txs = [Tx(start + timedelta(days=i), -spend, "food") for i in range(days)]
    if income:
        txs.append(Tx(start, income, "income"))
    return sm.series(txs, start + timedelta(days=days))


def test_without_a_fitted_ratio_nothing_changes():
    s = _series(20, 1000.0, 300_000.0)
    dd = sm.forecast_days(s.as_of, 30)
    assert np.allclose(sm.METHODS["hier_k15"].fit(s).mean(dd), sm.METHODS["oneoff_unc"].fit(s).mean(dd))


def test_short_history_leans_on_the_general_level(monkeypatch):
    monkeypatch.setattr(hi, "PRIOR_RATIO", 0.5)
    short, long = _series(10, 1000.0, 300_000.0), _series(80, 1000.0, 300_000.0)
    # prior: 0.5 x 300 000 / 30 days = 5000 a day; own: 1000; w = n / (n + 15)
    f_short = hi.HierFit(sm.METHODS["oneoff_unc"].fit(short), short, 15, 0.5)
    f_long = hi.HierFit(sm.METHODS["oneoff_unc"].fit(long), long, 15, 0.5)
    assert np.isclose(f_short.mult * 1000, 10 / 25 * 1000 + 15 / 25 * 5000)
    assert 1 < f_long.mult < f_short.mult
    no_income = _series(10, 1000.0, None)
    assert hi.HierFit(sm.METHODS["oneoff_unc"].fit(no_income), no_income, 15, 0.5).mult == 1.0
