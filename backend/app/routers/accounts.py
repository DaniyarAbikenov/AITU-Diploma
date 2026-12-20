"""Accounts and their balances on dates."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.inputs import PathId
from app.core.security import current_user
from app.models import (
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
from app.services import account_edit

router = APIRouter(tags=["data"])

@router.get("/accounts", response_model=list[AccountOut])
def accounts(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return account_edit.list_accounts(db, u)


@router.post("/accounts", response_model=AccountOut, status_code=201)
def create_account(body: AccountIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """An account the user adds by hand (for example cash). It is confirmed by definition."""
    return account_edit.create_account(db, u, body)


@router.patch("/accounts/{account_id}", response_model=AccountOut)
def update_account(account_id: PathId, body: AccountPatch, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return account_edit.update_account(db, u, account_id, body)


@router.get("/accounts/{account_id}/usage", response_model=AccountUsageOut)
def account_usage(account_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """What is tied to the account: shown before deleting it."""
    return account_edit.account_usage(db, u, account_id)


@router.delete("/accounts/{account_id}", response_model=AccountDeleteOut)
def delete_account(account_id: PathId, operations: str | None = Query(default=None, max_length=10),
                   moveTo: PathId | None = None, confirmCount: int | None = Query(default=None, ge=0, le=10**7),
                   u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Delete an account. With no operations nothing else is needed. With operations `operations` says what to do:
    `detach` (they stay without an account), `move` (to `moveTo`, same currency) or `delete` (they go with the
    account; `confirmCount` must equal their number)."""
    return account_edit.delete_account(db, u, account_id, operations, moveTo, confirmCount)


@router.get("/accounts/{account_id}/checkpoints", response_model=list[CheckpointOut])
def checkpoints(account_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return account_edit.list_checkpoints(db, u, account_id)


@router.post("/accounts/{account_id}/checkpoints", response_model=AccountOut, status_code=201)
def add_checkpoint(account_id: PathId, body: CheckpointIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Record a known balance on a date (FR-12). The balance is what the user or the statement header says,
    never a sum of operations. Saving it also confirms the account."""
    return account_edit.add_checkpoint(db, u, account_id, body)
