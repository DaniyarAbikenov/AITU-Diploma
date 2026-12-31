"""A spending the person typed in by hand and the same spending later loaded from a statement are two rows, so the money
is counted twice. Nothing is merged on its own: the pair is offered ("это одна и та же трата?") and the person decides.

A pair is: the same account and currency, the same amount, the dates at most two days apart, the manual expense is
still in force and neither side is a move between own accounts. An operation takes part in one pair only: when several
fit, the closest dates win. Confirming cancels the manual row (it stays in history, as after "Отменить расход") and
gives the statement operation the category and note the person had chosen."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.models import ManualDuplicateDismissal, Transaction, User
from app.services import accounts as acc_svc
from app.services import operations
from app.services.operations import edit_view, own_operation, record_edit

DAYS = 2


def _open(db: Session, u: User, source: str) -> list[Transaction]:
    return list(db.scalars(select(Transaction).where(
        Transaction.user_id == u.id, Transaction.source == source, Transaction.voided.is_(False),
        Transaction.account_id.is_not(None), Transaction.transfer_group.is_(None), Transaction.internal.is_(False),
        acc_svc.eff_amount < 0, acc_svc.is_cashflow()).order_by(Transaction.id)))


def pairs(db: Session, u: User) -> list[tuple[Transaction, Transaction]]:
    manual, imported = _open(db, u, "manual"), _open(db, u, "import")
    if not manual or not imported:
        return []
    no = {(d.manual_id, d.imported_id) for d in db.scalars(
        select(ManualDuplicateDismissal).where(ManualDuplicateDismissal.user_id == u.id))}
    fits = []
    for m in manual:
        for i in imported:
            gap = abs((acc_svc.tx_date(m) - acc_svc.tx_date(i)).days)
            if (i.account_id == m.account_id and i.currency == m.currency and acc_svc.tx_amount(i) == acc_svc.tx_amount(m)
                    and gap <= DAYS and (m.id, i.id) not in no):
                fits.append((gap, m.id, i.id, m, i))
    out, used_m, used_i = [], set(), set()
    for _, mid, iid, m, i in sorted(fits, key=lambda x: x[:3]):
        if mid not in used_m and iid not in used_i:
            used_m.add(mid)
            used_i.add(iid)
            out.append((m, i))
    return sorted(out, key=lambda p: p[0].id)


def _pair(db: Session, u: User, manual_id: str, imported_id: str) -> tuple[Transaction, Transaction]:
    m = own_operation(db, u, int(manual_id)) if manual_id.isdigit() else None
    i = own_operation(db, u, int(imported_id)) if imported_id.isdigit() else None
    if m is None or i is None or (m.id, i.id) not in {(a.id, b.id) for a, b in pairs(db, u)}:
        raise ApiError(409, "Эта пара уже не подходит: проверьте операции ещё раз")
    return m, i


def confirm(db: Session, u: User, manual_id: str, imported_id: str) -> None:
    m, i = _pair(db, u, manual_id, imported_id)
    before = edit_view(i)
    if i.category_source != "user":
        i.category_id, i.category_source, i.needs_review, i.review_reason = m.category_id, "user", False, None
    if m.user_note and not i.user_note:
        i.user_note = m.user_note
    if edit_view(i) != before:
        record_edit(db, i, "update", before)
    operations.void_transaction(db, u, m.id)  # commits


def dismiss(db: Session, u: User, manual_id: str, imported_id: str) -> None:
    m, i = _pair(db, u, manual_id, imported_id)
    db.add(ManualDuplicateDismissal(user_id=u.id, manual_id=m.id, imported_id=i.id))
    db.commit()
