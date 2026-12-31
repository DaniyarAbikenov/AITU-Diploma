"""Operations."""
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import ApiError
from app.core.inputs import PathId
from app.core.security import current_user
from app.models import User
from app.schemas import (
    AttachOperationsIn,
    AttachOperationsOut,
    BulkCategorizeIn,
    ManualDuplicate,
    ManualDuplicateIn,
    MoveOperationsIn,
    Ok,
    RecategorizeIn,
    TransactionEditOut,
    TransactionIn,
    TransactionOut,
    TxGoalIn,
    TxHintIn,
    TxKindIn,
    TxTotalsOut,
)
from app.services import manual_match, operations

router = APIRouter(tags=["data"])


@router.get("/transactions/manual-duplicates", response_model=list[ManualDuplicate])
def manual_duplicates(u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Manual expenses that look like an operation of a statement (same account, amount, within two days): the person
    says whether it is one spending."""
    return [ManualDuplicate(manualId=str(m.id), importedId=str(i.id)) for m, i in manual_match.pairs(db, u)]


@router.post("/transactions/manual-duplicates/confirm", response_model=Ok)
def confirm_manual_duplicate(body: ManualDuplicateIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """One spending: the manual row is cancelled, the statement operation takes its category and note."""
    manual_match.confirm(db, u, body.manualId, body.importedId)
    return Ok()


@router.post("/transactions/manual-duplicates/dismiss", response_model=Ok)
def dismiss_manual_duplicate(body: ManualDuplicateIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Two different spendings: the pair is not offered again."""
    manual_match.dismiss(db, u, body.manualId, body.importedId)
    return Ok()


@router.post("/transactions/attach", response_model=AttachOperationsOut)
def attach_operations(body: AttachOperationsIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Give operations that have no account (their account was deleted) to one of the user's accounts."""
    return operations.attach_operations(db, u, body)


@router.get("/transactions/totals", response_model=TxTotalsOut)
def transaction_totals(date_from: date | None = None, date_to: date | None = None, account: PathId | None = None,
                       bank: str | None = Query(default=None, max_length=60), u: User = Depends(current_user),
                       db: Session = Depends(get_db)):
    """Income, spending and own moves of the operations GET /transactions lists with the same filters."""
    return operations.transaction_totals(db, u, date_from, date_to, account, bank)


def _parse_ids(raw: str | None) -> list[int] | None:
    if raw is None:
        return None
    try:
        found = [int(x) for x in raw.split(",") if x.strip()]
    except ValueError:
        raise ApiError(422, "ids: список чисел через запятую") from None
    if len(found) > 200 or any(not 1 <= n <= 2**53 for n in found):
        raise ApiError(422, "ids: не больше 200 номеров")
    return found


@router.get("/transactions", response_model=list[TransactionOut])
def transactions(date_from: date | None = None, date_to: date | None = None, category: str | None = None,
                 subcategory: str | None = Query(default=None, max_length=60),
                 account: PathId | None = None, unassigned: bool = False, bank: str | None = None, q: str | None = Query(default=None, max_length=200),
                 needs_review: bool | None = Query(default=None, description="true: only operations waiting for a category"),
                 voided: bool | None = Query(default=None, description="true: only cancelled, false: without them; omitted: all"),
                 kind: str | None = Query(default=None, max_length=30, description="income, expense, transfer_own... (the effective kind)"),
                 ids: str | None = Query(default=None, max_length=2000, description="comma-separated operation ids, at most 200"),
                 limit: int = Query(default=5000, ge=1, le=10000),
                 offset: int = Query(default=0, ge=0, le=10**9), u: User = Depends(current_user), db: Session = Depends(get_db)):
    picked = _parse_ids(ids)
    return operations.list_operations(db, u, date_from, date_to, category, subcategory, account, unassigned, bank, q, limit, offset,
                                      needs_review, voided, kind, picked)


@router.post("/transactions", response_model=TransactionOut, status_code=201)
def create_transaction(body: TransactionIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """A manual operation (cash, a purchase not imported yet). Negative amount = money out."""
    return operations.create_transaction(db, u, body)


@router.patch("/transactions/{tx_id}", response_model=TransactionOut)
def update_transaction(tx_id: PathId, body: RecategorizeIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Manual operations are edited directly. For an imported one the change is stored as a user correction
    (user_amount_minor, user_booked_on, user_note) next to the untouched original, with before/after history."""
    return operations.update_transaction(db, u, tx_id, body)


@router.post("/transactions/{tx_id}/hint", response_model=TransactionOut)
def answer_hint(tx_id: PathId, body: TxHintIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Accept the category most people choose for this merchant, or hide the hint («Не то»). Until accepted, the hint
    changes nothing: the category and every total stay. Accepted, it is the person's own choice (and their vote)."""
    return operations.answer_hint(db, u, tx_id, body)


@router.delete("/transactions/{tx_id}", response_model=Ok)
def delete_transaction(tx_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Manual operations are deleted. Imported ones cannot be: cancel them with POST /transactions/{id}/void.
    The imported side of a transfer stays and only loses its pair."""
    return operations.delete_transaction(db, u, tx_id)


@router.post("/transactions/{tx_id}/void", response_model=TransactionOut)
def void_transaction(tx_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Cancel an operation: it stays in the history but leaves every total, balance and forecast."""
    return operations.void_transaction(db, u, tx_id)


@router.post("/transactions/{tx_id}/restore", response_model=TransactionOut)
def restore_transaction(tx_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return operations.restore_transaction(db, u, tx_id)


@router.get("/transactions/{tx_id}/history", response_model=list[TransactionEditOut])
def transaction_history(tx_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return operations.transaction_history(db, u, tx_id)


@router.put("/transactions/{tx_id}/goal", response_model=TransactionOut)
def set_goal(tx_id: PathId, body: TxGoalIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Put a move between own accounts towards a goal, move it to another one or take it out. One transfer is
    counted once, whichever of its two sides is named."""
    return operations.set_goal(db, u, tx_id, body)


@router.patch("/transactions/{tx_id}/kind", response_model=TransactionOut)
def set_kind(tx_id: PathId, body: TxKindIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """The user's decision about the operation type (expense, income, own transfer, transfer to someone else).
    It is stored next to the imported original, which is not changed, and wins over automatic rules (FR-10, FR-17).
    saveRule applies it to every operation of the merchant and to future imports."""
    return operations.set_kind(db, u, tx_id, body)


@router.post("/transactions/bulk-categorize", response_model=Ok)
def bulk_categorize(body: BulkCategorizeIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Apply a category to every operation of a merchant and remember it as a rule for future imports."""
    return operations.bulk_categorize(db, u, body)


@router.post("/accounts/{account_id}/move-operations", response_model=Ok)
def move_operations(account_id: PathId, body: MoveOperationsIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Move every operation, import record and statement link of one account to another of the user's accounts
    (for a statement that went to the wrong account). Balances on dates (checkpoints) stay with the old account."""
    return operations.move_operations(db, u, account_id, body)
