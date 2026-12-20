"""Property of the person: create, edit, delete."""
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.money import to_major, to_minor
from app.models import Asset, User
from app.schemas import AssetIn, AssetOut, AssetPatch, Ok


def asset_out(a: Asset) -> AssetOut:
    debt = a.debt_minor if a.encumbered and a.debt_minor else 0
    return AssetOut(id=str(a.id), kind=a.kind, name=a.name, value=to_major(a.value_minor), valuedOn=a.valued_on.isoformat(),
                    producesIncome=a.produces_income,
                    monthlyIncome=None if a.monthly_income_minor is None else to_major(a.monthly_income_minor),
                    encumbered=a.encumbered, debt=None if a.debt_minor is None else to_major(a.debt_minor),
                    equity=to_major(a.value_minor - debt))


def _own(db: Session, u: User, asset_id: int) -> Asset:
    a = db.get(Asset, asset_id)
    if not a or a.user_id != u.id:
        raise ApiError(404, "Имущество не найдено")
    return a


def _normalize(a: Asset) -> None:
    """Rent and lien only mean something with their switch on: switching off drops the number."""
    if not a.produces_income:
        a.monthly_income_minor = None
    if not a.encumbered:
        a.debt_minor = None
    if a.encumbered and a.debt_minor is not None and a.debt_minor > a.value_minor:
        raise ApiError(422, "Обременение больше оценки имущества")


def list_assets(db: Session, u: User) -> list[AssetOut]:
    return [asset_out(a) for a in db.scalars(select(Asset).where(Asset.user_id == u.id).order_by(Asset.id))]


def add_asset(db: Session, u: User, body: AssetIn) -> AssetOut:
    a = Asset(user_id=u.id, kind=body.kind, name=body.name.strip(), value_minor=to_minor(body.value), valued_on=date.fromisoformat(body.valuedOn),
              produces_income=body.producesIncome,
              monthly_income_minor=None if body.monthlyIncome is None else to_minor(body.monthlyIncome),
              encumbered=body.encumbered, debt_minor=None if body.debt is None else to_minor(body.debt))
    _normalize(a)
    db.add(a)
    db.commit()
    return asset_out(a)


def update_asset(db: Session, u: User, asset_id: int, body: AssetPatch) -> AssetOut:
    a, sent = _own(db, u, asset_id), body.model_fields_set
    if body.kind:
        a.kind = body.kind
    if body.name:
        a.name = body.name.strip()
    if body.value is not None:
        a.value_minor = to_minor(body.value)
    if body.valuedOn:
        a.valued_on = date.fromisoformat(body.valuedOn)
    if body.producesIncome is not None:
        a.produces_income = body.producesIncome
    if "monthlyIncome" in sent:
        a.monthly_income_minor = None if body.monthlyIncome is None else to_minor(body.monthlyIncome)
    if body.encumbered is not None:
        a.encumbered = body.encumbered
    if "debt" in sent:
        a.debt_minor = None if body.debt is None else to_minor(body.debt)
    _normalize(a)
    db.commit()
    return asset_out(a)


def delete_asset(db: Session, u: User, asset_id: int) -> Ok:
    db.delete(_own(db, u, asset_id))
    db.commit()
    return Ok()
