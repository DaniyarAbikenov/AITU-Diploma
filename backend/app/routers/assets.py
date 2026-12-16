"""Assets (property, vehicles, other), capital and the report for a bank or a lender."""
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import as_of, settings
from app.core.db import get_db
from app.core.errors import ApiError
from app.core.inputs import PathId
from app.core.money import to_major, to_minor
from app.core.security import current_user
from app.insights.snapshot import Snapshot
from app.models import Asset, User
from app.schemas import AssetIn, AssetOut, AssetPatch, CapitalOut, Ok
from app.services import fx
from app.services import plan_money as pm

router = APIRouter(tags=["assets"])
SECTIONS = ("resilience", "income", "obligations", "capital")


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


@router.get("/assets", response_model=list[AssetOut])
def assets(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return [asset_out(a) for a in db.scalars(select(Asset).where(Asset.user_id == u.id).order_by(Asset.id))]


@router.post("/assets", response_model=AssetOut, status_code=201)
def add_asset(body: AssetIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    a = Asset(user_id=u.id, kind=body.kind, name=body.name.strip(), value_minor=to_minor(body.value), valued_on=date.fromisoformat(body.valuedOn),
              produces_income=body.producesIncome,
              monthly_income_minor=None if body.monthlyIncome is None else to_minor(body.monthlyIncome),
              encumbered=body.encumbered, debt_minor=None if body.debt is None else to_minor(body.debt))
    _normalize(a)
    db.add(a)
    db.commit()
    return asset_out(a)


@router.patch("/assets/{asset_id}", response_model=AssetOut)
def update_asset(asset_id: PathId, body: AssetPatch, u: User = Depends(current_user), db: Session = Depends(get_db)):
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


@router.delete("/assets/{asset_id}", response_model=Ok)
def delete_asset(asset_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(_own(db, u, asset_id))
    db.commit()
    return Ok()


def capital_parts(s: Snapshot) -> dict:
    """Capital = every confirmed account with a known balance (frozen money included) + assets - liens.
    Accounts without a balance are not counted as zero: with none known the total is None."""
    acc = [s.account_views[a.id].currentBalanceKzt for a in s.usable_accounts]
    items = list(s.db.scalars(select(Asset).where(Asset.user_id == s.user.id).order_by(Asset.id)))
    accounts_minor = sum(to_minor(v) for v in acc) if acc else None
    assets_minor = sum(a.value_minor for a in items)
    liens_minor = sum(a.debt_minor or 0 for a in items if a.encumbered)
    total = None if accounts_minor is None else accounts_minor + assets_minor - liens_minor
    return {"accounts": accounts_minor, "assets": assets_minor, "liens": liens_minor, "total": total, "items": items}


def _m(minor: int | None):
    return None if minor is None else to_major(minor)


@router.get("/capital", response_model=CapitalOut)
def capital(u: User = Depends(current_user), db: Session = Depends(get_db)):
    s = Snapshot(db, u)
    c = capital_parts(s)
    return CapitalOut(asOf=s.as_of.isoformat(), accounts=_m(c["accounts"]), assets=_m(c["assets"]), liens=_m(c["liens"]),
                      total=_m(c["total"]))


@router.get("/report/bank")
def bank_report(sections: str = Query(default=",".join(SECTIONS), max_length=80), u: User = Depends(current_user),
                db: Session = Depends(get_db)):
    """Data for the PDF a person gives to a bank or a lender. The user picks the sections; raw operations are never
    included. Every number states the date it stands on and the model that estimated the resilience."""
    chosen = [x for x in sections.split(",") if x]
    bad = [x for x in chosen if x not in SECTIONS]
    if bad or not chosen:
        raise ApiError(422, "Неизвестный раздел отчёта")
    s = Snapshot(db, u)
    dates = [s.account_views[a.id].balanceAsOf for a in s.usable_accounts]
    out: dict = {"asOf": s.as_of.isoformat(), "generatedOn": as_of(u).isoformat(), "name": u.name,
                 "modelVersion": settings.model_version, "sections": chosen,
                 "dataThrough": min((d for d in dates if d), default=None), "currency": "KZT"}
    if "resilience" in chosen:
        from app.routers.finance import resilience as compute

        try:
            r = compute(u, db)
            out["resilience"] = {"score": r.score, "pShortfall": r.pShortfall, "runwayMonths": r.runwayMonths,
                                 "components": [{"name": c.name, "status": c.status, "value": c.value} for c in r.components]}
        except Exception:  # not enough data to estimate: the section says so instead of failing the whole report
            out["resilience"] = None
    if "income" in chosen:
        inc = s.confirmed_incomes
        out["income"] = {"items": [{"name": i.name, "kind": i.kind or "salary", "amount": to_major(pm.inc_minor(s.db, i, s.month)),
                                    "amountMin": _m(None if i.amount_min_minor is None else fx.kzt(s.db, i.amount_min_minor, i.currency)),
                                    "amountMax": _m(None if i.amount_max_minor is None else fx.kzt(s.db, i.amount_max_minor, i.currency)),
                                    "dayOfMonth": i.day_of_month} for i in inc],
                         "monthly": _m(sum(pm.inc_minor(s.db, i, s.month) for i in inc)),
                         "monthlyLow": _m(sum(pm.inc_low(s.db, i, s.month) for i in inc))}
    if "obligations" in chosen:
        ob = [o for o in s.obligations if o.confirmed and o.active_in(s.month)]
        out["obligations"] = {"items": [{"name": o.name, "kind": o.kind, "amount": to_major(pm.ob_minor(s.db, o, s.month)),
                                         "debtLeft": _m(pm.debt_left_minor(s.db, o))} for o in ob],
                              "monthly": _m(sum(pm.ob_minor(s.db, o, s.month) for o in ob)),
                              "debtLeft": _m(sum(pm.debt_left_minor(s.db, o) or 0 for o in ob))}
    if "capital" in chosen:
        c = capital_parts(s)
        out["capital"] = {"accounts": [{"bank": a.bank, "name": a.name, "kind": a.kind,
                                        "balance": s.account_views[a.id].currentBalanceKzt,
                                        "asOf": s.account_views[a.id].balanceAsOf} for a in s.usable_accounts],
                          "assets": [asset_out(a).model_dump() for a in c["items"]],
                          "accountsTotal": _m(c["accounts"]), "assetsTotal": _m(c["assets"]), "liens": _m(c["liens"]),
                          "total": _m(c["total"])}
    return out
