"""Balance simulation: known flows (income, obligations) + bootstrap-resampled variable spending.

Each simulated day draws the variable spend from the user's own history for the same weekday (falling back to all
days when a weekday has too few observations). Scenarios reuse the same random numbers as the base run (common
random numbers), so differences between base and scenario come from the shocks, not from sampling noise."""
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np

from app.services.ledger import Context, clamp_day, month_key

MIN_WEEKDAY_SAMPLES = 6
PERCENTILES = (10, 25, 50, 75, 90)


@dataclass(frozen=True)
class Shocks:
    fx: float = 0.0  # % depreciation of the tenge
    inflation: float = 0.0  # target annual inflation, %
    income_cut: float = 0.0  # % drop of income
    job_loss_months: float = 0.0

    @property
    def any(self) -> bool:
        return bool(self.fx or self.inflation or self.income_cut or self.job_loss_months)


def obligation_flow(ctx: Context, d: date) -> float:
    total = 0.0
    for ob in ctx.obligations:
        if ob.ends_at and month_key(d) > ob.ends_at:
            continue
        if d.day == clamp_day(d.year, d.month, ob.day):
            total -= ob.due(month_key(d))
    return total


def draw_income(ctx: Context, days: int, n: int, seed: int) -> np.ndarray:
    """(n, days) matrix of income arrivals; column i is day as_of + i + 1. Confirmed payouts always arrive, within their
    range; expected and planned ones exist in a draw with their probability (see engine/income_model.py). The draws
    do not depend on the shocks, so base and scenario share them."""
    rng = np.random.default_rng(seed + 7919)
    out = np.zeros((n, days))
    for p in ctx.income_payouts:
        exists = rng.random(n) < p.prob if p.prob < 1 else np.ones(n, dtype=bool)
        if p.monthly:
            for i in range(days):
                d = ctx.as_of + timedelta(days=i + 1)
                if d.day == clamp_day(d.year, d.month, p.day):
                    amount = p.lo + (p.hi - p.lo) * rng.random(n) if p.hi > p.lo else np.full(n, p.lo)
                    out[:, i] += np.where(exists, amount, 0.0)
        else:
            first = (p.on - ctx.as_of).days
            span = (p.on_to - p.on).days if p.on_to else 0
            amount = p.lo + (p.hi - p.lo) * rng.random(n) if p.hi > p.lo else np.full(n, p.lo)
            col = first + (rng.random(n) * (span + 1)).astype(int) if span else np.full(n, first)
            ok = exists & (col >= 1) & (col <= days)  # an income due today is already in the balance
            out[np.flatnonzero(ok), col[ok] - 1] += amount[ok]
    return out


def var_multiplier(ctx: Context, shocks: Shocks, day_idx: int) -> float:
    fx = shocks.fx / 100 * ctx.fx_weight
    infl = max(0.0, shocks.inflation - ctx.cpi_now) / 100 * day_idx / 365
    return 1.0 + fx + infl


def _pool(ctx: Context, d: date) -> np.ndarray:
    pool = ctx.var_by_weekday.get(d.weekday())
    if pool is None or len(pool) < MIN_WEEKDAY_SAMPLES:
        pool = ctx.var_all
    return pool


def draw_spend(ctx: Context, days: int, n: int, seed: int) -> np.ndarray:
    """(n, days) matrix of bootstrap draws of variable spend; column i is day as_of + i + 1."""
    u = np.random.default_rng(seed).random((n, days))
    out = np.zeros((n, days))
    for i in range(days):
        pool = _pool(ctx, ctx.as_of + timedelta(days=i + 1))
        if len(pool):
            out[:, i] = pool[np.minimum((u[:, i] * len(pool)).astype(int), len(pool) - 1)]
    return out


def simulate(ctx: Context, days: int, n: int, seed: int, shocks: Shocks | None = None) -> np.ndarray:
    """Return (n, days + 1) balance paths; column 0 is today's balance."""
    shocks = shocks or Shocks()
    spend = draw_spend(ctx, days, n, seed)
    paths = np.empty((n, days + 1))
    paths[:, 0] = ctx.balance
    income_mult = 1.0 - shocks.income_cut / 100
    job_days = int(round(shocks.job_loss_months * 30))
    income = draw_income(ctx, days, n, seed) * income_mult
    income[:, :min(job_days, days)] = 0.0
    bal = np.full(n, ctx.balance)
    for i in range(1, days + 1):
        d = ctx.as_of + timedelta(days=i)
        bal = bal + income[:, i - 1] + obligation_flow(ctx, d) - spend[:, i - 1] * var_multiplier(ctx, shocks, i)
        paths[:, i] = bal
    return paths


def percentile_points(ctx: Context, paths: np.ndarray) -> list[dict]:
    pct = np.percentile(paths, PERCENTILES, axis=0)
    out = []
    for i in range(paths.shape[1]):
        d = ctx.as_of + timedelta(days=i)
        out.append({"date": d.isoformat(), **{f"p{p}": int(round(pct[k, i] / 100.0) * 100) for k, p in enumerate(PERCENTILES)}})
    return out


def p_shortfall(paths: np.ndarray) -> float:
    return float((paths.min(axis=1) < 0).mean())


def p_below_zero_by_day(paths: np.ndarray) -> np.ndarray:
    return (paths < 0).mean(axis=0)
