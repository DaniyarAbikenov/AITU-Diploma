"""Overview plan, everyday needs and the user's rules for splitting a payout. Nothing here moves money."""
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import Field
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import ApiError
from app.core.inputs import Month, PathId
from app.core.money import to_minor
from app.core.security import current_user
from app.deps import documented
from app.insights.snapshot import Snapshot
from app.models import User
from app.schemas import InModel, Ok
from app.schemas.calculated import AllocationRuleOut, IncomeAllocationsOut, MoneyPlanOut, PlanBasisOut, SpendCheckOut
from app.services import allocations, plan_edit, plan_view, spend_check

router = APIRouter(tags=["planning"])


class NeedIn(InModel):
    name: str = Field(min_length=1, max_length=80)
    amount: float = Field(gt=0, le=1e9)
    period: Literal["day", "month"] = "day"
    coveredBy: str | None = Field(default=None, pattern=r"^(ob|pl)_[0-9]{1,15}$")


class StrategyIn(InModel):
    strategy: Literal["save", "normal", "max"] | None


class AllocationRuleIn(InModel):
    name: str = Field(min_length=1, max_length=80)
    kind: Literal["tax", "reserve", "goals"]
    mode: Literal["percent", "fixed"]
    value: float = Field(gt=0, le=1e9)


@router.get("/money-plan", responses=documented(MoneyPlanOut))
def money_plan(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return plan_view.money_plan(db, u)


@router.get("/money-plan/spend-check", responses=documented(SpendCheckOut))
def spend_check_(amount: float = Query(gt=0, le=1e9), u: User = Depends(current_user), db: Session = Depends(get_db)):
    """«Могу ли я потратить»: the amount today against the daily limit. Reads only, changes nothing."""
    out = spend_check.check(Snapshot(db, u), to_minor(amount))
    if out is None:
        raise ApiError(409, "Сумму на день не посчитать: нет текущего счёта с известным остатком.", code="no_limit")
    return out


class WindfallIn(InModel):
    transactionId: str = Field(max_length=20)
    include: bool


@router.put("/money-plan/strategy", response_model=Ok)
def put_strategy(body: StrategyIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """The strategy the user picked; null = none. It changes no figure: the paces are computed the same either way."""
    plan_edit.set_strategy(db, u, body.strategy)
    return Ok()


@router.put("/money-plan/windfall", response_model=Ok)
def put_windfall(body: WindfallIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """A big one-off income: take all of it into the daily limit, or keep a part aside until a decision again."""
    plan_edit.set_windfall(db, u, body.transactionId, body.include)
    return Ok()


@router.post("/refresh", response_model=Ok)
def refresh(u: User = Depends(current_user)):
    """«Обновить данные»: the answers kept for this person are dropped (the middleware does it after any write), so the
    next read of the limit, the forecast and the cards is calculated again. It changes nothing in the data."""
    return Ok()


@router.get("/profile/basis", responses=documented(PlanBasisOut))
def profile_basis(month: Month | None = None, u: User = Depends(current_user),
                  db: Session = Depends(get_db)):
    """How essential expenses and planned income of a month are computed, item by item."""
    return plan_view.profile_basis(db, u, month)


@router.post("/daily-needs", status_code=201, response_model=Ok)
def add_need(body: NeedIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    plan_edit.add_need(db, u, body.name, body.amount, body.period, body.coveredBy)
    return Ok()


@router.put("/daily-needs/{need_id}", response_model=Ok)
def put_need(need_id: PathId, body: NeedIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    plan_edit.update_need(db, u, need_id, body.name, body.amount, body.period, body.coveredBy)
    return Ok()


@router.delete("/daily-needs/{need_id}", response_model=Ok)
def delete_need(need_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    plan_edit.delete_need(db, u, need_id)
    return Ok()


@router.get("/allocation-rules", responses=documented(list[AllocationRuleOut]))
def rules(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return allocations.rules_out(db, u)


@router.put("/allocation-rules", responses=documented(list[AllocationRuleOut]))
def put_rules(body: list[AllocationRuleIn], u: User = Depends(current_user), db: Session = Depends(get_db)):
    return allocations.replace_rules(db, u, [r.model_dump() for r in body])


@router.get("/income-allocations", responses=documented(IncomeAllocationsOut))
def proposals(u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Payouts of the last two weeks without a decision, and confirmed splits not marked as done yet."""
    return allocations.proposals(db, u)


class AllocationDecisionIn(InModel):
    action: Literal["confirm", "skip", "done"]


@router.post("/income-allocations/{tx_id}", response_model=Ok)
def decide(tx_id: PathId, body: AllocationDecisionIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """confirm: protect the proposed sums; skip: no split; done: the user has moved the money, protection ends."""
    allocations.decide(db, u, tx_id, body.action)
    return Ok()
