"""Access of observers: the owner (a user) shares chosen accounts with an observer by e-mail and can revoke it.
The observer sees only those accounts and their operations, nothing else of the owner."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import ApiError
from app.core.inputs import PathId
from app.core.ratelimit import hit
from app.core.roles import OBSERVER, require
from app.core.security import current_user
from app.models import Account, AccountShare, Transaction, User
from app.schemas import AccountOut, InModel, Ok, TransactionOut
from app.services import accounts as acc_svc
from app.services.operations import tx_out

router = APIRouter(tags=["shared"])


class ShareIn(InModel):
    accountId: int = Field(ge=1)
    observerEmail: str = Field(max_length=254)


class ShareOut(BaseModel):
    id: int
    accountId: int
    accountName: str
    observerEmail: str
    createdAt: datetime


class SharedAccountOut(BaseModel):
    shareId: int
    ownerName: str
    account: AccountOut


def _share_out(db: Session, s: AccountShare) -> ShareOut:
    return ShareOut(id=s.id, accountId=s.account_id, accountName=db.get(Account, s.account_id).name,
                    observerEmail=db.get(User, s.observer_id).email, createdAt=s.created_at)


@router.get("/shares", response_model=list[ShareOut])
def my_shares(u: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(AccountShare).where(AccountShare.owner_id == u.id).order_by(AccountShare.id)).all()
    return [_share_out(db, s) for s in rows]


@router.post("/shares", response_model=ShareOut, status_code=201)
def share_account(body: ShareIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Gives an observer (a person the administrator gave the observer role) access to one of your accounts."""
    acc = db.get(Account, body.accountId)
    if acc is None or acc.user_id != u.id:
        raise ApiError(404, "Счёт не найден")
    hit(db, [(30, ("share", str(u.id)))])  # no guessing of which addresses are registered observers
    obs = db.scalar(select(User).where(User.email == body.observerEmail.strip().lower()))
    if obs is None or obs.role != OBSERVER or obs.id == u.id or not obs.is_active:
        raise ApiError(404, "Наблюдатель с таким email не найден. Роль наблюдателя назначает администратор сервиса.")
    s = db.scalar(select(AccountShare).where(AccountShare.account_id == acc.id, AccountShare.observer_id == obs.id))
    if s is None:
        s = AccountShare(owner_id=u.id, observer_id=obs.id, account_id=acc.id, created_at=datetime.now(timezone.utc))
        db.add(s)
        db.commit()
    return _share_out(db, s)


@router.delete("/shares/{share_id}", response_model=Ok)
def revoke_share(share_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    s = db.get(AccountShare, share_id)
    if s is None or s.owner_id != u.id:
        raise ApiError(404, "Доступ не найден")
    db.delete(s)
    db.commit()
    return Ok()


@router.get("/shared/accounts", response_model=list[SharedAccountOut])
def shared_with_me(me: User = Depends(require(OBSERVER)), db: Session = Depends(get_db)):
    rows = db.scalars(select(AccountShare).where(AccountShare.observer_id == me.id).order_by(AccountShare.id)).all()
    return [SharedAccountOut(shareId=s.id, ownerName=db.get(User, s.owner_id).name,
                             account=acc_svc.account_out(db, db.get(Account, s.account_id))) for s in rows]


@router.get("/shared/accounts/{account_id}/transactions", response_model=list[TransactionOut])
def shared_transactions(account_id: PathId, limit: int = Query(default=500, ge=1, le=2000), offset: int = Query(default=0, ge=0, le=10**9),
                        me: User = Depends(require(OBSERVER)), db: Session = Depends(get_db)):
    if db.scalar(select(AccountShare.id).where(AccountShare.account_id == account_id, AccountShare.observer_id == me.id)) is None:
        raise ApiError(404, "Счёт не найден")
    stmt = (select(Transaction).where(Transaction.account_id == account_id)
            .order_by(acc_svc.eff_date.desc(), Transaction.id.desc()).limit(limit).offset(offset))
    hidden = {"note": None, "goalId": None, "goalName": None, "obligationId": None, "obligationName": None,
              "counterAccountId": None}  # an observer sees the account, not the owner's plans
    return [tx_out(t).model_copy(update=hidden) for t in db.scalars(stmt)]
