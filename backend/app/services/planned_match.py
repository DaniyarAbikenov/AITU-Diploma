"""A planned one-off item (income or payment) is confirmed by the operation of a statement that is the same thing: the
operation is linked to the item, so the money is not counted twice (once in the accounts, once as "still to come").

Only the operations of the statement being imported are looked at, so a link the person took back is not made again.
Nothing is guessed: an operation is linked only when it is the one operation for the item and the one item for the
operation."""
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import IncomeLink, IncomeSource, PlannedPayment, PlannedSettlement, Transaction, User
from app.services import fx
from app.services import planned as planned_svc
from app.services import planned_edit
from app.services.accounts import eff_amount, eff_date, is_cashflow, tx_amount, tx_date

DAYS_BEFORE, DAYS_AFTER = 3, 7  # around the window of the item: a payment lands a little earlier or later
TOLERANCE = 0.05  # of the amount of the item, as the candidates of obligations


def _fits(db: Session, p: PlannedPayment, t: Transaction, target: int) -> int | None:
    """What the operation pays of the item, in the item's currency; None when it is not this item's operation."""
    sign = 1 if p.direction == "income" else -1
    if (tx_amount(t) > 0) != (sign > 0) or (p.account_id is not None and t.account_id != p.account_id):
        return None
    on = tx_date(t)
    if not p.due_on - timedelta(days=DAYS_BEFORE) <= on <= (p.due_to or p.due_on) + timedelta(days=DAYS_AFTER):
        return None
    got = fx.convert_on(db, abs(tx_amount(t)), t.currency, p.currency, on)
    if got is None or target <= 0 or abs(got - target) > target * TOLERANCE:
        return None
    return got


def auto_settle(db: Session, user: User, batch_id: int) -> int:
    """Link the operations of the batch to the planned items they are; returns how many links were made. Does not commit."""
    ops = list(db.scalars(select(Transaction).where(
        Transaction.user_id == user.id, Transaction.batch_id == batch_id, is_cashflow(), eff_amount != 0)))
    if not ops:
        return 0
    taken = set(db.scalars(select(PlannedSettlement.transaction_id).where(PlannedSettlement.user_id == user.id)))
    taken |= set(db.scalars(select(IncomeLink.transaction_id).where(IncomeLink.user_id == user.id)))  # a regular payout's
    regular = {i.name.strip().lower() for i in db.scalars(select(IncomeSource).where(
        IncomeSource.user_id == user.id, IncomeSource.confirmed.is_(True), IncomeSource.rejected.is_(False)))}
    ops = [t for t in ops if t.id not in taken and t.merchant.strip().lower() not in regular]
    items = [p for p in db.scalars(select(PlannedPayment).where(
        PlannedPayment.user_id == user.id, PlannedPayment.cancelled.is_(False))) if planned_svc.out(db, p).left > 0]
    fits: dict[int, dict[int, int]] = {}  # item -> operation -> what it pays
    for p in items:
        target = planned_svc.amount_of(db, p)[0]
        for t in ops:
            if (got := _fits(db, p, t, target)) is not None:
                fits.setdefault(p.id, {})[t.id] = got
    by_op: dict[int, int] = {}
    for found in fits.values():
        for tid in found:
            by_op[tid] = by_op.get(tid, 0) + 1
    made = 0
    for p in items:
        found = fits.get(p.id, {})
        if len(found) != 1:
            continue
        tid, got = next(iter(found.items()))
        if by_op[tid] != 1:
            continue
        paid = sum(s.amount_minor for s in planned_svc.settlements(db, p))
        left = planned_svc.amount_of(db, p)[0] - paid
        if left <= 0:
            continue
        planned_edit.link_settlement(db, user, p, next(t for t in ops if t.id == tid), min(got, left), paid)
        made += 1
    return made
