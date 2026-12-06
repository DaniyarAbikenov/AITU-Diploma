"""The catalogue of life and money scenarios: search and filters happen on the client, the calculation here."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import ApiError
from app.core.security import current_user
from app.insights.snapshot import Snapshot
from app.models import ScenarioEntry, User
from app.scenario_catalog import calc, loader, service
from app.schemas import InModel

router = APIRouter(tags=["scenario-catalog"])


class RunIn(InModel):
    params: dict[str, float | int | None] = {}


@router.get("/scenarios/catalog")
def catalog(u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Every active record without the calculation details, the categories with their notes and the profile tags
    (`auto`: the app sets them from the person's data, see `/scenarios/catalog/profile`)."""
    return service.listing(db)


@router.get("/scenarios/catalog/profile")
def profile(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return {"autoTags": service.auto_tags(Snapshot(db, u))}


@router.get("/scenarios/catalog/{sid}")
def one(sid: str, u: User = Depends(current_user), db: Session = Depends(get_db)):
    out = service.detail(db, sid)
    if out is None:
        raise ApiError(404, "Такого сценария нет")
    return out


@router.post("/scenarios/catalog/{sid}/run")
def run(sid: str, body: RunIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Runs the scenario on the person's data with the values they typed; the amounts are theirs, none comes from the catalogue."""
    rec = db.get(ScenarioEntry, sid)
    if rec is None or rec.source != loader.SOURCE or not rec.active:
        raise ApiError(404, "Такого сценария нет")
    try:
        return service.run(Snapshot(db, u), rec, body.params)
    except calc.ParamError as err:
        raise ApiError(422, str(err)) from None
