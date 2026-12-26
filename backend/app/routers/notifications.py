"""The notification centre (services/notifications.py): the list with its unread count, and «read»."""
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import current_user
from app.models import User
from app.schemas import InModel
from app.services import notifications as svc

router = APIRouter(prefix="/notifications", tags=["notifications"])


class NotificationOut(BaseModel):
    id: str
    kind: Literal["payment_due", "payment_late", "planned_due", "insight", "review", "import", "gap_ahead", "income_ends", "weekly", "budget", "unusual"]
    level: Literal["danger", "warn", "info"]
    date: str
    target: str
    read: bool
    facts: dict


class NotificationsOut(BaseModel):
    items: list[NotificationOut]
    unread: int


class ReadIn(InModel):
    """ids: the notifications to mark read; null marks every current one."""
    ids: list[str] | None = Field(default=None, max_length=200)


def _out(u: User, items: list[svc.Item]) -> NotificationsOut:
    read = svc.read_ids(u)
    out = [NotificationOut(id=i.id, kind=i.kind, level=i.level, date=i.date, target=i.target, read=i.id in read,
                           facts=i.facts) for i in items]
    return NotificationsOut(items=out, unread=sum(not n.read for n in out))


@router.get("", response_model=NotificationsOut)
def notifications(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return _out(u, svc.build(db, u))


@router.post("/read", response_model=NotificationsOut)
def read_notifications(body: ReadIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    items = svc.build(db, u)
    svc.mark_read(u, items, body.ids)
    db.commit()
    return _out(u, items)
