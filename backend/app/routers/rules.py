"""Amount rules for obligations and planned items, month overrides, preview."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.inputs import Month, PathId
from app.core.security import current_user
from app.models import User
from app.schemas import Ok, OverrideIn, RuleIn, RuleInfoOut, RulePreviewIn, RulePreviewOut, RuleVariableOut
from app.services import rule_edit
from app.services import rules as svc

router = APIRouter(tags=["planning"])


@router.get("/rules/variables", response_model=list[RuleVariableOut])
def variables(_: User = Depends(current_user)):
    return [RuleVariableOut(name=n, description=d) for n, d in svc.VARIABLES.items()]


@router.post("/rules/preview", response_model=RulePreviewOut)
def preview(body: RulePreviewIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Check a rule and show what it gives for a month, without saving. Errors come with a position."""
    return rule_edit.preview(db, u, body)


@router.put("/rules/{target_type}/{target_id}", response_model=RuleInfoOut)
def set_rule(target_type: str, target_id: PathId, body: RuleIn, u: User = Depends(current_user),
             db: Session = Depends(get_db)):
    """A new rule version valid from the current month; earlier months keep their version (facts are not rewritten).
    A second change in the same month replaces that month's version."""
    return rule_edit.set_rule(db, u, target_type, target_id, body)


@router.delete("/rules/{target_type}/{target_id}", response_model=Ok)
def delete_rule(target_type: str, target_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """From this month the entered (fixed) amount applies again; past months keep the rule they used."""
    return rule_edit.delete_rule(db, u, target_type, target_id)


@router.put("/overrides/{target_type}/{target_id}/{month}", response_model=Ok)
def set_override(target_type: str, target_id: PathId, month: Month, body: OverrideIn, u: User = Depends(current_user),
                 db: Session = Depends(get_db)):
    """The user's own amount for one month (over the rule); amount=null removes it."""
    return rule_edit.set_override(db, u, target_type, target_id, month, body)
