"""Month-end spending forecast and balance forecast on top of the Monte Carlo engine."""
import calendar
from dataclasses import dataclass, replace
from datetime import date, timedelta

import numpy as np

from app.catalog import FIXED_CATEGORIES
from app.domain import montecarlo as mc
from app.domain import spend_models
from app.domain.context import MIN_SPEND_DAYS, Context
from app.domain.months import add_months, month_key


def seed_for(user_id: int, ctx: Context) -> int:
    return user_id * 100003 + ctx.as_of.toordinal()


@dataclass
class MonthEnd:
    month: str
    spent_so_far: float
    median: float
    low: float
    high: float
    prev_month: float
    pace_per_day: float
    drivers: list[tuple[str, float]]
    naive: float  # baseline: spent_so_far / elapsed days * days in month
    # "history": everyday spending drawn from the user's operations (a real band); "stated": from their daily needs,
    # taken as given, because the history is too short to say how far the month may differ (low == high then)
    basis: str = "history"
    credit_so_far: float = 0.0  # of spent_so_far: loan and instalment payments, early repayments included
    prev_credit: float = 0.0  # the same in prev_month
    date_from: str = ""  # the period, ISO days; prev_month is the period of the same length before it
    date_to: str = ""


def _month_expense(ctx: Context, key: str, category: str | None = None, variable: bool = False) -> float:
    """Spending of the month as the overview counts it (services/analytics: a refund lowers it, income is not spending);
    `variable`: without the payments linked to an obligation or a planned item."""
    return sum(t.spent for t in ctx.txs if month_key(t.on) == key and (category is None or t.category == category)
               and not (variable and t.obligation))


def month_end(ctx: Context, user_id: int, n: int, date_from: date | None = None, date_to: date | None = None) -> MonthEnd:
    """Spending over a period (default: the current month). The part up to today is fact from the operations, the part
    after it is the forecast; a period wholly in the past is fact only, wholly ahead is forecast only."""
    today = ctx.as_of
    dim = calendar.monthrange(today.year, today.month)[1]
    start = date_from or today.replace(day=1)
    end = date_to or today.replace(day=dim)
    whole_month = start.day == 1 and end == start.replace(day=calendar.monthrange(start.year, start.month)[1])
    key = month_key(start)
    length = (end - start).days + 1
    spent = _spent_between(ctx, start, min(end, today))
    first = max(today + timedelta(days=1), start)  # the first day that is still ahead
    days = [first + timedelta(days=i) for i in range((end - first).days + 1)] if end >= first else []
    left = len(days)
    # obligations and planned expenses still to be paid in the period (not yet visible in the statement)
    remaining_obl = sum(ob.due(k) for d in days for ob in ctx.obligations for k in mc.due_months(ob, d))
    src = real_spending(ctx)
    draws = mc.draw_spend(src, left, n, seed_for(user_id, ctx)) if left > 0 else np.zeros((n, 0))
    remaining_planned = sum(p.amount for p in ctx.planned if first <= p.on <= end)
    totals = spent + remaining_obl + remaining_planned + sum(mc.uncovered_on(ctx, d) for d in days) + draws.sum(axis=1)
    rnd = lambda v: float(round(v / 1000.0) * 1000)  # noqa: E731
    elapsed = max(1, (min(end, today) - start).days + 1) if today >= start else 1
    if whole_month:
        prev_start = add_months(start, -1)
        prev_end = start - timedelta(days=1)
        prev_key = month_key(prev_start)
        drivers = _drivers(ctx, key, prev_key, elapsed, length) if start <= today else []
    else:
        prev_start, prev_end = start - timedelta(days=length), start - timedelta(days=1)
        drivers = []
    return MonthEnd(
        month=key, spent_so_far=spent, median=rnd(np.percentile(totals, 50)), low=rnd(np.percentile(totals, 10)),
        high=rnd(np.percentile(totals, 90)), prev_month=_spent_between(ctx, prev_start, prev_end), pace_per_day=spent / elapsed,
        drivers=drivers, naive=spent / elapsed * length,
        basis="stated" if src.planned_daily is not None else "history",
        credit_so_far=_spent_between(ctx, start, min(end, today), "credit"),
        prev_credit=_spent_between(ctx, prev_start, prev_end, "credit"),
        date_from=start.isoformat(), date_to=end.isoformat(),
    )


def _spent_between(ctx: Context, start: date, end: date, category: str | None = None) -> float:
    """Spending as the overview counts it, over days start..end (a refund lowers it, income is not spending)."""
    return sum(t.spent for t in ctx.txs if start <= t.on <= end and (category is None or t.category == category))


def real_spending(ctx: Context) -> Context:
    """The context where everyday spending is what the person really spends: the one rule for the month-end card and for
    every single chance of going below zero. The user's stated daily needs (a plan, one number a day) lead only while
    the history is too short to draw from; with it, the stated figure would give 2000 identical paths."""
    if ctx.planned_daily is not None and np.count_nonzero(ctx.var_all) >= MIN_SPEND_DAYS:
        return replace(ctx, planned_daily=None)
    return ctx


def _drivers(ctx: Context, key: str, prev_key: str, day: int, dim: int) -> list[tuple[str, float]]:
    """Categories whose projected month total differs most from last month (variable categories only)."""
    out = []
    for cat, name in ctx.cat_names.items():
        if cat in FIXED_CATEGORIES or cat in ("income", "transfers", "savings"):
            continue
        # payments of obligations and planned items are known, not a change of habits: left out
        now = _month_expense(ctx, key, cat, variable=True) / max(day, 1) * dim
        prev = _month_expense(ctx, prev_key, cat, variable=True)
        if now or prev:
            out.append((name, round((now - prev) / 1000) * 1000.0))
    out.sort(key=lambda x: -abs(x[1]))
    return [d for d in out if d[1] != 0][:3]


# Below this many days of operations the everyday spending is guessed from a few weeks: on the backtest the error of
# the 30-day sum is 34-39% and the 80% band holds the truth about half the time (evaluation/results/README.md, task 9).
SHORT_HISTORY_DAYS = 30

# ADR-0003: the chance of a shortfall and the spread of futures (P10..P90) open after this many days of history. The
# threshold does not prove quality (ADR-0008), it only keeps a number from being shown on a few weeks of operations.
PROBABILITY_MIN_DAYS = 90


def history_days(ctx: Context) -> int:
    """Days of operations the everyday spending is read from (as in the balance forecast's `historyDays`)."""
    return spend_models.series(ctx.txs, ctx.as_of).n


def enough_history(ctx: Context) -> bool:
    return history_days(ctx) >= PROBABILITY_MIN_DAYS


@dataclass
class Chances:
    """The chance to go below zero: by real spending first, by the stated needs next to it when there are any."""
    ctx: Context  # the context `paths` are drawn from
    paths: np.ndarray
    p: float
    daily: int | None  # everyday spending a day behind `p`; None when the history is too short and `p` is by the plan
    p_plan: float | None = None
    daily_plan: int | None = None


def chances(ctx: Context, user_id: int, days: int, n: int) -> Chances:
    """The owner of the chance shown as one number (overview, resilience, assistant, notice, bank report)."""
    seed = seed_for(user_id, ctx)
    real = real_spending(ctx)
    paths = mc.simulate(real, days, n, seed)
    if real.planned_daily is not None:
        return Chances(real, paths, mc.p_shortfall(paths), None)
    out = Chances(real, paths, mc.p_shortfall(paths), round(float(ctx.var_all.mean())) if len(ctx.var_all) else 0)
    if ctx.planned_daily is not None:
        out.p_plan = mc.p_shortfall(mc.simulate(ctx, days, n, seed))
        out.daily_plan = round(ctx.planned_daily)
    return out


def flatten(points: list[dict] | None) -> list[dict] | None:
    """A line without a spread: every percentile is the median."""
    if points is None:
        return None
    return [{"date": p["date"], **{k: p["p50"] for k in ("p10", "p25", "p50", "p75", "p90")}} for p in points]


def balance_forecast(ctx: Context, user_id: int, days: int, n: int) -> dict:
    paths = mc.simulate(ctx, days, n, seed_for(user_id, ctx))
    points = mc.percentile_points(ctx, paths)
    payments = []
    for i in range(1, days + 1):
        d = ctx.as_of + timedelta(days=i)
        for ob in ctx.obligations:
            for key in mc.due_months(ob, d):
                if ob.due(key) > 0:
                    payments.append({"date": d.isoformat(), "name": ob.name, "amount": ob.due(key), "confirmed": ob.confirmed})
        payments += [{"date": d.isoformat(), "name": p.name, "amount": round(p.amount, 2)} for p in mc.planned_on(ctx, d)]
    risk_days = _risk_days(ctx, paths, payments, days)
    # the stated needs lead; the same days at the pace of the last months are shown next to them
    history, history_paths, history_risk = None, None, None
    if ctx.planned_daily is not None and np.count_nonzero(ctx.var_all) >= MIN_SPEND_DAYS:
        history_paths = mc.simulate(replace(ctx, planned_daily=None), days, n, seed_for(user_id, ctx))
        history = mc.percentile_points(ctx, history_paths)
        history_risk = _risk_days(ctx, history_paths, payments, days)
    stated = ctx.planned_daily is not None
    daily = ctx.planned_daily if stated else float(ctx.var_all.mean()) if len(ctx.var_all) else 0.0
    seen = spend_models.series(ctx.txs, ctx.as_of).n
    return {"points": points, "risk_days": risk_days, "payments": payments, "paths": paths, "history": history,
            "history_days": seen, "short_history": not stated and seen < SHORT_HISTORY_DAYS,
            "uncovered_monthly": round(ctx.uncovered_fixed), "spend_basis": "stated" if stated else "history", "daily_spend": round(daily),
            "history_daily": round(float(ctx.var_all.mean())) if history else None,
            "history_paths": history_paths, "history_risk_days": history_risk}


def _risk_days(ctx: Context, paths, payments: list[dict], days: int) -> list[dict]:
    """Days when the balance may go below zero (5 % of draws or more), at most six, with the payment due that day."""
    below = mc.p_below_zero_by_day(paths)
    out = []
    for i in range(1, days + 1):
        if below[i] >= 0.05 and len(out) < 6:
            d = ctx.as_of + timedelta(days=i)
            due = [p["name"] for p in payments if p["date"] == d.isoformat()]
            reason = f"Платёж «{due[0]}» до поступления дохода" if due else "Остаток может уйти в минус из-за ежедневных трат"
            out.append({"date": d.isoformat(), "reason": reason, "pBelowZero": round(float(below[i]), 2)})
    return out
