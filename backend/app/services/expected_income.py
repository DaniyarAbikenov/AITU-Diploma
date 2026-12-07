"""Income the engines count on: confirmed payouts in full, the rest discounted (see app/engine/income_model.py)."""
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.money import to_minor
from app.engine.income_model import Payout, monthly_payout, planned_payout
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


def load(db: Session, user: User, as_of: date, horizon_days: int = 90) -> list[Payout]:
    """Monthly sources (rejected ones excluded) and planned one-off or yearly incomes due within the horizon."""
    from app.routers.planned import out

    res = [monthly_payout(i.name, pm.inc_minor(db, i) / 100, i.day_of_month, i.confirmed, i.detected,
                          pm.inc_low(db, i) / 100 if i.amount_min_minor else None,
                          pm.inc_high(db, i) / 100 if i.amount_max_minor else None, i.currency or "KZT")
           for i in db.scalars(select(IncomeSource).where(IncomeSource.user_id == user.id, IncomeSource.rejected.is_(False)))]
    until = as_of + timedelta(days=horizon_days)
    for p in db.scalars(select(PlannedPayment).where(PlannedPayment.user_id == user.id, PlannedPayment.direction == "income",
                                                     PlannedPayment.cancelled.is_(False))):
        on = _next_occurrence(p.due_on, as_of) if p.repeat == "yearly" else p.due_on
        if on < as_of or on > until:  # a one-off that is overdue is not waited for
            continue
        left = fx.kzt(db, to_minor(out(db, p).left), p.currency) / 100
        if left > 0:
            end = on + (p.due_to - p.due_on) if p.due_to else None
            res.append(planned_payout(p.name, left, on, end))
    return res
