"""Subcategories of a category, the short optional survey and the breakdown (services/subcategories.py)."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import ApiError
from app.core.inputs import PathId
from app.core.money import to_major, to_minor
from app.core.security import current_user
from app.models import Transaction, User
from app.schemas import (
    CatSubOut,
    MerchantSubIn,
    Ok,
    SubAnswerIn,
    SubBreakdownOut,
    SubCardOut,
    SubCategoryGroupOut,
    SubIn,
    SubLineOut,
    SubNextOut,
    SubNotThisIn,
    SubPatch,
    TxSubIn,
)
from app.services import categories as categories_svc
from app.services import subcategories as svc
from app.services.features import gate

router = APIRouter(tags=["subcategories"])


def _item(i: svc.Item) -> CatSubOut:
    return CatSubOut(id=i.id, category=i.category, label=i.label, emoji=i.emoji, custom=i.custom, hidden=i.hidden,
                      keywords=list(i.keywords) if i.custom else [])


def _major(v: int | None):
    return None if v is None else to_major(v)


def _card(data: dict) -> SubCardOut:
    return SubCardOut(
        category=data["category"], name=data["name"], monthly=to_major(data["monthly_minor"]),
        firstChips=data["first_chips"],
        chips=[dict(id=c["id"], label=c["label"], emoji=c["emoji"], custom=c["custom"], level=max(c["level"], 0),
                    ticket=_major(c["ticket_minor"]), typical=_major(c["typical_minor"]),
                    hint=[to_major(v) for v in c["hint_minor"]] if c["hint_minor"] else None) for c in data["chips"]],
        places=[dict(merchant=p["merchant"], ops=p["ops"], amount=to_major(p["amount_minor"])) for p in data["places"]])


def _breakdown(data: dict) -> SubBreakdownOut:
    return SubBreakdownOut(
        category=data["category"], months=data["months"], monthly=to_major(data["monthly_minor"]), ops=data["ops"],
        hasSubcategories=data["has_subcategories"], answered=data["answered"], top=data["top"],
        restShare=round(data["rest_share"], 4), unnamedOps=data["unnamed_ops"], unknownOps=data["unknown_ops"],
        lines=[SubLineOut(subId=x["sub_id"], label=x["label"], emoji=x["emoji"], share=round(x["share"], 4),
                          low=round(x["low"], 4), high=round(x["high"], 4), amount=to_major(x["amount_minor"]),
                          factShare=round(x["fact_share"], 4), source=x["source"], places=x["places"],
                          ticket=_major(x["ticket_minor"]), visits=x["visits"]) for x in data["lines"]])


@router.get("/subcategories", response_model=list[SubCategoryGroupOut])
def register(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return [SubCategoryGroupOut(category=c.id, subcategories=[_item(i) for i in svc.items(db, u, c.id)])
            for c in categories_svc.rows(db, u.id)]


@router.post("/subcategories/custom", response_model=CatSubOut, status_code=201)
def add(body: SubIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    item = svc.add_own(db, u, body.category, body.label, body.keywords)
    db.commit()
    return _item(item)


@router.patch("/subcategories/custom/{sub_id}", response_model=CatSubOut)
def change(sub_id: str, body: SubPatch, u: User = Depends(current_user), db: Session = Depends(get_db)):
    item = svc.change(db, u, sub_id, label=body.label, hidden=body.hidden, keywords=body.keywords)
    db.commit()
    return _item(item)


@router.delete("/subcategories/custom/{sub_id}", response_model=Ok)
def remove(sub_id: str, u: User = Depends(current_user), db: Session = Depends(get_db)):
    svc.remove_own(db, u, sub_id)
    db.commit()
    return Ok()


@router.get("/subcategories/survey/next", response_model=SubNextOut, dependencies=[Depends(gate("survey"))])
def next_card(shown: int = Query(0, ge=0, le=1000), u: User = Depends(current_user), db: Session = Depends(get_db)):
    """`shown` = how many cards this session has already shown."""
    category = svc.next_category(db, u, shown)
    return SubNextOut(card=None if category is None else _card(svc.card(db, u, category)))


@router.get("/subcategories/survey/{category}", response_model=SubCardOut, dependencies=[Depends(gate("survey"))])
def card(category: str, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """The cards the person asked for themselves ("уточнить"): no limits."""
    return _card(svc.card(db, u, category))


@router.post("/subcategories/survey/{category}/answer", response_model=Ok, dependencies=[Depends(gate("survey"))])
def answer(category: str, body: SubAnswerIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    svc.answer(db, u, category, [(c.subId, c.level, None if c.ticket is None else to_minor(c.ticket))
                                 for c in body.choices])
    db.commit()
    return Ok()


@router.post("/subcategories/survey/{category}/skip", response_model=Ok, dependencies=[Depends(gate("survey"))])
def skip(category: str, u: User = Depends(current_user), db: Session = Depends(get_db)):
    svc.skip(db, u, category)
    db.commit()
    return Ok()


@router.put("/merchant-subs", response_model=Ok)
def bind(body: MerchantSubIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    svc.bind_place(db, u, body.merchant, body.subId)
    db.commit()
    return Ok()


@router.put("/transactions/{tx_id}/sub", response_model=Ok)
def mark(tx_id: PathId, body: TxSubIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    t = db.get(Transaction, tx_id)
    if not t or t.user_id != u.id:
        raise ApiError(404, "Операция не найдена")
    svc.mark(db, u, t, body.subId)
    db.commit()
    return Ok()


@router.get("/categories/{category}/breakdown", response_model=SubBreakdownOut)
def breakdown(category: str, months: int | None = Query(None, ge=1, le=12), u: User = Depends(current_user),
              db: Session = Depends(get_db)):
    return _breakdown(svc.breakdown(db, u, category, months))


@router.post("/categories/{category}/not-this", response_model=Ok)
def not_this(category: str, body: SubNotThisIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    svc.not_this(db, u, category, body.subId)
    db.commit()
    return Ok()
