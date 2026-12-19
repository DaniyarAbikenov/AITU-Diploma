"""Remembered «statement -> account» answers (models.StatementLink). The key is the one the parser puts in the statement
(`bank|*1234` or `bank|name:<header>`): no full numbers, no names of people. Nothing here logs the key."""
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import Account, StatementLink, User


def _ccy(currency: str | None) -> str:
    return (currency or "").upper()[:3]


def find(db: Session, user: User, key: str | None, currency: str | None) -> StatementLink | None:
    if not key:
        return None
    return db.scalar(select(StatementLink).where(
        StatementLink.user_id == user.id, StatementLink.statement_key == key, StatementLink.currency == _ccy(currency)))


def account_for(db: Session, user: User, key: str | None, currency: str | None) -> Account | None:
    link = find(db, user, key, currency)
    acc = db.get(Account, link.account_id) if link else None
    if link and (acc is None or acc.user_id != user.id):
        db.delete(link)  # a link to an account that is gone or is not theirs is no link
        db.flush()
        return None
    return acc


def remember(db: Session, user: User, key: str | None, currency: str | None, acc: Account, batch_id: int | None = None) -> None:
    """The person chose `acc` for this statement. A later answer replaces the earlier one."""
    if not key:
        return
    link = find(db, user, key, currency)
    if link is None:
        db.add(StatementLink(user_id=user.id, statement_key=key, currency=_ccy(currency), account_id=acc.id,
                             batch_id=batch_id))
    elif link.account_id != acc.id:
        link.account_id, link.batch_id = acc.id, batch_id
    db.flush()


def forget(db: Session, user: User, key: str | None, currency: str | None) -> None:
    link = find(db, user, key, currency)
    if link is not None:
        db.delete(link)
        db.flush()


def drop_for_account(db: Session, account_id: int) -> None:
    db.execute(delete(StatementLink).where(StatementLink.account_id == account_id))


def drop_for_batch(db: Session, user: User, batch_id: int) -> None:
    db.execute(delete(StatementLink).where(StatementLink.user_id == user.id, StatementLink.batch_id == batch_id))


def retarget(db: Session, from_id: int, to_id: int) -> None:
    """An account was merged into another: its remembered statements follow the operations."""
    for link in db.scalars(select(StatementLink).where(StatementLink.account_id == from_id)).all():
        clash = db.scalar(select(StatementLink.id).where(
            StatementLink.user_id == link.user_id, StatementLink.statement_key == link.statement_key,
            StatementLink.currency == link.currency, StatementLink.account_id == to_id))
        if clash:
            db.delete(link)
        else:
            link.account_id = to_id
    db.flush()
