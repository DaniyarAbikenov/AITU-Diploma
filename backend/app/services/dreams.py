"""Dreams: a wish made of stages that are ordinary goals, in order (docs/design/future-planning.md, slice 2).

A stage's date is the goal's own: `goals.outlook` at the pace of the goal (SoT-013) and `goals.reach` at a pace that is
`SLOWER` of it, the far end of the range. There is no date of the dream of its own: the dream is reached when its last
stage is. No money is moved here and nothing is stored but the grouping and the person's words."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import as_of
from app.core.errors import ApiError
from app.core.inputs import parse_id
from app.core.money import to_major
from app.models import Dream, Goal, User
from app.schemas import DreamIn, DreamOut, DreamPatch, DreamStageOut, Ok
from app.services import goals as goal_svc
from app.services.plan_items import own

SLOWER = 0.7  # the far end of the range: the pace falls by 30 %


def _why(value: str | None) -> str | None:
    return (value or "").strip() or None


def _stage(db: Session, u: User, g: Goal) -> DreamStageOut:
    today = as_of(u)
    o = goal_svc.outlook(db, g, today)
    far = goal_svc.reach(g.target_minor, o.saved_minor, round(o.pace_minor * SLOWER), g.deadline, today)["eta_month"]
    return DreamStageOut(goalId=str(g.id), stage=g.stage or 0, name=g.name, target=to_major(g.target_minor),
                         saved=to_major(o.saved_minor), deadline=g.deadline, reached=o.reached,
                         etaFrom=o.eta_month, etaTo=far)


def out(db: Session, u: User, d: Dream, personal: bool) -> DreamOut:
    goals = list(db.scalars(select(Goal).where(Goal.dream_id == d.id).order_by(Goal.stage, Goal.id)))
    stages = [_stage(db, u, g) for g in goals]
    open_ = [s for s in stages if not s.reached]
    pick = lambda key: None if not open_ or any(getattr(s, key) is None for s in open_) else max(getattr(s, key) for s in open_)  # noqa: E731
    return DreamOut(id=str(d.id), name=d.name, why=d.why if personal else None, stages=stages,
                    etaFrom=pick("etaFrom"), etaTo=pick("etaTo"), reached=bool(stages) and not open_)


def list_dreams(db: Session, u: User, personal: bool) -> list[DreamOut]:
    return [out(db, u, d, personal) for d in db.scalars(select(Dream).where(Dream.user_id == u.id).order_by(Dream.id))]


def add(db: Session, u: User, body: DreamIn) -> DreamOut:
    d = Dream(user_id=u.id, name=body.name.strip(), why=_why(body.why))
    db.add(d)
    db.commit()
    return out(db, u, d, True)


def update(db: Session, u: User, personal: bool, dream_id: int, body: DreamPatch) -> DreamOut:
    d = own(db, Dream, dream_id, u, "Мечта")
    if body.name is not None:
        d.name = body.name.strip() or d.name
    if "why" in body.model_fields_set:
        d.why = _why(body.why)
    db.commit()
    return out(db, u, d, personal)


def remove(db: Session, u: User, dream_id: int) -> Ok:
    """The stages stay as ordinary goals: deleting a wish deletes no saved money."""
    d = own(db, Dream, dream_id, u, "Мечта")
    for g in db.scalars(select(Goal).where(Goal.dream_id == d.id)):
        g.dream_id = g.stage = None
    db.flush()
    db.delete(d)
    db.commit()
    return Ok()


def attach(db: Session, u: User, personal: bool, dream_id: int, goal_id: str) -> DreamOut:
    d = own(db, Dream, dream_id, u, "Мечта")
    g = own(db, Goal, parse_id(goal_id), u, "Цель")
    if g.dream_id is not None and g.dream_id != d.id:
        raise ApiError(409, "Эта цель уже этап другой мечты")
    if g.planned_id is not None:
        raise ApiError(409, "Копилка платежа не может быть этапом мечты")
    if g.dream_id is None:
        g.dream_id = d.id
        g.stage = (db.scalar(select(func.max(Goal.stage)).where(Goal.dream_id == d.id)) or 0) + 1
    db.commit()
    return out(db, u, d, personal)


def detach(db: Session, u: User, personal: bool, dream_id: int, goal_id: int) -> DreamOut:
    d = own(db, Dream, dream_id, u, "Мечта")
    g = own(db, Goal, goal_id, u, "Цель")
    if g.dream_id == d.id:
        g.dream_id = g.stage = None
        db.commit()
    return out(db, u, d, personal)
