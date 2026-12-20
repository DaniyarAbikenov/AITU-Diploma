"""Amount rules of payments and planned items: set a version, preview it, the user's own amount for one month."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import as_of
from app.core.errors import ApiError
from app.core.money import to_minor
from app.engine.formula import FormulaError
from app.models import AmountOverride, AmountRule, Obligation, PlannedPayment, User
from app.schemas import Ok, OverrideIn, RuleIn, RuleInfoOut, RulePreviewIn, RulePreviewOut
from app.services import rules as svc
from app.services.ledger import month_key

TARGETS = {"obligation": Obligation, "planned": PlannedPayment}


def _target(db: Session, u: User, target_type: str, target_id: int):
    model = TARGETS.get(target_type)
    row = db.get(model, target_id) if model else None
    if row is None or row.user_id != u.id:
        raise ApiError(404, "Статья не найдена")
    return row


def preview(db: Session, u: User, body: RulePreviewIn) -> RulePreviewOut:
    today = as_of(u)
    month = body.month or month_key(today)
    try:
        expr = svc.validate(db, u, body.kind, body.params, body.expression)
    except FormulaError as e:
        return RulePreviewOut(error=e.message, errorPos=e.pos)
    except ValueError as e:
        return RulePreviewOut(error=str(e))
    c = svc.evaluate_rule(body.kind, body.params, expr, svc.env_for(db, u, month, today), month, today)
    return RulePreviewOut(amount=svc.major(c.amount), explanation=c.explanation, estimate=c.estimate, missing=c.missing,
                          expression=expr)


def set_rule(db: Session, u: User, target_type: str, target_id: int, body: RuleIn) -> RuleInfoOut:
    _target(db, u, target_type, target_id)
    try:
        expr = svc.validate(db, u, body.kind, body.params, body.expression)
    except FormulaError as e:
        raise ApiError(422, f"Ошибка в формуле: {e}") from None
    except ValueError as e:
        raise ApiError(422, str(e)) from None
    if svc.ref_name(target_type, target_id) in expr:
        raise ApiError(422, "Статья не может ссылаться сама на себя")
    month = month_key(as_of(u))
    same = db.scalar(select(AmountRule).where(AmountRule.user_id == u.id, AmountRule.target_type == target_type,
                                              AmountRule.target_id == target_id, AmountRule.valid_from == month))
    if same is None:
        same = AmountRule(user_id=u.id, target_type=target_type, target_id=target_id, valid_from=month)
        db.add(same)
    same.kind, same.params, same.expression, same.active = body.kind, body.params, expr, True
    db.commit()
    return svc.rule_info(db, u, target_type, target_id)


def delete_rule(db: Session, u: User, target_type: str, target_id: int) -> Ok:
    _target(db, u, target_type, target_id)
    month = month_key(as_of(u))
    same = db.scalar(select(AmountRule).where(AmountRule.user_id == u.id, AmountRule.target_type == target_type,
                                              AmountRule.target_id == target_id, AmountRule.valid_from == month))
    if same is None:
        same = AmountRule(user_id=u.id, target_type=target_type, target_id=target_id, valid_from=month, params={})
        db.add(same)
    same.kind, same.expression, same.params = "none", "0", {}
    db.commit()
    return Ok()


def set_override(db: Session, u: User, target_type: str, target_id: int, month: str, body: OverrideIn) -> Ok:
    _target(db, u, target_type, target_id)
    row = db.scalar(select(AmountOverride).where(AmountOverride.user_id == u.id, AmountOverride.target_type == target_type,
                                                 AmountOverride.target_id == target_id, AmountOverride.month == month))
    if body.amount is None:
        if row is not None:
            db.delete(row)
    elif row is None:
        db.add(AmountOverride(user_id=u.id, target_type=target_type, target_id=target_id, month=month,
                              amount_minor=to_minor(body.amount)))
    else:
        row.amount_minor = to_minor(body.amount)
    db.commit()
    return Ok()
