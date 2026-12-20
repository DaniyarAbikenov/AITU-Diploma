"""What the person sets in the plan besides payments and incomes: everyday needs, the spending pace, a one-off income."""
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.inputs import parse_id
from app.core.money import to_minor
from app.models import DailyNeed, Transaction, User


def set_strategy(db: Session, u: User, strategy: str | None) -> None:
    u.spend_strategy = strategy
    db.commit()


def set_windfall(db: Session, u: User, transaction_id: str, include: bool) -> None:
    t = db.get(Transaction, n) if (n := parse_id(transaction_id)) else None
    if t is None or t.user_id != u.id:
        raise ApiError(404, "Операция не найдена")
    t.windfall_include = include
    db.commit()


def add_need(db: Session, u: User, name: str, amount: float, period: str, covered_by: str | None) -> None:
    db.add(DailyNeed(user_id=u.id, name=name.strip(), amount_minor=to_minor(amount), period=period,
                     covered_by=covered_by))
    db.commit()


def _own_need(db: Session, u: User, need_id: int) -> DailyNeed:
    n = db.get(DailyNeed, need_id)
    if n is None or n.user_id != u.id:
        raise ApiError(404, "Потребность не найдена")
    return n


def update_need(db: Session, u: User, need_id: int, name: str, amount: float, period: str, covered_by: str | None) -> None:
    n = _own_need(db, u, need_id)
    n.name, n.amount_minor, n.period, n.covered_by = name.strip(), to_minor(amount), period, covered_by
    db.commit()


def delete_need(db: Session, u: User, need_id: int) -> None:
    db.delete(_own_need(db, u, need_id))
    db.commit()
