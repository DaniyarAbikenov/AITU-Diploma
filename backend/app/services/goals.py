import math
from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import Goal, GoalContribution, Transaction, User
from app.services import fx
from app.services.accounts import tx_amount, tx_date
from app.services.ledger import add_months, month_key


def own_move(t: Transaction) -> bool:
    """Money that stayed the user's: a move between own accounts or a top-up of savings."""
    return t.savings_topup or t.user_kind == "transfer_own" or (t.user_kind is None and t.internal)


def legs(db: Session, t: Transaction) -> list[Transaction]:
    if not t.transfer_group:
        return [t]
    return list(db.scalars(select(Transaction).where(Transaction.user_id == t.user_id,
                                                     Transaction.transfer_group == t.transfer_group)
                           .order_by(Transaction.amount_minor)))


def value_minor(db: Session, t: Transaction) -> int | None:
    """Tenge moved by a transfer: its tenge side, else by the official rate of its date; None without a rate."""
    both = legs(db, t)
    if any(x.voided for x in both) or not own_move(t):
        return 0
    kzt = next((x for x in [t, *both] if x.currency == "KZT"), None)
    if kzt is not None:
        return abs(tx_amount(kzt))
    return fx.convert_on(db, abs(tx_amount(t)), t.currency, "KZT", tx_date(t))


def sync(db: Session, user: User) -> None:
    """Bring saved amounts of goals in line with the transfers behind their contributions. Does not commit."""
    rows = list(db.scalars(select(GoalContribution).where(GoalContribution.user_id == user.id)))
    if not rows:
        return
    db.flush()
    for c in rows:
        goal = db.get(Goal, c.goal_id)
        if c.transaction_id is not None:
            t = db.get(Transaction, c.transaction_id)
            if t is None or t.user_id != user.id:
                goal.saved_minor -= c.applied_minor
                db.delete(c)
                continue
            now = value_minor(db, t)
            if now is None:
                continue  # no rate: keep what is there
            if now:
                c.amount_minor, c.on = now, tx_date(t)
        else:
            now = c.amount_minor
        goal.saved_minor += now - c.applied_minor
        c.applied_minor = now
    db.flush()


def contribute(db: Session, goal: Goal, amount_minor: int, on: date, transaction_id: int | None = None,
               note: str | None = None) -> GoalContribution:
    c = GoalContribution(user_id=goal.user_id, goal_id=goal.id, amount_minor=amount_minor, applied_minor=amount_minor,
                         on=on, transaction_id=transaction_id, note=note)
    goal.saved_minor += amount_minor
    db.add(c)
    return c


def withdraw(db: Session, c: GoalContribution) -> None:
    db.get(Goal, c.goal_id).saved_minor -= c.applied_minor
    db.delete(c)


def of_transaction(db: Session, t: Transaction) -> GoalContribution | None:
    """The contribution of this operation or of the other side of its transfer."""
    ids = [x.id for x in legs(db, t)]
    return db.scalar(select(GoalContribution).where(GoalContribution.user_id == t.user_id,
                                                    GoalContribution.transaction_id.in_(ids)))


def drop_goal(db: Session, goal_id: int) -> None:
    db.execute(delete(GoalContribution).where(GoalContribution.goal_id == goal_id))


def projection(target: float, saved: float, monthly: float, deadline: str, as_of: date) -> dict:
    left = max(0.0, target - saved)
    # 999 months stands for "never": a tiny contribution must not push the date past year 9999
    months = min(999, math.ceil(left / monthly)) if monthly > 0 else 999
    eta = month_key(add_months(as_of.replace(day=1), months))
    dy, dm = (int(x) for x in deadline.split("-"))
    months_to_deadline = (dy - as_of.year) * 12 + (dm - as_of.month)
    required = math.ceil(left / max(1, months_to_deadline) / 1000) * 1000
    return {"etaMonth": eta, "requiredMonthly": required, "onTrack": eta <= deadline}
