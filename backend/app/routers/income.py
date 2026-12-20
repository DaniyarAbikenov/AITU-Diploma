"""Income sources and their receipts."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.inputs import PathId
from app.core.security import current_user
from app.models import (
    User,
)
from app.schemas import (
    IncomeSourceIn,
    IncomeSourceOut,
    IncomeSourcePatch,
    LateAnswerIn,
    LinkCandidatesOut,
    Ok,
    PickReceiptIn,
)
from app.services import income_edit

router = APIRouter(tags=["planning"])

@router.get("/income-sources", response_model=list[IncomeSourceOut])
def income_sources(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return income_edit.list_income_sources(db, u)


@router.post("/income-sources", response_model=IncomeSourceOut, status_code=201)
def add_income(body: IncomeSourceIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """A payout the user enters (for example the second salary payment of the month). Confirmed by definition."""
    return income_edit.add_income(db, u, body)


@router.patch("/income-sources/{inc_id}", response_model=IncomeSourceOut)
def update_income(inc_id: PathId, body: IncomeSourcePatch, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return income_edit.update_income(db, u, inc_id, body)


@router.post("/income-sources/{inc_id}/late", response_model=IncomeSourceOut)
def answer_late(inc_id: PathId, body: LateAnswerIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """The answer to «the payout did not come»: only the user takes an income out of the limit, never the app."""
    return income_edit.answer_late(db, u, inc_id, body)


@router.delete("/income-sources/{inc_id}", response_model=Ok)
def delete_income(inc_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return income_edit.delete_income(db, u, inc_id)


@router.get("/income-sources/{inc_id}/receipt-candidates", response_model=LinkCandidatesOut)
def receipt_candidates(inc_id: PathId, q: str | None = Query(default=None, max_length=200),
                       limit: int = Query(default=20, ge=1, le=100), offset: int = Query(default=0, ge=0, le=10**9),
                       u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Income operations the user can pick as this payout, newest first; `q` is a mask without the length limit."""
    return income_edit.receipt_candidates(db, u, inc_id, q, limit, offset)


@router.post("/income-sources/{inc_id}/receipts", response_model=IncomeSourceOut, status_code=201)
def pick_receipt(inc_id: PathId, body: PickReceiptIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """This existing operation is that payout; nothing new is booked. A link to another payout moves here."""
    return income_edit.pick_receipt(db, u, inc_id, body)


@router.delete("/income-sources/{inc_id}/receipts/{tx_id}", response_model=IncomeSourceOut)
def unlink_receipt(inc_id: PathId, tx_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return income_edit.unlink_receipt(db, u, inc_id, tx_id)
