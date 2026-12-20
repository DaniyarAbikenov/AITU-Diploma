"""Accounts of the person: create, edit, delete, balances on dates, the link to a goal."""
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import as_of
from app.core.errors import ApiError
from app.core.inputs import parse_id
from app.core.money import to_major, to_minor
from app.models import (
    Account,
    AccountCheckpoint,
    Goal,
    User,
)
from app.schemas import (
    AccountDeleteOut,
    AccountIn,
    AccountOut,
    AccountPatch,
    AccountUsageOut,
    CheckpointIn,
    CheckpointOut,
)
from app.services import (
    account_delete,
    matching,
)
from app.services import accounts as acc_svc
from app.services import goals as goals_svc


def list_accounts(db: Session, u: User) -> list[AccountOut]:
    rows = db.scalars(select(Account).where(Account.user_id == u.id).order_by(Account.id)).all()
    return [acc_svc.account_out(db, a) for a in rows]


def own_account(db: Session, u: User, account_id: int) -> Account:
    a = db.get(Account, account_id)
    if not a or a.user_id != u.id:
        raise ApiError(404, "Счёт не найден")
    return a


def create_account(db: Session, u: User, body: AccountIn) -> AccountOut:
    a = Account(user_id=u.id, bank=body.bank.strip(), name=body.name.strip(), currency=body.currency, kind=body.kind,
                confirmed=True, balance_minor=0,
                count_topups=body.countTopups and body.kind != "savings")  # always counted, the mark says nothing
    _apply_availability(a, body, body.model_fields_set)
    db.add(a)
    db.flush()
    if body.balance is not None:
        on = date.fromisoformat(body.balanceAsOf) if body.balanceAsOf else as_of(u)
        acc_svc.add_checkpoint(db, a, to_minor(body.balance), on, "manual")
    db.commit()
    return acc_svc.account_out(db, a)


def _link_goal(db: Session, u: User, a: Account, goal_id: str | None) -> None:
    """The account's side of the goal link (services/goals.link): its previous goal keeps the last balance as the saved
    amount; the chosen one leaves whatever account it had. Somebody else's goal is not found. Does not commit."""
    goal = None
    if goal_id is not None:
        goal = db.get(Goal, n) if (n := parse_id(goal_id)) else None
        if goal is None or goal.user_id != u.id:
            raise ApiError(404, "Цель не найдена")
    for old in db.scalars(select(Goal).where(Goal.user_id == u.id, Goal.account_id == a.id)):
        if goal is None or old.id != goal.id:
            goals_svc.link(db, old, None, as_of(u))
    db.flush()
    if goal is not None:
        goals_svc.link(db, goal, a, as_of(u))
        db.flush()


def update_account(db: Session, u: User, account_id: int, body: AccountPatch) -> AccountOut:
    a = own_account(db, u, account_id)
    for field, attr in (("bank", "bank"), ("name", "name"), ("kind", "kind"), ("currency", "currency"),
                        ("confirmed", "confirmed"), ("countTopups", "count_topups")):
        value = getattr(body, field)
        if field == "countTopups" and a.kind == "savings":  # «накопительный» always counts them: the mark is ignored
            continue
        if value is not None:
            setattr(a, attr, value.strip() if isinstance(value, str) and field in ("bank", "name") else value)
    _apply_availability(a, body, body.model_fields_set)
    if "goalId" in body.model_fields_set:
        _link_goal(db, u, a, body.goalId)
    matching.sync(db, u)  # the savings rule of the account may have changed
    db.commit()
    return acc_svc.account_out(db, a)


def account_usage(db: Session, u: User, account_id: int) -> AccountUsageOut:
    return account_delete.usage(db, own_account(db, u, account_id))


def delete_account(db: Session, u: User, account_id: int, operations: str | None, moveTo: int | None,
                   confirmCount: int | None) -> AccountDeleteOut:
    a = own_account(db, u, account_id)
    # PostgreSQL: one change at a time per account
    db.execute(select(Account.id).where(Account.id == a.id).with_for_update())
    dst = own_account(db, u, moveTo) if moveTo is not None else None
    out = account_delete.remove(db, u, a, operations, dst, confirmCount)
    db.commit()
    return out


def _apply_availability(a: Account, body, sent: set[str]) -> None:
    if "frozenUntil" in sent:
        a.frozen_until = date.fromisoformat(body.frozenUntil) if body.frozenUntil else None
    if "frozenAmount" in sent:
        a.frozen_minor = None if body.frozenAmount is None else to_minor(body.frozenAmount)
    if "interestRate" in sent:
        a.interest_rate = body.interestRate
    if "earlyWithdrawal" in sent:
        a.early_withdrawal = body.earlyWithdrawal
    if "creditLimit" in sent:
        a.credit_limit_minor = None if body.creditLimit is None else to_minor(body.creditLimit)


def _cp_out(c: AccountCheckpoint) -> CheckpointOut:
    return CheckpointOut(id=str(c.id), accountId=str(c.account_id), balance=to_major(c.balance_minor),
                         asOf=c.as_of.isoformat(), source=c.source)


def list_checkpoints(db: Session, u: User, account_id: int) -> list[CheckpointOut]:
    a = own_account(db, u, account_id)
    rows = db.scalars(select(AccountCheckpoint).where(AccountCheckpoint.account_id == a.id)
                      .order_by(AccountCheckpoint.as_of.desc(), AccountCheckpoint.id.desc()))
    return [_cp_out(c) for c in rows]


def add_checkpoint(db: Session, u: User, account_id: int, body: CheckpointIn) -> AccountOut:
    a = own_account(db, u, account_id)
    on = date.fromisoformat(body.asOf)
    if on > as_of(u):
        raise ApiError(422, "Дата остатка не может быть в будущем")
    acc_svc.add_checkpoint(db, a, to_minor(body.balance), on, body.source)
    a.confirmed = True
    db.commit()
    return acc_svc.account_out(db, a)
