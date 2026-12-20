"""Daily volatility of the dollar rate, estimated from the published official rates instead of the assumption
`limit.fx_daily_sd` (0,6 % a day). The step between two published rates is a log return; its spread is scaled to one
calendar day by the square root of the days between the rates (the same scale the limit's random walk uses).
Rates are sparse in the database (days of foreign-currency operations plus the latest), so the estimate needs enough
pairs; otherwise it is None and the assumption stays. Nothing is forecast: it only sizes the reserve."""
from __future__ import annotations

import math
from datetime import date, timedelta

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import FxRateHistory

MIN_PAIRS = 20
WINDOW_DAYS = 365
LOWEST, HIGHEST = 0.002, 0.03  # an estimate outside this range is not believed (a gap in the data, a wrong rate)
MAX_GAP_DAYS = 31  # a longer gap says little about one day


def estimate(points: list[tuple[date, float]]) -> tuple[float, int] | None:
    """(daily sd of the log rate, pairs used), or None with fewer than MIN_PAIRS usable pairs."""
    pts = sorted(points)
    r = [math.log(b[1] / a[1]) / math.sqrt((b[0] - a[0]).days)
         for a, b in zip(pts, pts[1:], strict=False) if 0 < (b[0] - a[0]).days <= MAX_GAP_DAYS and a[1] > 0 and b[1] > 0]
    if len(r) < MIN_PAIRS:
        return None
    return float(np.sqrt(np.mean(np.square(r)))), len(r)  # the drift is small against the spread: root mean square


def daily_sd(db: Session, today: date) -> float | None:
    rows = db.execute(select(FxRateHistory.rate_date, FxRateHistory.rate).where(
        FxRateHistory.currency == "USD", FxRateHistory.rate_date <= today,
        FxRateHistory.rate_date >= today - timedelta(days=WINDOW_DAYS))).all()
    got = estimate([(d, v) for d, v in rows])
    if got is None or not LOWEST <= got[0] <= HIGHEST:
        return None
    return got[0]
