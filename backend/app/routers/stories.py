"""«Итоги месяца» как сторис (services/month_story.py)."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import current_user
from app.models import User
from app.schemas import MonthStoryOut, Ok, StoryBannerOut, StorySeenIn
from app.services import month_story
from app.services.features import gate

router = APIRouter(prefix="/stories", tags=["stories"], dependencies=[Depends(gate("month_story"))])


@router.get("/month", response_model=MonthStoryOut)
def month(month: str = Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$"), u: User = Depends(current_user),
          db: Session = Depends(get_db)):
    return month_story.build(db, u, month)


@router.get("/banner", response_model=StoryBannerOut)
def banner(u: User = Depends(current_user), db: Session = Depends(get_db)):
    """The month the «Итоги … готовы» plaque offers on the overview, or none."""
    return StoryBannerOut(period=month_story.banner(db, u))


@router.post("/month/seen", response_model=Ok)
def seen(body: StorySeenIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    month_story.seen(db, u, body.period, body.completed)
    db.commit()
    return Ok()
