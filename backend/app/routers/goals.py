"""Goals and contributions."""
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.inputs import PathId
from app.core.security import current_user
from app.models import User
from app.schemas import (
    DreamIn,
    DreamOut,
    DreamPatch,
    DreamStageIn,
    GoalContributionIn,
    GoalIn,
    GoalOut,
    GoalPatch,
    GoalWithdrawalIn,
    Ok,
)
from app.services import dreams as dream_svc
from app.services import goal_edit

router = APIRouter(tags=["planning"])

def own_reader(request: Request, u: User) -> bool:
    """The person reads their own data: not staff with X-View-As and not an admin signed in as them."""
    who = getattr(request.state, "principal", None)
    actor = getattr(request.state, "actor", None) or {}
    return who is not None and who.id == u.id and not actor.get("imp")


@router.get("/goals", response_model=list[GoalOut])
def goals(request: Request, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return goal_edit.list_goals(db, u, own_reader(request, u))


@router.post("/goals", response_model=Ok, status_code=201)
def add_goal(body: GoalIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return goal_edit.add_goal(db, u, body)


@router.patch("/goals/{goal_id}", response_model=GoalOut)
def update_goal(request: Request, goal_id: PathId, body: GoalPatch, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Change a goal. `accountId` links it to an account (its balance becomes the saved amount); null unlinks it and
    keeps the last known balance as the saved amount."""
    return goal_edit.update_goal(db, u, own_reader(request, u), goal_id, body)


@router.delete("/goals/{goal_id}", response_model=Ok)
def delete_goal(goal_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return goal_edit.delete_goal(db, u, goal_id)


@router.post("/goals/{goal_id}/contributions", response_model=GoalOut, status_code=201)
def add_contribution(request: Request, goal_id: PathId, body: GoalContributionIn, u: User = Depends(current_user),
                     db: Session = Depends(get_db)):
    """Money already set aside. A move between accounts is POST /transfers with goalId."""
    return goal_edit.add_contribution(db, u, own_reader(request, u), goal_id, body)


@router.post("/goals/{goal_id}/withdrawals", response_model=GoalOut, status_code=201)
def add_withdrawal(request: Request, goal_id: PathId, body: GoalWithdrawalIn, u: User = Depends(current_user),
                   db: Session = Depends(get_db)):
    return goal_edit.add_withdrawal(db, u, own_reader(request, u), goal_id, body)


@router.delete("/goals/{goal_id}/contributions/{contribution_id}", response_model=GoalOut)
def delete_contribution(request: Request, goal_id: PathId, contribution_id: PathId, u: User = Depends(current_user),
                        db: Session = Depends(get_db)):
    """Take the money out of the goal. A transfer behind it stays among the operations."""
    return goal_edit.delete_contribution(db, u, own_reader(request, u), goal_id, contribution_id)


@router.get("/dreams", response_model=list[DreamOut])
def dreams(request: Request, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """The person's dreams with the stages in order and when each is reached at the present pace, as a range."""
    return dream_svc.list_dreams(db, u, own_reader(request, u))


@router.post("/dreams", response_model=DreamOut, status_code=201)
def add_dream(body: DreamIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return dream_svc.add(db, u, body)


@router.patch("/dreams/{dream_id}", response_model=DreamOut)
def update_dream(request: Request, dream_id: PathId, body: DreamPatch, u: User = Depends(current_user),
                 db: Session = Depends(get_db)):
    return dream_svc.update(db, u, own_reader(request, u), dream_id, body)


@router.delete("/dreams/{dream_id}", response_model=Ok)
def delete_dream(dream_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Deletes the wish only: its stages stay as goals."""
    return dream_svc.remove(db, u, dream_id)


@router.post("/dreams/{dream_id}/stages", response_model=DreamOut, status_code=201)
def add_stage(request: Request, dream_id: PathId, body: DreamStageIn, u: User = Depends(current_user),
              db: Session = Depends(get_db)):
    """Makes a goal the next stage of the dream."""
    return dream_svc.attach(db, u, own_reader(request, u), dream_id, body.goalId)


@router.delete("/dreams/{dream_id}/stages/{goal_id}", response_model=DreamOut)
def remove_stage(request: Request, dream_id: PathId, goal_id: PathId, u: User = Depends(current_user),
                 db: Session = Depends(get_db)):
    return dream_svc.detach(db, u, own_reader(request, u), dream_id, goal_id)
