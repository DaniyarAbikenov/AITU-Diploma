"""Sharing monthly numbers for the forecast model: off by default, shown before it is agreed to, withdrawn at once."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import ApiError
from app.core.security import current_session, current_user
from app.models import User
from app.services import research_share as rs

router = APIRouter(tags=["research"])


class ResearchRowOut(BaseModel):
    month: str
    incomeBand: str
    spendPct: int | None
    shares: dict[str, int]
    err30: float | None
    err60: float | None
    err90: float | None
    banks: int
    historyMonths: int


class ResearchStatusOut(BaseModel):
    on: bool
    consentAt: str | None
    consentVersion: str | None
    currentVersion: str
    available: bool
    months: int
    lastAt: str | None


class ResearchPreviewOut(BaseModel):
    row: ResearchRowOut | None


class ResearchRowsOut(BaseModel):
    rows: list[ResearchRowOut]


class ResearchForgetOut(BaseModel):
    deleted: int


def _own(u: User, session) -> None:
    if session.impersonator_id:
        raise ApiError(403, "Согласие даёт только сам человек")
    if not rs.eligible(u):
        raise ApiError(403, "Для этого аккаунта передача недоступна")


@router.get("/research-share", response_model=ResearchStatusOut)
def research_status(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return rs.status(db, u)


@router.get("/research-share/preview", response_model=ResearchPreviewOut)
def research_preview(u: User = Depends(current_user), db: Session = Depends(get_db)):
    """The newest month on the person's own numbers, before anything is agreed to or stored."""
    row = rs.preview(db, u) if rs.eligible(u) else None
    return {"row": rs.public(row) if row else None}


@router.get("/research-share/rows", response_model=ResearchRowsOut)
def research_rows(u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Everything that was passed on, as stored."""
    return {"rows": [rs.public(r) for r in rs.rows_of(db, u)]}


@router.post("/research-share", response_model=ResearchStatusOut, status_code=201)
def research_agree(u: User = Depends(current_user), session=Depends(current_session), db: Session = Depends(get_db)):
    _own(u, session)
    if not rs.active(u):
        rs.give_consent(db, u)
    return rs.status(db, u)


@router.delete("/research-share", response_model=ResearchForgetOut)
def research_withdraw(u: User = Depends(current_user), session=Depends(current_session), db: Session = Depends(get_db)):
    """Withdraw: the rows are deleted now, the key dropped, sharing is off."""
    if session.impersonator_id:
        raise ApiError(403, "Согласие отзывает только сам человек")
    return {"deleted": rs.forget(db, u)}
