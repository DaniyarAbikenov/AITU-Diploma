"""Capital (accounts and property minus liens) and the data of the report for a bank."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import as_of, settings
from app.core.errors import ApiError
from app.core.money import to_major, to_minor
from app.insights.snapshot import Snapshot
from app.models import Asset, User
from app.schemas import CapitalOut
from app.services import forecasts, fx
from app.services import plan_money as pm
from app.services.asset_edit import asset_out

SECTIONS = ("resilience", "income", "obligations", "capital")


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


def capital(db: Session, u: User) -> CapitalOut:
    s = Snapshot(db, u)
    c = capital_parts(s)
    return CapitalOut(asOf=s.as_of.isoformat(), accounts=_m(c["accounts"]), assets=_m(c["assets"]), liens=_m(c["liens"]),
                      total=_m(c["total"]))


def bank_report(db: Session, u: User, sections: str) -> dict:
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
        try:
            r = forecasts.resilience(db, u)
            out["resilience"] = {"score": r.score, "pShortfall": r.pShortfall, "pShortfallPlan": r.pShortfallPlan,
                                 "runwayMonths": r.runwayMonths,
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
