"""«Откуда это число»: definitions of the numbers and the trace of what went into one of them. Read-only."""
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.core import calclog
from app.core.config import DEFAULT_TZ, settings
from app.core.db import get_db
from app.core.errors import ApiError
from app.core.security import current_user
from app.deps import documented
from app.explain import registry, traces
from app.insights.snapshot import Snapshot
from app.models import User
from app.schemas.calculated import ExplainOut

router = APIRouter(tags=["explain"])
CALC_VERSION = "explain-2"  # bump when a trace's lines change shape, not when the data changes

NumberId = Annotated[str, Path(pattern=r"^[a-z][a-z0-9_]{1,40}$")]
Ref = Annotated[str | None, Query(pattern=r"^[A-Za-z0-9_-]{1,40}$")]  # an id; a category key for "category" numbers


@router.get("/explain")
def definitions(_: User = Depends(current_user)):
    """The registry: every number the interface can explain, with no user data."""
    return {"calcVersion": CALC_VERSION, "modelVersion": settings.model_version,
            "numbers": [registry.public(d) for d in registry.DEFS]}


def log_wanted(log: bool) -> bool:
    """`?log=1` is honoured only outside production; there the parameter is ignored."""
    return bool(log) and not settings.production


def log_meta(s: Snapshot, u: User) -> dict:
    """Service information of a calculation log: versions and «today» with the time zone it was taken in (ADR-0011)."""
    return {"calcVersion": CALC_VERSION, "modelVersion": settings.model_version, "today": s.as_of.isoformat(),
            "timezone": u.timezone or DEFAULT_TZ}


@router.get("/explain/{number_id}", responses=documented(ExplainOut))
def explain(number_id: NumberId, ref: Ref = None, log: bool = False, u: User = Depends(current_user),
            db: Session = Depends(get_db)):
    d = registry.BY_ID.get(number_id)
    if d is None:
        raise ApiError(404, "Такого числа нет в справочнике")
    if d.param and ref is None:
        raise ApiError(422, "Для этого числа нужен параметр ref")
    if ref is not None and d.param != "category" and not (ref.isdigit() and len(ref) <= 18):
        raise ApiError(422, "Параметр ref должен быть номером объекта")
    s = Snapshot(db, u)
    if log_wanted(log):
        with calclog.collect(**log_meta(s, u), number=number_id) as lg:
            t = traces.BUILDERS[number_id](s, ref)
    else:
        t, lg = traces.BUILDERS[number_id](s, ref), None
    out = {"id": d.id, "title": d.title, "summary": d.summary, "unit": d.unit, "currency": t.currency, "value": t.value,
           "subject": t.subject, "missing": list(t.missing), "asOf": s.as_of.isoformat(),
           "modelVersion": settings.model_version, "calcVersion": CALC_VERSION,
           "formula": d.formula, "sources": list(d.sources), "how": list(d.how) if t.missing else [],
           "inputs": t.inputs or [], "steps": t.steps or [], "notes": t.notes or []}
    if lg is not None:
        out["log"] = lg.tree()
    return out


@router.get("/radar")
def radar(log: bool = False, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Early gap radar: the money calendar to the second upcoming payday and its first gap (services/gap_radar.py).
    `?log=1` adds the calculation log outside production."""
    from app.services import gap_radar

    s = Snapshot(db, u)
    if log_wanted(log):
        with calclog.collect(**log_meta(s, u), number="radar") as lg:
            r = gap_radar.build(s)
    else:
        r, lg = gap_radar.build(s), None
    body = {"ready": r is not None, **(gap_radar.out(r) if r is not None else {})}
    if lg is not None:
        body["log"] = lg.tree()
    return body
