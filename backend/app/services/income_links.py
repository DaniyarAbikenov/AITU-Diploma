"""Income operations the user linked to a payout by hand (the income twin of obligation links).

A link says "this operation is that payout": the overview stops waiting for it, and the payout shows when and how
much actually arrived. Only live income operations count: a cancelled, deleted or retyped operation drops out."""
from dataclasses import dataclass
from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import IncomeLink, IncomeSource, Transaction, User
from app.services.accounts import eff_amount, is_cashflow, tx_date
from app.services.ledger import add_months
from app.services.safe_to_spend import monthly_date

MAX_SHIFT_DAYS = 31  # a payout date further than this from the operation is a typo


def candidates(db: Session, user: User) -> list[Transaction]:
    """Operations that can be a payout: money in, not cancelled, not between own accounts."""
    return list(db.scalars(select(Transaction).where(Transaction.user_id == user.id, is_cashflow(), eff_amount > 0)
                           .order_by(Transaction.id)))


def nearest_payout(day_of_month: int, on: date) -> date:
    """The payout date of this source closest to an operation date (an early payout belongs to the next date)."""
    first = on.replace(day=1)
    return min((monthly_date(m.year, m.month, day_of_month) for m in (add_months(first, k) for k in (-1, 0, 1))),
               key=lambda d: (abs((d - on).days), d))


@dataclass
class Receipt:
    link: IncomeLink
    transaction: Transaction
    income: IncomeSource


def receipts(db: Session, user: User, income_id: int | None = None) -> list[Receipt]:
    """Links that count, newest operation first."""
    stmt = (select(IncomeLink, Transaction, IncomeSource)
            .join(Transaction, Transaction.id == IncomeLink.transaction_id)
            .join(IncomeSource, IncomeSource.id == IncomeLink.income_id)
            .where(IncomeLink.user_id == user.id, is_cashflow(), eff_amount > 0))
    if income_id is not None:
        stmt = stmt.where(IncomeLink.income_id == income_id)
    rows = [Receipt(x, t, i) for x, t, i in db.execute(stmt)]
    return sorted(rows, key=lambda r: (tx_date(r.transaction), r.transaction.id), reverse=True)


def link(db: Session, user: User, income: IncomeSource, t: Transaction, period: date | None) -> IncomeLink:
    """Link this operation to the payout; a link of the operation to another payout moves here. Does not commit."""
    on = tx_date(t)
    period = period or nearest_payout(income.day_of_month, on)
    if abs((period - on).days) > MAX_SHIFT_DAYS:
        raise ValueError("Дата выплаты слишком далеко от даты операции")
    db.execute(delete(IncomeLink).where(IncomeLink.user_id == user.id, IncomeLink.transaction_id == t.id))
    db.flush()
    row = IncomeLink(user_id=user.id, income_id=income.id, transaction_id=t.id, period=period)
    db.add(row)
    return row


def by_payout(db: Session, user: User) -> dict[tuple[int, date], list[Transaction]]:
    """(source id, payout date) -> the operations linked to that payout."""
    out: dict[tuple[int, date], list[Transaction]] = {}
    for r in receipts(db, user):
        out.setdefault((r.income.id, r.link.period), []).append(r.transaction)
    return out
