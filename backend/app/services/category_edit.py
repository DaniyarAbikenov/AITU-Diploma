"""The person's categories and the rules «this merchant is that category»."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.models import (
    Category,
    MerchantRule,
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
from app.services import categories as categories_svc


def _categories_out(db: Session, u: User) -> list[CategoryOut]:
    mine, counts = categories_svc.prefs(db, u.id), categories_svc.used(db, u.id)
    essential = categories_svc.essential_ids(db, u.id)
    out = []
    for c in categories_svc.rows(db, u.id):
        p = mine.get(c.id)
        renamed = p.name if p else None
        out.append(CategoryOut(id=c.id, name=renamed or c.name, color=c.color, custom=c.user_id is not None,
                               hidden=bool(p and p.hidden), system=c.id in categories_svc.SYSTEM,
                               builtinName=c.name if renamed else None, used=counts.get(c.id, 0),
                               essential=c.id in essential, essentialDefault=categories_svc.essential_default(c.id)))
    return out


def _own_category(db: Session, u: User, category_id: str) -> Category:
    c = categories_svc.get(db, u.id, category_id)
    if c is None:
        raise ApiError(404, "Категория не найдена")
    return c


def list_categories(db: Session, u: User) -> list[CategoryOut]:
    return _categories_out(db, u)


def create_category(db: Session, u: User, body: CategoryIn) -> CategoryOut:
    c = categories_svc.create(db, u.id, body.name)
    db.commit()
    return next(x for x in _categories_out(db, u) if x.id == c.id)


def reorder_categories(db: Session, u: User, body: CategoryOrderIn) -> list[CategoryOut]:
    categories_svc.reorder(db, u.id, body.ids)
    db.commit()
    return _categories_out(db, u)


def update_category(db: Session, u: User, category_id: str, body: CategoryPatch) -> CategoryOut:
    c = _own_category(db, u, category_id)
    categories_svc.change(db, u.id, c, body.model_fields_set, body.name, body.hidden, body.essential)
    db.commit()
    return next(x for x in _categories_out(db, u) if x.id == c.id)


def delete_category(db: Session, u: User, category_id: str, moveTo: str | None) -> Ok:
    categories_svc.remove(db, u.id, _own_category(db, u, category_id), moveTo)
    db.commit()
    return Ok()


def list_merchant_rules(db: Session, u: User) -> list[MerchantRuleOut]:
    rows = db.scalars(select(MerchantRule).where(MerchantRule.user_id == u.id).order_by(MerchantRule.id))
    return [MerchantRuleOut(id=str(r.id), merchant=r.merchant, categoryId=r.category_id, kind=r.kind) for r in rows]


def delete_merchant_rule(db: Session, u: User, rule_id: int) -> Ok:
    r = db.get(MerchantRule, rule_id)
    if not r or r.user_id != u.id:
        raise ApiError(404, "Правило не найдено")
    db.delete(r)
    db.commit()
    return Ok()
