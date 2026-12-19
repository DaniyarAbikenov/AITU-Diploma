"""Estimate of the dollar's daily volatility from published rates (services/fx_vol.py)."""
import math
from datetime import date, timedelta

import numpy as np

from app.services import fx_vol


def _walk(sd, n, step_days=7, seed=3):
    rng = np.random.default_rng(seed)
    rate, day, out = 450.0, date(2026, 1, 1), []
    for _ in range(n):
        out.append((day, rate))
        rate *= math.exp(rng.normal(0, sd * math.sqrt(step_days)))
        day += timedelta(days=step_days)
    return out


def test_recovers_the_spread_of_a_known_walk():
    got, pairs = fx_vol.estimate(_walk(0.005, 100))
    assert pairs == 99 and abs(got - 0.005) < 0.0007


def test_irregular_gaps_are_scaled_by_days():
    pts = [(date(2026, 1, 1) + timedelta(days=g), 450.0) for g in range(0, 60, 2)]
    got = fx_vol.estimate(pts)
    assert got is not None and got[0] == 0.0


def test_too_few_pairs_or_long_gaps_give_none():
    assert fx_vol.estimate(_walk(0.005, 10)) is None
    assert fx_vol.estimate([(date(2026, 1, 1) + timedelta(days=90 * i), 450.0 + i) for i in range(30)]) is None


def test_estimate_outside_belief_is_dropped(client):
    from app.core.db import SessionLocal
    from app.models import FxRateHistory

    with SessionLocal() as db:
        db.query(FxRateHistory).filter(FxRateHistory.currency == "USD").delete()
        for d, v in _walk(0.1, 40, step_days=1):  # 10 % a day: a data error, not a market
            db.add(FxRateHistory(currency="USD", rate_date=d, rate=v))
        db.commit()
        assert fx_vol.daily_sd(db, date(2026, 12, 1)) is None
        db.query(FxRateHistory).filter(FxRateHistory.currency == "USD").delete()
        db.commit()
