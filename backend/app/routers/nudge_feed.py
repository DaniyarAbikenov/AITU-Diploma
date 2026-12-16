"""The savings stream of the notification centre and «План на зарплату» (services/nudge_feed, payday_plan)."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.money import to_major
from app.core.security import current_user
from app.insights.snapshot import Snapshot
from app.models import AssistantMessage, User
from app.schemas import (FeedOut, MessageActionIn, MessageOut, NudgesIn, Ok, PaydayApplyIn, PaydayOut)
from app.services import nudge_feed, payday_plan

router = APIRouter(prefix="/assistant", tags=["assistant"])


def _out(m: AssistantMessage) -> MessageOut:
    return MessageOut(id=str(m.id), kind=m.kind, level=m.level, facts=m.facts, status=m.status,
                      createdAt=m.created_at.date().isoformat())


def _feed(db: Session, u: User) -> FeedOut:
    items = nudge_feed.messages(db, u)
    return FeedOut(enabled=nudge_feed.enabled(db, u), items=[_out(m) for m in items],
                   unread=sum(1 for m in items if m.status == "unread"))


@router.get("/messages", response_model=FeedOut)
def messages(u: User = Depends(current_user), db: Session = Depends(get_db)):
    nudge_feed.generate(db, u)
    return _feed(db, u)


@router.post("/messages/{message_id}/actions", response_model=FeedOut)
def message_action(message_id: int, body: MessageActionIn, u: User = Depends(current_user),
                   db: Session = Depends(get_db)):
    nudge_feed.act(db, u, message_id, body.action, body.plannedId, body.amount)
    db.commit()
    return _feed(db, u)


@router.put("/nudges", response_model=FeedOut)
def set_nudges(body: NudgesIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """The person's own switch of the savings reminders."""
    u.insight_settings = {**(u.insight_settings or {}), "assistant": body.enabled}
    db.commit()
    nudge_feed.generate(db, u)
    return _feed(db, u)


@router.get("/plan", response_model=PaydayOut)
def plan(u: User = Depends(current_user), db: Session = Depends(get_db)):
    if not nudge_feed.enabled(db, u):
        return PaydayOut(status="off")
    built = payday_plan.build(Snapshot(db, u))
    done = "payout" in built and nudge_feed.applied(db, u, built["payout"]["date"])
    return PaydayOut(**payday_plan.out(built), applied=done)


@router.post("/plan/apply", response_model=Ok)
def apply(body: PaydayApplyIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    nudge_feed.apply_plan(db, u, [(x.type, x.id, x.amount) for x in body.lines], body.suggested)
    db.commit()
    return Ok()
