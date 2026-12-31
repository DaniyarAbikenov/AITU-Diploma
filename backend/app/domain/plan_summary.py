"""The plan summary: what the balance forecast says, in facts a sentence can be built from (SoT-018).

Owner of nothing new: every number comes from runs of the one forecast engine (`engine/montecarlo.simulate` on the
same `Context`, the same seed) or from `engine/resilience`. This module only reads the paths: the day the median
balance first goes below zero, how deep it goes, the payments between the last income and that day, the next income,
and two ways out found by the same engine (a daily spending cap that keeps the median at zero or above, an amount to
set aside). The screen builds words from these fields and adds no arithmetic of its own (SoT-003, SoT-010).
"""
import math
from dataclasses import replace
from datetime import date, timedelta

import numpy as np

from app.domain import montecarlo as mc
from app.domain.context import Context
from app.domain.months import clamp_day
from app.domain.workdays import MAX_SHIFT

CAP_STEPS = 14  # bisection steps for the daily cap: 2^-14 of the range, well under a tenge a day
ROUND = 1000  # the amount to set aside is rounded up to a thousand tenge


def median(paths: np.ndarray) -> np.ndarray:
    return np.percentile(paths, 50, axis=0)


def first_negative(ctx: Context, p50: np.ndarray) -> date | None:
    idx = np.flatnonzero(p50 < 0)
    return ctx.as_of + timedelta(days=int(idx[0])) if len(idx) else None


def income_dates(ctx: Context, days: int) -> list[date]:
    """Days in the horizon when some income is due (any probability): monthly sources by their day, one-offs by date."""
    out: set[date] = set()
    for p in ctx.income_payouts:
        for i in range(1, days + 1 + (MAX_SHIFT if p.before_day_off else 0)):
            d = ctx.as_of + timedelta(days=i)
            if p.monthly and d.day == clamp_day(d.year, d.month, p.day) and p.bounds(f"{d.year}-{d.month:02d}"):
                out.add(p.arrives(d))
            elif not p.monthly and p.on == d:
                out.add(d)
    return sorted(d for d in out if ctx.as_of < d <= ctx.as_of + timedelta(days=days))


def outcome(ctx: Context, paths: np.ndarray, payments: list[dict], daily: float) -> dict:
    """What one pace of spending leads to: first day below zero, the deepest median, its cause and the next income."""
    p50 = median(paths)
    days = paths.shape[1] - 1
    low = int(np.argmin(p50))
    neg = first_negative(ctx, p50)
    out = {"daily": round(daily), "firstNegative": None, "shortfall": 0, "recovers": True, "minBalance": int(round(p50[low])),
           "minDate": (ctx.as_of + timedelta(days=low)).isoformat(), "nextIncome": None, "cause": [],
           "pShortfall": round(mc.p_shortfall(paths), 3)}
    if neg is None:
        return out
    incomes = income_dates(ctx, days)
    before = max((d for d in incomes if d <= neg), default=ctx.as_of)
    after = min((d for d in incomes if d > neg), default=None)
    start = (neg - ctx.as_of).days
    back = np.flatnonzero(p50[start:] >= 0)  # the median comes back to zero or above (an income covers the dip)
    out["recovers"] = bool(len(back))
    end = start + int(back[0]) - 1 if len(back) else days
    out["firstNegative"] = neg.isoformat()
    out["shortfall"] = int(round(-p50[start:end + 1].min()))
    out["nextIncome"] = after.isoformat() if after else None
    cause = [p for p in payments if before.isoformat() < p["date"] <= neg.isoformat()]
    out["cause"] = sorted(cause, key=lambda p: -p["amount"])[:3]
    return out


def holds_at(ctx: Context, days: int, n: int, seed: int, daily: float) -> bool:
    """The median balance stays at zero or above when everyday spending is `daily` a day, by the same engine."""
    return bool(median(mc.simulate(replace(ctx, planned_daily=daily), days, n, seed)).min() >= 0)


def daily_cap(ctx: Context, days: int, n: int, seed: int, top: float) -> int | None:
    """The largest everyday spending per day at which the median balance never goes below zero, by the same engine.
    None when even spending nothing does not help (the payments alone are larger than the money)."""
    def holds(x: float) -> bool:
        return holds_at(ctx, days, n, seed, x)
    if not holds(0.0):
        return None
    lo, hi = 0.0, max(top, 1.0)
    if holds(hi):
        return None  # spending as before would hold at an even pace: the dip comes from uneven days, not the pace
    for _ in range(CAP_STEPS):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if holds(mid) else (lo, mid)
    return int(lo // 100 * 100)  # down to a hundred: a cap must hold, not be a tenge over


def set_aside(shortfall: int) -> int:
    return int(math.ceil(shortfall / ROUND) * ROUND) if shortfall > 0 else 0


def build(ctx: Context, seed: int, days: int, n: int, main: np.ndarray, history: np.ndarray | None,
          payments: list[dict], runway_months: float | None, dti: float | None) -> dict:
    """The summary of the balance forecast. `main` are the paths at the pace the forecast leads with (stated needs, else
    history), `history` the same at the pace of the last months when both exist."""
    stated = ctx.planned_daily is not None
    hist_daily = float(ctx.var_all.mean()) if len(ctx.var_all) else 0.0
    main_daily = ctx.planned_daily if stated else hist_daily
    plan = outcome(ctx, main, payments, main_daily)
    fact = outcome(ctx, history, payments, hist_daily) if history is not None else None
    dips = [o for o in (fact, plan) if o and o["firstNegative"]]  # the fact first: on a tie it is the honest one
    worst = min(dips, key=lambda o: o["firstNegative"]) if dips else plan
    fixes = None
    if worst["firstNegative"]:
        fixes = {"dailyCap": daily_cap(ctx, days, n, seed, worst["daily"]),
                 "setAside": set_aside(-worst["minBalance"]),
                 "paymentsExceed": not holds_at(ctx, days, n, seed, 0.0)}
    return {"basis": "stated" if stated else "history", "plan": plan, "fact": fact,
            "focus": "fact" if worst is fact else "plan", "fixes": fixes,
            "runwayMonths": runway_months, "dti": dti}
