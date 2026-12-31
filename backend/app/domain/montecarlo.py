"""Balance simulation: known flows (income, obligations, planned expenses) + bootstrap-resampled variable spending.

Each simulated day draws the variable spend from the user's own history for the same weekday (falling back to all
days when a weekday has too few observations). Scenarios reuse the same random numbers as the base run (common
random numbers), so differences between base and scenario come from the shocks, not from sampling noise."""
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np

from app.domain import calibration, spend_models
from app.domain.context import Context
from app.domain.months import add_months, clamp_day, month_key
from app.domain.workdays import MAX_SHIFT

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


def fx_mult(shocks: Shocks) -> float:
    """What a foreign currency is worth in tenge after the shock, relative to today."""
    return 1.0 + shocks.fx / 100


FIXED_NOMINAL = ("credit", "installment")  # a loan's payment is fixed in the contract: official inflation does not move it


def indexed(ctx: Context, rate: float, d: date) -> float:
    """Growth of a plan amount by official inflation from the forecast day to d (a smooth annual compound; 1.0 when the
    person has not switched indexation on or no fresh inflation figure exists: `rate` is then 0)."""
    return (1.0 + rate / 100) ** (max(0, (d - ctx.as_of).days) / 365) if rate else 1.0


def due_months(ob, d: date) -> list[str]:
    """The months whose payment of `ob` leaves on day d: the month of d, or the one before it when the payment may be
    made until a day (`Ob.pay_until`) and d is the last day of that window (`Ob.paid_on`, the same day the limit uses)."""
    out = []
    for back in (0, 1):
        first = add_months(d.replace(day=1), -back)
        occurrence = date(first.year, first.month, clamp_day(first.year, first.month, ob.day))
        if not (ob.ends_at and month_key(first) > ob.ends_at) and ob.paid_on(occurrence) == d:
            out.append(month_key(first))
    return out


def obligation_flow(ctx: Context, d: date, shocks: Shocks | None = None) -> float:
    """Payments of the day (negative). A payment in a foreign currency follows the shocked rate."""
    k = fx_mult(shocks) if shocks else 1.0
    total = 0.0
    for ob in ctx.obligations:
        for key in due_months(ob, d):
            up = indexed(ctx, ctx.index_payments, d) if ob.kind not in FIXED_NOMINAL else 1.0
            total -= ob.due(key) * up * (k if ob.currency != "KZT" else 1.0)
    return total


def planned_on(ctx: Context, d: date) -> list:
    """Planned expenses of a forecast day. An unpaid one dated today or earlier is expected tomorrow."""
    first = ctx.as_of + timedelta(days=1)
    return [p for p in ctx.planned if max(p.on, first) == d]


def planned_flow(ctx: Context, d: date, shocks: Shocks | None = None) -> float:
    """One-off and yearly expenses of the day (negative), foreign ones at the shocked rate."""
    k = fx_mult(shocks) if shocks else 1.0
    return -sum((p.amount * (k if p.currency != "KZT" else 1.0) for p in planned_on(ctx, d)), 0.0)


def uncovered_per_day(ctx: Context) -> float:
    """Loan and housing payments outside the plan: their days are unknown, so they leave evenly through the month."""
    return ctx.uncovered_fixed * 12 / 365


def uncovered_on(ctx: Context, d: date) -> float:
    """Payments outside the plan on day d. Those the history shows as regular (ctx.recurring, domain/recurring.py) leave
    on their own day; what is left of `uncovered_fixed` leaves evenly, as before."""
    if not ctx.recurring:
        return uncovered_per_day(ctx)
    prev = d - timedelta(days=1)
    monthly = sum(f.amount for f in ctx.recurring)
    k = min(1.0, ctx.uncovered_fixed / monthly) if monthly > 0 else 0.0  # never more than the statement shows
    dated = sum(f.amount for f in ctx.recurring if f.next_on(prev) == d) * k
    return dated + max(0.0, ctx.uncovered_fixed - monthly) * 12 / 365


def draw_delays(delays: tuple[int, ...], n: int, seed: int, source: int | None) -> np.ndarray:
    """(n,) days a payout of the source is late in each draw, picked from its past ones. Own random numbers, so a source
    with delays does not move the draws of the others; the same source always gets the same draws."""
    if not delays:
        return np.zeros(n, dtype=int)
    return np.random.default_rng([seed, 15485863, source or 0]).choice(np.array(delays, dtype=int), n)


def draw_income(ctx: Context, days: int, n: int, seed: int, shocks: Shocks | None = None) -> np.ndarray:
    """(n, days) matrix of income arrivals; column i is day as_of + i + 1. Confirmed payouts always arrive, within their
    range; expected and planned ones exist in a draw with their probability (see domain/income_model.py). The draws
    do not depend on the shocks, so base and scenario share them; a source paid in a foreign currency is then worth
    the shocked rate (the same draws, scaled)."""
    k = fx_mult(shocks) if shocks else 1.0
    rng = np.random.default_rng(seed + 7919)
    out = np.zeros((n, days))
    for p in ctx.income_payouts:
        exists = rng.random(n) < p.prob if p.prob < 1 else np.ones(n, dtype=bool)
        kk = k if p.currency != "KZT" else 1.0
        if p.monthly and p.delays:
            late = draw_delays(p.delays, n, seed, p.source)
            for i in range(-max(0, max(p.delays)), days - min(0, min(p.delays))):  # a date outside may arrive inside
                d = ctx.as_of + timedelta(days=i + 1)
                if d.day == clamp_day(d.year, d.month, p.day) and (b := p.bounds(f"{d.year}-{d.month:02d}")):
                    amount, col = (b[0] + (b[1] - b[0]) * rng.random(n)) * indexed(ctx, ctx.index_income, d), i + late
                    if i >= 0:  # not here yet: an earlier draw means tomorrow at the soonest, it does not vanish into the past
                        col = np.maximum(col, 0)
                    ok = exists & (col >= 0) & (col < days)
                    out[np.flatnonzero(ok), col[ok]] += amount[ok] * kk
        elif p.monthly:
            for i in range(days + (MAX_SHIFT if p.before_day_off else 0)):  # a date outside may be paid inside
                d = ctx.as_of + timedelta(days=i + 1)
                if d.day == clamp_day(d.year, d.month, p.day) and (b := p.bounds(f"{d.year}-{d.month:02d}")):
                    lo, hi = b
                    amount = lo + (hi - lo) * rng.random(n) if hi > lo else np.full(n, lo)
                    col = (p.arrives(d) - ctx.as_of).days - 1
                    if not 0 <= col < days:  # paid by today: already in the balance
                        continue
                    out[:, col] += np.where(exists, amount, 0.0) * kk * indexed(ctx, ctx.index_income, d)
        else:
            first = (p.on - ctx.as_of).days
            span = (p.on_to - p.on).days if p.on_to else 0
            amount = p.lo + (p.hi - p.lo) * rng.random(n) if p.hi > p.lo else np.full(n, p.lo)
            col = first + (rng.random(n) * (span + 1)).astype(int) if span else np.full(n, first)
            ok = (exists | (p.sure > 0)) & (col >= 1) & (col <= days)  # an income due today is already in the balance
            out[np.flatnonzero(ok), col[ok] - 1] += (np.where(exists, amount, 0.0) + p.sure)[ok] * kk
    return out


def var_multiplier(ctx: Context, shocks: Shocks, day_idx: int) -> float:
    fx = shocks.fx / 100 * ctx.fx_follow  # foreign-currency spending fully, tenge prices by category
    infl = max(0.0, shocks.inflation - ctx.cpi_now) / 100 * day_idx / 365
    return 1.0 + fx + infl


def _pool(ctx: Context, d: date) -> np.ndarray:
    if ctx.planned_daily is not None:
        return np.array([ctx.planned_daily])
    pool = ctx.var_by_weekday.get(d.weekday())
    if pool is None or len(pool) < MIN_WEEKDAY_SAMPLES:
        pool = ctx.var_all
    return pool


def known_outflow(ctx: Context, days: int) -> np.ndarray:
    """Tenge of known payments on each day after as_of: obligations, planned items, payments outside the plan."""
    out = np.zeros(days)
    for i in range(days):
        d = ctx.as_of + timedelta(days=i + 1)
        out[i] = -obligation_flow(ctx, d) - planned_flow(ctx, d) + uncovered_on(ctx, d)
    return out


def draw_spend(ctx: Context, days: int, n: int, seed: int) -> np.ndarray:
    """(n, days) matrix of draws of variable spend; column i is day as_of + i + 1. The stated daily spending, when
    there is one, leads as it is; otherwise the method of ctx.spend_model, with its bands calibrated by the backtest
    (domain/calibration.py) when ctx.calibrate is on and the method has factors."""
    if ctx.planned_daily is None and ctx.spend_model != spend_models.BASELINE:
        out = spend_models.draw(ctx.spend_model, spend_models.series(ctx.txs, ctx.as_of, macro=ctx.macro), days, n, seed)
    else:
        u = np.random.default_rng(seed).random((n, days))
        out = np.zeros((n, days))
        for i in range(days):
            pool = _pool(ctx, ctx.as_of + timedelta(days=i + 1))
            if len(pool):
                out[:, i] = pool[np.minimum((u[:, i] * len(pool)).astype(int), len(pool) - 1)]
    if ctx.planned_daily is None and ctx.calibrate:
        cal = calibration.general_for(ctx.spend_model)
        if cal is not None:
            out = calibration.apply(out, cal, known_outflow(ctx, days))
    return out


def simulate(ctx: Context, days: int, n: int, seed: int, shocks: Shocks | None = None,
             variable_spend: bool = True) -> np.ndarray:
    """Return (n, days + 1) balance paths; column 0 is today's balance. variable_spend=False: everyday spending is left
    out, because it is what the person chooses (services/limit_chance)."""
    shocks = shocks or Shocks()
    spend = draw_spend(ctx, days, n, seed) if variable_spend else np.zeros((n, days))
    paths = np.empty((n, days + 1))
    paths[:, 0] = ctx.balance
    income_mult = 1.0 - shocks.income_cut / 100
    job_days = int(round(shocks.job_loss_months * 30))
    income = draw_income(ctx, days, n, seed, shocks) * income_mult
    income[:, :min(job_days, days)] = 0.0
    bal = np.full(n, ctx.balance)
    for i in range(1, days + 1):
        d = ctx.as_of + timedelta(days=i)
        if i == 1:
            bal = bal + shocks.fx / 100 * ctx.fx_cash  # money on foreign-currency accounts is worth the shocked rate
        bal = bal + income[:, i - 1] + obligation_flow(ctx, d, shocks) + planned_flow(ctx, d, shocks) - spend[:, i - 1] * var_multiplier(ctx, shocks, i) - uncovered_on(ctx, d)
        paths[:, i] = bal
    return paths


def percentile_points(ctx: Context, paths: np.ndarray) -> list[dict]:
    pct = np.percentile(paths, PERCENTILES, axis=0)
    out = []
    for i in range(paths.shape[1]):
        d = ctx.as_of + timedelta(days=i)
        out.append({"date": d.isoformat(), **{f"p{p}": int(round(pct[k, i] / 10.0) * 10) for k, p in enumerate(PERCENTILES)}})
    return out


def p_shortfall(paths: np.ndarray) -> float:
    return float((paths.min(axis=1) < 0).mean())


def p_below_zero_by_day(paths: np.ndarray) -> np.ndarray:
    return (paths < 0).mean(axis=0)
