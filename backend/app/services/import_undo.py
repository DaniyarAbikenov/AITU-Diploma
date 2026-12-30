"""Undoing one statement import: the exact inverse of `imports.import_statement` (SoT-017).

A statement that went to the wrong account is undone here and uploaded again to the right one. Moving a statement's
operations to another account is deliberately not offered: it would be a second writer of imported operations, and
it could not keep the protection against repeats (the duplicate key holds the account and the document number of
the bank, which is not stored), so the next upload of the same statement would add copies.

After `undo` the person is where they were before the upload:
  - the operations of the import are gone with everything tied to them: links to payments, incomes and one-off
    items, the split of a payout, the pair of a transfer (the other side stays, without a pair), money a goal got
    through them, savings flags;
  - the balance the statement header brought (its checkpoint) is gone, and the account balance is again its latest
    remaining checkpoint;
  - the statement link (number or name key) the import gave the account is taken back, so the next statement of
    this card is not glued to the wrong account again; an account the import created and that keeps nothing else is
    deleted;
  - the import record is gone, so its period leaves «Покрытие выписками»;
  - the person's own decisions stay: category rules, votes for merchant hints, payments and incomes in the plan.
    They are about merchants and the plan, not about this statement, and a new upload uses them again.
Undoing needs the number of operations it removes (`confirm`), as deleting an account with its operations does."""
from dataclasses import dataclass

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.models import (
    Account,
    AccountCheckpoint,
    AccountShare,
    GoalContribution,
    ImportBatch,
    IncomeAllocation,
    IncomeLink,
    ObligationLink,
    PlannedPayment,
    PlannedSettlement,
    Transaction,
    TransactionEdit,
    User,
)
from app.services import account_delete, matching, savings, statement_links
from app.services import goals as goals_svc


@dataclass(frozen=True)
class Impact:
    operations: int  # operations of the import that will be removed
    edited: int  # of them, the ones the person changed (category, type, amount, date, note, cancelled)
    linked: int  # of them, the ones tied to a payment, an income, a one-off item or a goal
    transfers: int  # of them, sides of a transfer pair: the other side stays, without a pair
    checkpoint: bool  # the balance from the statement header leaves the account
    removes_account: bool  # the import created the account and nothing else is in it
    legacy: bool  # an import made before 2026-12-10: its statement link is put back by a rule, not by a record


def _ops(db: Session, b: ImportBatch) -> list[Transaction]:
    return list(db.scalars(select(Transaction).where(Transaction.user_id == b.user_id, Transaction.batch_id == b.id)
                           .order_by(Transaction.id)))


def checkpoint_of(db: Session, b: ImportBatch) -> AccountCheckpoint | None:
    """The balance the statement header of this import brought. Imports made before checkpoints carried their
    import (2026-12-10) are paired by account, end date and source: the imports of the account ending that day and
    the unclaimed statement balances of that day, both in the order they were made. A repeated upload of the same
    statement added no balance (`imports.record_statement_checkpoint`), so it gets none."""
    if b.account_id is None:
        return None
    cp = db.scalar(select(AccountCheckpoint).where(AccountCheckpoint.batch_id == b.id))
    if cp is not None or b.period_to is None:
        return cp
    batches = list(db.scalars(select(ImportBatch.id).where(
        ImportBatch.account_id == b.account_id, ImportBatch.period_to == b.period_to).order_by(ImportBatch.id)))
    if db.scalar(select(AccountCheckpoint.id).where(AccountCheckpoint.batch_id.in_(batches)).limit(1)) is not None:
        return None  # a newer import of that day recorded its own balance: the pairing by order no longer holds
    cps = list(db.scalars(select(AccountCheckpoint).where(
        AccountCheckpoint.account_id == b.account_id, AccountCheckpoint.source == "statement",
        AccountCheckpoint.as_of == b.period_to, AccountCheckpoint.batch_id.is_(None)).order_by(AccountCheckpoint.id)))
    n = batches.index(b.id)
    return cps[n] if n < len(cps) else None


def legacy(b: ImportBatch) -> bool:
    """Made before imports recorded what they did to their account (2026-12-10): `account_before` is NULL, while a
    newer import stores at least {}. {"legacy": true, "created": true} is an old import that created its account,
    recorded when imported accounts became confirmed at once (`imports.confirm_imported_accounts`)."""
    return b.account_before is None or bool(b.account_before.get("legacy"))


def _created(db: Session, b: ImportBatch, acc: Account) -> bool:
    """The import created the account. An old import did not say so: until 2026-12-12 an account an import created
    stayed unconfirmed until the person confirmed it (accounts the person adds are confirmed at once), so an
    unconfirmed one counts. Those still unconfirmed then had it recorded before they were confirmed."""
    return bool(b.account_before.get("created")) if b.account_before is not None else not acc.confirmed


def _edited(t: Transaction) -> bool:
    return (t.category_source == "user" or t.user_kind is not None or t.user_amount_minor is not None
            or t.user_booked_on is not None or bool(t.user_note) or t.voided)


def _keeps_something(db: Session, acc: Account, batch: ImportBatch, cp: AccountCheckpoint | None) -> bool:
    """Anything in the account besides this import: then the account stays."""
    def any_of(stmt) -> bool:
        return db.scalar(stmt.limit(1)) is not None

    return (any_of(select(Transaction.id).where(Transaction.account_id == acc.id,
                                                 (Transaction.batch_id != batch.id) | Transaction.batch_id.is_(None)))
            or any_of(select(ImportBatch.id).where(ImportBatch.account_id == acc.id, ImportBatch.id != batch.id))
            or any_of(select(AccountCheckpoint.id).where(AccountCheckpoint.account_id == acc.id,
                                                         AccountCheckpoint.id != (cp.id if cp else -1)))
            or any_of(select(AccountShare.id).where(AccountShare.account_id == acc.id))
            or any_of(select(PlannedPayment.id).where(PlannedPayment.account_id == acc.id)))


def impact(db: Session, b: ImportBatch) -> Impact:
    ops = _ops(db, b)
    ids = [t.id for t in ops]
    linked: set[int] = set()
    for col in (ObligationLink.transaction_id, IncomeLink.transaction_id, PlannedSettlement.transaction_id,
                GoalContribution.transaction_id):
        for chunk in _chunks(ids):
            linked |= set(db.scalars(select(col).where(col.in_(chunk))))
    cp = checkpoint_of(db, b)
    acc = db.get(Account, b.account_id) if b.account_id else None
    created = acc is not None and _created(db, b, acc)
    return Impact(operations=len(ops), edited=sum(_edited(t) for t in ops), linked=len(linked),
                  transfers=sum(1 for t in ops if t.transfer_group), checkpoint=cp is not None,
                  removes_account=acc is not None and created and not _keeps_something(db, acc, b, cp),
                  legacy=legacy(b))


def _snap(t: Transaction) -> dict:
    return account_delete._snap(t)


def _chunks(ids: list[int], n: int = 500):
    for i in range(0, len(ids), n):
        yield ids[i:i + n]


def undo(db: Session, u: User, b: ImportBatch, confirm: int | None) -> Impact:
    """Undo import `b` of user `u`. Does not commit."""
    seen = impact(db, b)
    if confirm != seen.operations:
        raise ApiError(409, f"Подтвердите отмену загрузки: уйдёт {seen.operations} операций, "
                            "число в запросе не совпадает")
    acc = db.get(Account, b.account_id) if b.account_id else None
    if acc is not None:  # PostgreSQL: one change at a time per account
        db.execute(select(Account.id).where(Account.id == acc.id).with_for_update())
    ops = _ops(db, b)
    ids = [t.id for t in ops]
    pairs = {t.transfer_group for t in ops if t.transfer_group}
    for t in ops:
        db.add(TransactionEdit(user_id=u.id, transaction_id=t.id, action="delete", before=_snap(t), after=None))
    for chunk in _chunks(ids):
        db.execute(delete(PlannedSettlement).where(PlannedSettlement.transaction_id.in_(chunk)))
        db.execute(delete(ObligationLink).where(ObligationLink.transaction_id.in_(chunk)))
        db.execute(delete(IncomeLink).where(IncomeLink.transaction_id.in_(chunk)))
        db.execute(delete(IncomeAllocation).where(IncomeAllocation.user_id == u.id,
                                                  IncomeAllocation.transaction_id.in_(chunk)))
    for t in ops:
        db.delete(t)
    db.flush()
    for g in pairs:  # the other side of a move loses its pair and stays where it is
        db.execute(update(Transaction).where(Transaction.user_id == u.id, Transaction.transfer_group == g)
                   .values(transfer_group=None))

    cp = checkpoint_of(db, b)
    if cp is not None:
        db.delete(cp)
        db.flush()
    old = legacy(b)
    created = acc is not None and _created(db, b, acc)
    before = dict(b.account_before or {})
    if created:
        before["created"] = True
    later = acc is not None and db.scalar(select(ImportBatch.id).where(
        ImportBatch.account_id == acc.id, ImportBatch.id > b.id).limit(1)) is not None
    bank = b.bank
    statement_links.drop_for_batch(db, u, b.id)  # the answer given with this upload was a mistake, or is gone with it
    db.delete(b)
    db.flush()
    if acc is not None:
        if created and not _keeps_something_after(db, acc):
            account_delete.remove(db, u, acc, None, None, None)  # nothing is left in it: no operations to decide on
        else:
            if old:
                before = _legacy_before(db, acc, bank)
            _put_back(db, acc, {} if later else before, cp is not None)
    goals_svc.sync(db, u)  # money that went to a goal through these operations leaves the goal
    savings.sync(db, u)
    matching.sync(db, u)
    return seen


def _keeps_something_after(db: Session, acc: Account) -> bool:
    def any_of(stmt) -> bool:
        return db.scalar(stmt.limit(1)) is not None

    return (any_of(select(Transaction.id).where(Transaction.account_id == acc.id))
            or any_of(select(ImportBatch.id).where(ImportBatch.account_id == acc.id))
            or any_of(select(AccountCheckpoint.id).where(AccountCheckpoint.account_id == acc.id))
            or any_of(select(AccountShare.id).where(AccountShare.account_id == acc.id))
            or any_of(select(PlannedPayment.id).where(PlannedPayment.account_id == acc.id)))


def _legacy_before(db: Session, acc: Account, bank: str) -> dict:
    """An old import did not record the account's statement link before it. A link of this bank on an account that
    keeps no other import of this bank can only have come from imports of this bank: it is taken back, and the next
    statement of the card asks which account it goes to. Otherwise the link is left as it is."""
    if not (acc.statement_key or "").startswith(f"{bank}|"):
        return {}
    if db.scalar(select(ImportBatch.id).where(ImportBatch.account_id == acc.id, ImportBatch.bank == bank).limit(1)):
        return {}
    by_number = acc.number_mask is not None and acc.statement_key == f"{bank}|{acc.number_mask}"
    return {"key": None, "mask": None if by_number else acc.number_mask}


def _put_back(db: Session, acc: Account, before: dict, lost_checkpoint: bool) -> None:
    """The account stays: its statement link and its balance are again what they were without this import. `before` is
    empty when a later import of the account found it by that link: the link is theirs now and stays."""
    if "key" in before and not before.get("created"):
        acc.statement_key, acc.number_mask = before.get("key"), before.get("mask")
    elif before.get("created"):
        # the import created the account and the person kept it (renamed it, entered a balance, shared it ...):
        # it keeps their data but no longer catches this card's statements
        acc.statement_key, acc.number_mask = None, None
    if lost_checkpoint:
        last = db.scalar(select(AccountCheckpoint).where(AccountCheckpoint.account_id == acc.id)
                         .order_by(AccountCheckpoint.as_of.desc(), AccountCheckpoint.id.desc()).limit(1))
        acc.balance_minor = last.balance_minor if last is not None else 0
    db.flush()

