"""The catalogue of life and money scenarios: search and filters happen on the client, the calculation here."""
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import Field
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import ApiError
from app.core.security import current_user
from app.insights.snapshot import Snapshot
from app.models import ScenarioEntry, User
from app.scenario_catalog import calc, loader, service, tree
from app.stress import service as stress
from app.schemas import InModel

router = APIRouter(tags=["scenario-catalog"])


class RunIn(InModel):
    params: dict[str, float | int | None] = {}
    currency: Literal["KZT", "USD", "EUR", "RUB"] | None = None  # the currency of the money amounts
    incomeId: str | None = Field(default=None, max_length=20)  # a salary scenario about one income source
    accountId: str | None = Field(default=None, max_length=20)  # a scenario about one account
    tags: list[str] = Field(default=[], max_length=40)  # conditions the person marked as theirs


class CompareItem(RunIn):
    id: str = Field(max_length=80)


class CompareIn(InModel):
    items: list[CompareItem] = Field(min_length=2, max_length=6)
    tags: list[str] = Field(default=[], max_length=40)


def _req(b: RunIn, extra_tags: list[str] | None = None) -> service.Request:
    return service.Request(b.params, b.currency, b.incomeId, b.accountId, list({*b.tags, *(extra_tags or [])}))


def _rec(db: Session, sid: str) -> ScenarioEntry:
    rec = db.get(ScenarioEntry, sid)
    if rec is None or rec.source != loader.SOURCE or not rec.active:
        raise ApiError(404, "Такого сценария нет")
    return rec


@router.get("/scenarios/catalog")
def catalog(u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Every active record without the calculation details, the categories with their notes and the profile tags
    (`auto`: the app sets them from the person's data, see `/scenarios/catalog/profile`)."""
    return service.listing(db)


@router.get("/scenarios/catalog/profile")
def profile(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return {"autoTags": service.auto_tags(Snapshot(db, u))}


@router.get("/scenarios/catalog/{sid}")
def one(sid: str, currency: Literal["KZT", "USD", "EUR", "RUB"] = "KZT", accountId: str | None = Query(default=None, max_length=20),
        u: User = Depends(current_user), db: Session = Depends(get_db)):
    """The scenario with its parameters; the starting values come from the person's own data in `currency`."""
    out = service.detail(db, sid, Snapshot(db, u), currency, accountId)
    if out is None:
        raise ApiError(404, "Такого сценария нет")
    return out


@router.post("/scenarios/catalog/{sid}/run")
def run(sid: str, body: RunIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Runs the scenario on the person's data with the values they typed; the amounts are theirs, none comes from the catalogue."""
    rec = _rec(db, sid)
    try:
        return service.run(Snapshot(db, u), rec, _req(body))
    except calc.ParamError as err:
        raise ApiError(422, str(err)) from None


class TreeIn(RunIn):
    shockId: str = Field(max_length=80)
    inputs: dict[str, float | None] = Field(default={}, max_length=12)  # amounts only the person knows (tree.INPUTS)
    depth: int = Field(default=3, ge=1, le=4)
    path: list[str] | None = Field(default=None, max_length=4)  # moves of the picked node; none: the best path
    starts: dict[str, int] = Field(default={}, max_length=12)  # move → month it starts (1 = this one)


@router.post("/scenarios/tree")
def decision_tree(body: TreeIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """A shock from the catalogue and the moves the person's own resources allow, as a tree; one path month by month."""
    rec = _rec(db, body.shockId)
    try:
        return tree.build(Snapshot(db, u), rec, _req(body), body.inputs, body.depth, body.path, body.starts)
    except calc.ParamError as err:
        raise ApiError(422, str(err)) from None


@router.post("/scenarios/compare")
def compare(body: CompareIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Several scenarios one by one and together against the base."""
    items = [(_rec(db, i.id), _req(i, body.tags)) for i in body.items]
    try:
        return service.compare(db, Snapshot(db, u), items)
    except calc.ParamError as err:
        raise ApiError(422, str(err)) from None


@router.get("/fx-position")
def fx_position_view(u: User = Depends(current_user), db: Session = Depends(get_db)):
    """The net foreign-currency position in tenge: what a move of the rate does to the money, income and payments."""
    from app.services import fx_position

    s = Snapshot(db, u)
    return fx_position.public(s, stress.expected_of(s))
