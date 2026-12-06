"""Cushion in months, one-button stress scenarios, debt payoff plans and the liquidity of property (the assets themselves are in routers/assets.py)."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import ApiError
from app.core.money import to_minor
from app.core.security import current_user
from app.insights.snapshot import Snapshot
from app.models import User
from app.stress import config, service

router = APIRouter(tags=["stress"])


@router.get("/assets/options")
def asset_options(u: User = Depends(current_user), db: Session = Depends(get_db)):
    """How each item could be turned into money: sell, rent out (realty), earn on a car. Variants with stated
    assumptions and what to check, never advice."""
    return service.asset_options(Snapshot(db, u))


@router.get("/cushion")
def cushion(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return service.cushion(Snapshot(db, u))


@router.get("/stress/scenarios")
def scenarios(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return service.scenarios_public(db)


@router.get("/stress/scenarios/{sc_id}")
def run_scenario(sc_id: str, u: User = Depends(current_user), db: Session = Depends(get_db)):
    sc = config.scenario(db, sc_id)
    if sc is None:
        raise ApiError(404, "Такого сценария нет")
    return service.run_scenario(Snapshot(db, u), sc)


@router.get("/debts/plan")
def debt_plan(extra: float = Query(default=0, ge=0, le=1e10), u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Avalanche and snowball plans against paying only the minimum; `extra` is an additional monthly amount in tenge."""
    return service.debt_plan(Snapshot(db, u), to_minor(extra))
