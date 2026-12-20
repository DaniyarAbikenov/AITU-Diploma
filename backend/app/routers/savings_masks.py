"""Savings top-ups counted as spending."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.inputs import PathId
from app.core.security import current_user
from app.models import (
    User,
)
from app.schemas import (
    SavingsMaskIn,
    SavingsMaskOut,
)
from app.services import savings_mask_edit

router = APIRouter(tags=["planning"])

@router.get("/savings-masks", response_model=list[SavingsMaskOut])
def savings_masks(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return savings_mask_edit.list_savings_masks(db, u)


@router.post("/savings-masks", response_model=list[SavingsMaskOut], status_code=201)
def add_savings_mask(body: SavingsMaskIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Outgoing operations whose description matches are top-ups of savings and count as spending."""
    return savings_mask_edit.add_savings_mask(db, u, body)


@router.delete("/savings-masks/{mask_id}", response_model=list[SavingsMaskOut])
def delete_savings_mask(mask_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return savings_mask_edit.delete_savings_mask(db, u, mask_id)
