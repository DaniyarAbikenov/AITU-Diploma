"""Categories and merchant rules."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.inputs import PathId
from app.core.security import current_user
from app.models import (
    User,
)
from app.schemas import (
    CategoryIn,
    CategoryOrderIn,
    CategoryOut,
    CategoryPatch,
    MerchantRuleOut,
    Ok,
)
from app.services import category_edit

router = APIRouter(tags=["data"])

@router.get("/categories", response_model=list[CategoryOut])
def categories(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return category_edit.list_categories(db, u)


@router.post("/categories", response_model=CategoryOut, status_code=201)
def create_category(body: CategoryIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return category_edit.create_category(db, u, body)


@router.put("/categories/order", response_model=list[CategoryOut])
def reorder_categories(body: CategoryOrderIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """The person's own order of categories in lists (ids sent first, the rest after them)."""
    return category_edit.reorder_categories(db, u, body)


@router.patch("/categories/{category_id}", response_model=CategoryOut)
def update_category(category_id: str, body: CategoryPatch, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Rename, hide or mark necessary / by choice. Operations are not touched: they show the new name."""
    return category_edit.update_category(db, u, category_id, body)


@router.delete("/categories/{category_id}", response_model=Ok)
def delete_category(category_id: str, moveTo: str | None = Query(default=None, max_length=40),
                    u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Delete an own category; its operations, rules and payments move to `moveTo`."""
    return category_edit.delete_category(db, u, category_id, moveTo)


@router.get("/merchant-rules", response_model=list[MerchantRuleOut])
def rules(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return category_edit.list_merchant_rules(db, u)


@router.delete("/merchant-rules/{rule_id}", response_model=Ok)
def delete_rule(rule_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return category_edit.delete_merchant_rule(db, u, rule_id)
