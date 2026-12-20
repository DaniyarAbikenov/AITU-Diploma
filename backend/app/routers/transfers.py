"""Moves between the user's own accounts."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import current_user
from app.models import User
from app.schemas import LinkIn, TransactionOut, TransferCandidate, TransferIn, TransferPairIn
from app.services import transfer_edit

router = APIRouter(tags=["data"])


@router.post("/transfers", response_model=list[TransactionOut], status_code=201)
def create_transfer(body: TransferIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Both legs are written in one commit. The source must hold enough available money (frozen money is not)."""
    return transfer_edit.create_transfer(db, u, body)


@router.get("/transfers/candidates", response_model=list[TransferCandidate])
def candidates(u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Outgoing operations with more than one possible incoming twin: the user confirms which pair is the transfer."""
    return transfer_edit.candidates(db, u)


@router.post("/transfers/pair", response_model=list[TransactionOut])
def pair_with_account(body: TransferPairIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Say which account is on the other side of an operation: link the matching operation there, or record it
    by hand when the user asks (no statement for that account)."""
    return transfer_edit.pair_with_account(db, u, body)


@router.post("/transfers/link", response_model=list[TransactionOut])
def link(body: LinkIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Confirm that two operations are one transfer between own accounts (sets both as transfers, links them)."""
    return transfer_edit.link(db, u, body)
