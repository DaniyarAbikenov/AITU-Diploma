"""Plan items (income sources, regular payments) in tenge. An item keeps the amounts in its own currency: a salary
paid in dollars is entered in dollars. Every calculation reads it in tenge at the latest official rate, so the sums of
different screens agree. Tenge items are returned as they are (rate 1)."""
from sqlalchemy.orm import Session

from app.models import IncomeSource, Obligation
from app.services import fx


def inc_minor(db: Session, i: IncomeSource) -> int:
    return fx.kzt(db, i.amount_minor, i.currency)


def inc_low(db: Session, i: IncomeSource) -> int:
    """The lower bound of the payout (FR-29), the entered amount when there is no range."""
    return fx.kzt(db, i.amount_min_minor or i.amount_minor, i.currency)


def inc_high(db: Session, i: IncomeSource) -> int:
    return fx.kzt(db, i.amount_max_minor or i.amount_minor, i.currency)


def ob_minor(db: Session, o: Obligation, month: str) -> int:
    """The entered amount of a month in tenge (a rule or an override may still replace it, see Snapshot)."""
    return fx.kzt(db, o.amount_minor_in(month), o.currency)


def debt_typed_minor(db: Session, o: Obligation) -> int | None:
    """The debt the user typed (on `debt_left_on`) in tenge; the debt left now is `debt_left_minor`."""
    return None if o.debt_left_minor is None else fx.kzt(db, o.debt_left_minor, o.currency)


def debt_left_minor(db: Session, o: Obligation) -> int | None:
    """The debt left now in tenge: the owner is services/loans.balance (the typed debt less the payments after it)."""
    from app.models import User
    from app.services import loans

    if o.debt_left_minor is None:
        return None
    return loans.balance(db, db.get(User, o.user_id), o).value
