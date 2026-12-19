"""The administrator's view of merchant default categories (SoT-016, services/merchant_hints.py).

The dashboard lists merchants where at least MIN_PEOPLE people chose a category other than the default and they are at
least `dissent` of the voters. The default is what the administrator decided, else the catalog seed, else what most
people chose. The administrator sets a category, or confirms the default; both leave the open list. Nothing here shows
who voted: only counters per merchant."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.catalog import CATEGORIES
from app.core.db import get_db
from app.core.errors import ApiError
from app.core.roles import ADMIN, audit, require
from app.models import MerchantAdminRule, MerchantVote, User
from app.schemas import InModel, Ok
from app.services import merchant_hints as mh

router = APIRouter(tags=["admin"])
MIN_PEOPLE = 5  # people who chose another category than the default (decision of the owner, 2026-12-19)
DISSENT = 0.3
NAMES = {c[0]: c[1] for c in CATEGORIES}


class ChoiceOut(BaseModel):
    categoryId: str
    name: str
    people: int


class MerchantDefaultOut(BaseModel):
    key: str
    defaultId: str
    defaultName: str
    defaultFrom: str  # admin | catalog | people
    decision: str | None = None  # set | keep, when the administrator has decided
    people: int  # everyone who voted for the merchant
    disagree: int  # of them, chose another category than the default
    disagreeShare: float
    choices: list[ChoiceOut]
    decidedAt: str | None = None


class MerchantDecisionIn(InModel):
    categoryId: str | None = None  # None: «Оставить как есть» (the current default is right)


def _name(c: str) -> str:
    return NAMES.get(c, c)


def _rows(db: Session, only: str | None = None) -> dict[str, list[tuple[str, int]]]:
    q = select(MerchantVote.key, MerchantVote.category_id, func.count()).where(MerchantVote.weight_milli > 0)
    if only is not None:
        q = q.where(MerchantVote.key == only)
    out: dict[str, list[tuple[str, int]]] = {}
    for k, cat, n in db.execute(q.group_by(MerchantVote.key, MerchantVote.category_id)):
        out.setdefault(k, []).append((cat, int(n)))
    return out


def _item(db: Session, k: str, rows: list[tuple[str, int]], rule: MerchantAdminRule | None) -> MerchantDefaultOut:
    ref, src = mh.reference(db, k, rows)
    total = sum(n for _, n in rows)
    dis = sum(n for c, n in rows if c != ref)
    return MerchantDefaultOut(
        key=k, defaultId=ref, defaultName=_name(ref), defaultFrom=src, decision=rule.decision if rule else None,
        people=total, disagree=dis, disagreeShare=round(dis / total, 2) if total else 0.0,
        choices=[ChoiceOut(categoryId=c, name=_name(c), people=n) for c, n in sorted(rows, key=lambda r: -r[1])],
        decidedAt=rule.decided_at.isoformat() if rule else None)


@router.get("/admin/merchant-defaults", response_model=list[MerchantDefaultOut])
def merchant_defaults(status: str = Query(default="open", pattern="^(open|decided)$"),
                      _: User = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    rules = {r.key: r for r in db.scalars(select(MerchantAdminRule))}
    if status == "decided":
        votes = _rows(db)
        out = [_item(db, k, votes.get(k, []), r) for k, r in rules.items()]
        return sorted(out, key=lambda i: i.decidedAt or "", reverse=True)
    out = [i for k, rows in _rows(db).items() if k not in rules
           for i in [_item(db, k, rows, None)] if i.disagree >= MIN_PEOPLE and i.disagreeShare >= DISSENT]
    return sorted(out, key=lambda i: (-i.disagree, i.key))


@router.put("/admin/merchant-defaults/{key}", response_model=MerchantDefaultOut)
def decide(key: str, body: MerchantDecisionIn, who: User = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    votes = _rows(db, key)
    if key not in votes and db.get(MerchantAdminRule, key) is None:
        raise ApiError(404, "Продавец не найден")
    cat = body.categoryId
    if cat is not None and cat not in mh.VOTABLE:
        raise ApiError(422, "Категория не подходит для продавца")
    rule = db.get(MerchantAdminRule, key)
    if cat is None:
        cat = mh.reference(db, key, votes.get(key, []))[0]
        decision = "keep"
    else:
        decision = "set"
    if rule is None:
        rule = MerchantAdminRule(key=key)
        db.add(rule)
    rule.category_id, rule.decision, rule.decided_by = cat, decision, who.id
    rule.decided_at = datetime.now(timezone.utc)
    audit(db, who, "merchant_default_set" if decision == "set" else "merchant_default_keep", None, f"{key} -> {cat}")
    db.commit()
    return _item(db, key, votes.get(key, []), rule)


@router.delete("/admin/merchant-defaults/{key}", response_model=Ok)
def revoke(key: str, who: User = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    rule = db.get(MerchantAdminRule, key)
    if rule is None:
        raise ApiError(404, "Решения нет")
    db.delete(rule)
    audit(db, who, "merchant_default_revoke", None, key)
    db.commit()
    return Ok()
