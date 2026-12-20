"""Planned one-off and yearly items and their payment."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.inputs import PathId
from app.core.security import current_user
from app.models import User
from app.schemas import Ok, PlannedPaymentIn, PlannedPaymentOut, PlannedPaymentPatch, SettleIn
from app.services import planned_edit

router = APIRouter(tags=["planning"])


@router.get("/planned-payments", response_model=list[PlannedPaymentOut])
def planned(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return planned_edit.list_planned(db, u)


@router.post("/planned-payments", response_model=PlannedPaymentOut, status_code=201)
def add_planned(body: PlannedPaymentIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return planned_edit.add_planned(db, u, body)


@router.patch("/planned-payments/{pid}", response_model=PlannedPaymentOut)
def update_planned(pid: PathId, body: PlannedPaymentPatch, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return planned_edit.update_planned(db, u, pid, body)


@router.delete("/planned-payments/{pid}", response_model=Ok)
def delete_planned(pid: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Deletes the plan item and its payment links. The actual operations stay."""
    return planned_edit.delete_planned(db, u, pid)


@router.post("/planned-payments/{pid}/settle", response_model=PlannedPaymentOut)
def settle(pid: PathId, body: SettleIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Mark as paid (fully or partly). With transactionId an existing operation is linked and nothing new is booked,
    so the money is never counted twice. Without it one manual operation is created for the paid amount."""
    return planned_edit.settle(db, u, pid, body)
