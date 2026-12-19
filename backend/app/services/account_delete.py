"""Deleting an account and deciding what happens to its operations.

Three ways, chosen by the person when the account has operations:
  detach  the operations stay as history without an account (`account_id` is NULL). They are in no balance,
          because a balance is the latest known balance of an account (FR-12), so they cannot change the limit
          or the forecast. They still count as the person's real spending and income history, and a person can
          attach them to an account later.
  move    the operations go to another account of the same currency.
  delete  the operations go with the account (the caller has confirmed their number).

Everything the account owned goes with it: known balances, access of observers, statement records. A planned
payment that paid from it stays and simply has no account."""
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.core.config import as_of as app_today
from app.core.errors import ApiError
from app.models import (
    Account,
    AccountCheckpoint,
    AccountShare,
    GoalContribution,
    ImportBatch,
    IncomeLink,
    Obligation,
    ObligationLink,
    PlannedPayment,
    PlannedSettlement,
    Transaction,
    TransactionEdit,
    User,
)
from app.schemas import AccountDeleteOut, AccountUsageOut
from app.services import goals as goals_svc
from app.services import matching, savings, statement_links


def usage(db: Session, a: Account) -> AccountUsageOut:
    def count(col, *where) -> int:
        return db.scalar(select(func.count()).select_from(col.class_).where(*where)) or 0

    txs = select(Transaction.id).where(Transaction.account_id == a.id)
    return AccountUsageOut(
        operations=count(Transaction.id, Transaction.account_id == a.id),
        transferLegs=count(Transaction.id, Transaction.account_id == a.id, Transaction.transfer_group.is_not(None)),
        imports=count(ImportBatch.id, ImportBatch.account_id == a.id),
        plannedPayments=count(PlannedPayment.id, PlannedPayment.account_id == a.id),
        shares=count(AccountShare.id, AccountShare.account_id == a.id),
        checkpoints=count(AccountCheckpoint.id, AccountCheckpoint.account_id == a.id),
        goalMoves=db.scalar(select(func.count()).select_from(GoalContribution).where(
            GoalContribution.transaction_id.in_(txs))) or 0)


def _snap(t: Transaction) -> dict:
    return {"date": (t.user_booked_on or t.booked_on).isoformat(),
            "amount": (t.user_amount_minor if t.user_amount_minor is not None else t.amount_minor) / 100,
            "merchant": t.merchant, "category": t.category_id, "note": t.user_note,
            "account": str(t.account_id) if t.account_id else None, "kind": t.user_kind, "voided": t.voided}


def remove(db: Session, u: User, a: Account, mode: str | None, move_to: Account | None, confirm_count: int | None) -> AccountDeleteOut:
    """Deletes `a` of user `u`. Does not commit."""
    ops = list(db.scalars(select(Transaction).where(Transaction.user_id == u.id, Transaction.account_id == a.id)
                          .order_by(Transaction.id)))
    dissolved = 0
    if ops and mode is None:
        raise ApiError(422, "У счёта есть операции: выберите, что с ними сделать")
    if not ops:
        mode = "none"
    if mode not in ("none", "detach", "move", "delete"):
        raise ApiError(422, "Неизвестный способ обращения с операциями")

    if mode == "move":
        if move_to is None:
            raise ApiError(422, "Выберите счёт, на который перенести операции")
        if move_to.id == a.id:
            raise ApiError(422, "Выберите другой счёт")
        if move_to.currency != a.currency:
            raise ApiError(422, "Операции можно перенести только на счёт в той же валюте")
    if mode == "delete" and confirm_count != len(ops):
        raise ApiError(409, f"Подтвердите удаление {len(ops)} операций: число в запросе не совпадает с числом операций")

    # a goal that read this account's balance keeps the last known one and becomes an ordinary goal
    goals_svc.release_account(db, a, app_today(u))
    # a savings payment that topped up this account goes on as an ordinary payment (moved: to the new account)
    db.execute(update(Obligation).where(Obligation.user_id == u.id, Obligation.account_id == a.id).values(
        account_id=move_to.id if mode == "move" else None))
    ids = [t.id for t in ops]
    if mode in ("detach", "move"):
        for t in ops:
            before = _snap(t)
            t.account_id = move_to.id if mode == "move" else None
            db.add(TransactionEdit(user_id=u.id, transaction_id=t.id, action="update", before=before, after=_snap(t)))
        if mode == "move":
            dissolved = _dissolve_same_account(db, u, move_to, {t.transfer_group for t in ops if t.transfer_group})
        db.execute(update(ImportBatch).where(ImportBatch.account_id == a.id).values(
            account_id=move_to.id if mode == "move" else None))
        if mode == "move" and a.statement_key and move_to.statement_key is None:
            move_to.statement_key, move_to.number_mask = a.statement_key, a.number_mask  # the next statement finds it
    elif mode == "delete":
        pairs = {t.transfer_group for t in ops if t.transfer_group}
        for t in ops:
            db.add(TransactionEdit(user_id=u.id, transaction_id=t.id, action="delete", before=_snap(t), after=None))
        for chunk in _chunks(ids):
            db.execute(delete(PlannedSettlement).where(PlannedSettlement.transaction_id.in_(chunk)))
            db.execute(delete(ObligationLink).where(ObligationLink.transaction_id.in_(chunk)))
            db.execute(delete(IncomeLink).where(IncomeLink.transaction_id.in_(chunk)))
        for t in ops:
            db.delete(t)
        db.flush()
        for g in pairs:  # the other side of a move loses its pair and stays where it is
            db.execute(update(Transaction).where(Transaction.user_id == u.id, Transaction.transfer_group == g)
                       .values(transfer_group=None))
        db.execute(delete(ImportBatch).where(ImportBatch.account_id == a.id))

    db.execute(delete(AccountCheckpoint).where(AccountCheckpoint.account_id == a.id))
    db.execute(delete(AccountShare).where(AccountShare.account_id == a.id))
    if mode == "move":
        statement_links.retarget(db, a.id, move_to.id)  # the cards it caught now go to the account that took its place
    statement_links.drop_for_account(db, a.id)
    db.execute(update(PlannedPayment).where(PlannedPayment.account_id == a.id).values(account_id=None))
    db.flush()
    db.delete(a)
    db.flush()
    goals_svc.sync(db, u)  # money that went to a goal through this account leaves the goal with the operations
    savings.sync(db, u)
    matching.sync(db, u)
    return AccountDeleteOut(operations=len(ops), mode=mode, dissolvedTransfers=dissolved)


def _chunks(ids: list[int], n: int = 500):
    for i in range(0, len(ids), n):
        yield ids[i:i + n]


def _dissolve_same_account(db: Session, u: User, dst: Account, groups: set[str]) -> int:
    """A move between two accounts, one of which was merged into the other, is a move inside one account: net zero.
    Its two sides stay as history but are no longer a pair."""
    n = 0
    for g in groups:
        legs = list(db.scalars(select(Transaction).where(Transaction.user_id == u.id, Transaction.transfer_group == g)))
        if len(legs) >= 2 and len({x.account_id for x in legs}) == 1 and legs[0].account_id == dst.id:
            for x in legs:
                x.transfer_group = None
            n += 1
    return n
