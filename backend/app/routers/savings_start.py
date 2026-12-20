"""«С чего начать экономить» (services/savings_start). Nothing here moves money."""
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import Field
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.inputs import PathId
from app.core.money import to_minor
from app.core.security import current_user
from app.deps import documented, gate
from app.insights.snapshot import Snapshot
from app.models import SpendGroup, SpendTarget, User
from app.schemas import InModel, Ok
from app.schemas.calculated import GroupIdOut, SavingsStartOut, XpOut
from app.services import savings_start as svc

router = APIRouter(tags=["planning"], prefix="/savings-start", dependencies=[Depends(gate("savings_start"))])
Key = Field(min_length=1, max_length=120)


class StepIn(InModel):
    id: str = Field(min_length=1, max_length=40)


class TargetIn(InModel):
    kind: Literal["place", "group", "category"]
    ref: str = Key
    limit: float = Field(gt=0, le=1e9)


class SubscriptionDecisionIn(InModel):
    key: str = Key
    decision: Literal["keep", "cancel", "not"] | None


class MergeIn(InModel):
    keys: list[str] = Field(min_length=1, max_length=20)
    into: str = Key
    label: str | None = Field(default=None, max_length=80)


class HideIn(InModel):
    keys: list[str] = Field(min_length=1, max_length=20)


class GroupIn(InModel):
    label: str = Field(min_length=1, max_length=80)
    keys: list[str] = Field(min_length=1, max_length=40)


@router.get("", response_model=None, responses=documented(SavingsStartOut))
def show(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return svc.overview(Snapshot(db, user))


@router.post("/done", response_model=XpOut)
def done(body: StepIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """The weekly look is taken on the person's word; the other steps are read from the data."""
    return {"xp": svc.settle(db, user, said="weekly" if body.id == "weekly" else None)}


@router.post("/skip", response_model=Ok)
def skip(body: StepIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> Ok:
    svc.skip(db, user, body.id)
    return Ok()


class WeeklyIn(InModel):
    on: bool


@router.put("/weekly", response_model=Ok)
def weekly(body: WeeklyIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> Ok:
    svc.set_weekly(db, user, body.on)
    return Ok()


@router.put("/target", response_model=XpOut)
def target(body: TargetIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    svc.set_target(db, user, body.kind, body.ref, to_minor(body.limit))
    return {"xp": svc.settle(db, user)}


@router.delete("/targets/{spend_target_id}", response_model=Ok)
def untarget(spend_target_id: PathId, user: User = Depends(current_user), db: Session = Depends(get_db)) -> Ok:
    svc.drop(db, user, SpendTarget, spend_target_id)
    return Ok()


@router.put("/subscription", response_model=XpOut)
def subscription(body: SubscriptionDecisionIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    svc.decide(db, user, body.key, body.decision)
    return {"xp": svc.settle(db, user)}


@router.put("/merge", response_model=Ok)
def merge(body: MergeIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> Ok:
    svc.alias(db, user, body.keys, body.into, body.label)
    return Ok()


@router.put("/hide", response_model=Ok)
def hide(body: HideIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> Ok:
    svc.alias(db, user, body.keys, svc.HIDDEN, None)
    return Ok()


@router.post("/groups", response_model=GroupIdOut)
def group(body: GroupIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return {"id": svc.add_group(db, user, body.label, body.keys)}


@router.delete("/groups/{group_id}", response_model=Ok)
def ungroup(group_id: PathId, user: User = Depends(current_user), db: Session = Depends(get_db)) -> Ok:
    svc.drop(db, user, SpendGroup, group_id)
    return Ok()
