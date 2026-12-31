"""Income the engines count on: confirmed payouts in full, the rest discounted (see app/domain/income_model.py)."""
from dataclasses import replace
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.money import to_minor
from app.domain.income_model import Payout, monthly_payout, planned_payout
from app.models import IncomeSource, PlannedPayment, User
from app.services import fx
from app.services import plan_money as pm


def _next_occurrence(on: date, as_of: date) -> date:
    while on < as_of:
        try:
            on = on.replace(year=on.year + 1)
        except ValueError:  # 29 February
            on = on.replace(year=on.year + 1, day=28)
    return on


MONTHS_AHEAD = 24


def _payout(db: Session, i: IncomeSource, month: str) -> Payout:
    return replace(monthly_payout(i.name, pm.inc_minor(db, i, month) / 100, i.day_of_month, i.confirmed, i.detected,
                          pm.inc_low(db, i, month) / 100 if i.amount_min_minor else None,
                          pm.inc_high(db, i, month) / 100 if i.amount_max_minor else None, i.currency or "KZT"), source=i.id,
                   before_day_off=bool(i.confirmed) and (i.kind or "salary") == "salary")


def load(db: Session, user: User, as_of: date, horizon_days: int = 90) -> list[Payout]:
    """Monthly sources (rejected ones excluded) and planned one-off or yearly incomes due within the horizon."""
    from app.services.planned import out

    months = [f"{y}-{m + 1:02d}" for y, m in (divmod(as_of.year * 12 + as_of.month - 1 + k, 12) for k in range(MONTHS_AHEAD))]
    res = []
    for i in db.scalars(select(IncomeSource).where(IncomeSource.user_id == user.id, IncomeSource.rejected.is_(False))):
        if not i.varies:
            res.append(_payout(db, i, months[0]))
            continue
        by_month = {m: _payout(db, i, m) for m in months if i.pays_in(m)}
        if by_month:  # a source that has ended pays nothing more
            first = next(iter(by_month.values()))
            res.append(replace(first, schedule={m: (p.lo, p.hi) for m, p in by_month.items()}))
    until = as_of + timedelta(days=horizon_days)
    for p in db.scalars(select(PlannedPayment).where(PlannedPayment.user_id == user.id, PlannedPayment.direction == "income",
                                                     PlannedPayment.cancelled.is_(False))):
        on = _next_occurrence(p.due_on, as_of) if p.repeat == "yearly" else p.due_on
        end = on + (p.due_to - p.due_on) if p.due_to else None
        if p.repeat != "yearly" and end is not None and on <= as_of < end:
            on = as_of + timedelta(days=1)  # the window has begun and is not over: it comes between tomorrow and its end
        if on < as_of or on > until:  # a one-off whose window is over is not waited for
            continue
        o = out(db, p)
        left = fx.kzt(db, to_minor(o.left), p.currency) / 100
        if left > 0:
            sure = max(0, fx.kzt(db, p.min_minor or 0, p.currency) - fx.kzt(db, to_minor(o.paid), p.currency)) / 100
            res.append(planned_payout(p.name, left, on, end, sure))
    return res
