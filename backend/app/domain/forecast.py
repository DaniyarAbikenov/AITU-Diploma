"""Month-end spending forecast and balance forecast on top of the Monte Carlo engine."""
import calendar
from dataclasses import dataclass, replace
from datetime import timedelta

import numpy as np

from app.catalog import FIXED_CATEGORIES
from app.domain import montecarlo as mc
from app.domain import spend_models
from app.domain.context import MIN_SPEND_DAYS, Context
from app.domain.months import add_months, clamp_day, month_key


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


def _month_expense(ctx: Context, key: str, category: str | None = None, variable: bool = False) -> float:
    """Spending of the month as the overview counts it (services/analytics: a refund lowers it, income is not spending);
    `variable`: without the payments linked to an obligation or a planned item."""
    return sum(t.spent for t in ctx.txs if month_key(t.on) == key and (category is None or t.category == category)
               and not (variable and t.obligation))


def month_end(ctx: Context, user_id: int, n: int) -> MonthEnd:
    today = ctx.as_of
    key = month_key(today)
    dim = calendar.monthrange(today.year, today.month)[1]
    spent = _month_expense(ctx, key)
    # obligations and planned expenses still to be paid this month (not yet visible in the statement)
    remaining_obl = sum(
        ob.due(key) for ob in ctx.obligations
        if clamp_day(today.year, today.month, ob.day) > today.day and not (ob.ends_at and key > ob.ends_at)
    )
    left = dim - today.day
    src = _spend_basis(ctx)
    draws = mc.draw_spend(src, left, n, seed_for(user_id, ctx)) if left > 0 else np.zeros((n, 0))
    last = today.replace(day=dim)
    remaining_planned = sum(p.amount for p in ctx.planned if p.on <= last)
    totals = spent + remaining_obl + remaining_planned + sum(mc.uncovered_on(ctx, today + timedelta(days=i)) for i in range(1, left + 1)) + draws.sum(axis=1)
    rnd = lambda v: float(round(v / 1000.0) * 1000)  # noqa: E731
    prev_key = month_key(add_months(today.replace(day=1), -1))
    prev_total = _month_expense(ctx, prev_key)
    drivers = _drivers(ctx, key, prev_key, today.day, dim)
    return MonthEnd(
        month=key, spent_so_far=spent, median=rnd(np.percentile(totals, 50)), low=rnd(np.percentile(totals, 10)),
        high=rnd(np.percentile(totals, 90)), prev_month=prev_total, pace_per_day=spent / max(today.day, 1),
        drivers=drivers, naive=spent / max(today.day, 1) * dim,
        basis="stated" if src.planned_daily is not None else "history",
        credit_so_far=_month_expense(ctx, key, "credit"), prev_credit=_month_expense(ctx, prev_key, "credit"),
    )


def _spend_basis(ctx: Context) -> Context:
    """The context the month-end spending is drawn from. The card forecasts what will really be spent, so the
    user's stated daily needs (a plan, one number a day) lead only while the history is too short to draw from;
    with it, the stated figure would give 2000 identical paths and a band of zero width."""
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
