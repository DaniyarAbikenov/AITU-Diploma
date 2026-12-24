"""Planned one-off and yearly items as the plan reads them: the amount of the current occurrence and what is left of it."""
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.money import to_major, to_minor
from app.domain.months import month_key
from app.models import PlannedPayment, PlannedSettlement, User
from app.schemas import PlannedPaymentOut, SettlementOut
from app.services import fx, rules


def settlements(db: Session, p: PlannedPayment) -> list[PlannedSettlement]:
    return list(db.scalars(select(PlannedSettlement).where(PlannedSettlement.planned_id == p.id,
                                                          PlannedSettlement.period == p.due_on)
                           .order_by(PlannedSettlement.id)))


def amount_of(db: Session, p: PlannedPayment) -> tuple[int, object]:
    """Amount of the current occurrence in minor units of the item's currency: from its rule or override when it has one, else as entered."""
    info = rules.rule_info(db, db.get(User, p.user_id), "planned", p.id, month_key(p.due_on))
    if info is not None and info.amountThisMonth is not None:
        # a rule computes in tenge; the item keeps its own currency
        rate = fx.factor(db, p.currency) or 0
        return (round(to_minor(info.amountThisMonth) / rate) if rate else 0), info
    return p.amount_minor, info


def out(db: Session, p: PlannedPayment) -> PlannedPaymentOut:
    rows = settlements(db, p)
    paid = sum(s.amount_minor for s in rows)
    amount_minor, info = amount_of(db, p)
    left = max(0, amount_minor - paid)
    status = "cancelled" if p.cancelled else "paid" if left == 0 else "partial" if paid > 0 else "planned"
    return PlannedPaymentOut(
        id=str(p.id), name=p.name, direction=p.direction, amount=to_major(amount_minor), currency=p.currency, rate=fx.factor(db, p.currency) or 0, dueOn=p.due_on.isoformat(),
        dueTo=p.due_to.isoformat() if p.due_to else None, repeat=p.repeat, categoryId=p.category_id,
        accountId=str(p.account_id) if p.account_id else None, mandatory=p.mandatory, movable=p.movable,
        status=status, paid=to_major(paid), left=to_major(left),
        settlements=[SettlementOut(transactionId=str(s.transaction_id), amount=to_major(s.amount_minor),
                                   period=s.period.isoformat()) for s in rows],
        baseAmount=to_major(p.amount_minor), rule=info,
        reservedAccountId=str(p.reserved_account_id) if p.reserved_account_id else None,
        reserved=to_major(p.reserved_minor) if p.reserved_minor is not None else None,
        minimum=to_major(p.min_minor) if p.direction == "income" and p.min_minor is not None else None)


def next_year(d: date) -> date:
    try:
        return d.replace(year=d.year + 1)
    except ValueError:  # 29 February
        return d.replace(year=d.year + 1, day=28)
