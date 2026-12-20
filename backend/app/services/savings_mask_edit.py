"""Masks of the savings top-ups that count as spending."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.models import (
    SavingsMask,
    Transaction,
    User,
)
from app.schemas import (
    SavingsMaskIn,
    SavingsMaskOut,
)
from app.services import matching
from app.services.plan_items import own


def _savings_masks(db: Session, u: User) -> list[SavingsMaskOut]:
    counted = [matching.normalize(m) for m in db.scalars(
        select(Transaction.merchant).where(Transaction.user_id == u.id, Transaction.savings_topup.is_(True)))]
    rows = db.scalars(select(SavingsMask).where(SavingsMask.user_id == u.id).order_by(SavingsMask.id))
    return [SavingsMaskOut(id=str(r.id), pattern=r.pattern,
                           operations=sum(matching.matches(r.pattern_key, m) for m in counted)) for r in rows]


def list_savings_masks(db: Session, u: User) -> list[SavingsMaskOut]:
    return _savings_masks(db, u)


def add_savings_mask(db: Session, u: User, body: SavingsMaskIn) -> list[SavingsMaskOut]:
    try:
        key = matching.mask_key(body.pattern)
    except ValueError as e:
        raise ApiError(422, str(e)) from e
    rows = list(db.scalars(select(SavingsMask).where(SavingsMask.user_id == u.id)))
    if any(r.pattern_key == key for r in rows):
        raise ApiError(409, "Такая маска уже есть")
    if len(rows) >= 20:
        raise ApiError(422, "Не больше 20 масок")
    db.add(SavingsMask(user_id=u.id, pattern=body.pattern.strip(), pattern_key=key))
    matching.sync(db, u)
    db.commit()
    return _savings_masks(db, u)


def delete_savings_mask(db: Session, u: User, mask_id: int) -> list[SavingsMaskOut]:
    db.delete(own(db, SavingsMask, mask_id, u, "Маска"))
    matching.sync(db, u)
    db.commit()
    return _savings_masks(db, u)
