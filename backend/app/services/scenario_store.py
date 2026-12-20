"""Scenario presets and the scenarios the person saved."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalog import PRESETS
from app.core.config import as_of
from app.core.errors import ApiError
from app.models import SavedScenario, User
from app.schemas import Ok, SavedScenarioIn, SavedScenarioOut, ScenarioPresetOut
from app.services import labor_stats


def presets(db: Session, u: User) -> list[ScenarioPresetOut]:
    rows = labor_stats.reference(db, as_of(u))
    return [{**p, "reference": rows if any(s["type"] == "jobloss" for s in p["shocks"]) else []} for p in PRESETS]


def saved_scenarios(db: Session, u: User) -> list[SavedScenarioOut]:
    rows = db.scalars(select(SavedScenario).where(SavedScenario.user_id == u.id).order_by(SavedScenario.id.desc()))
    return [SavedScenarioOut(id=str(s.id), name=s.name, shocks=s.shocks, createdAt=s.created_at.isoformat()) for s in rows]


def save_scenario(db: Session, u: User, body: SavedScenarioIn) -> Ok:
    db.add(SavedScenario(user_id=u.id, name=body.name, shocks=[s.model_dump() for s in body.shocks], created_at=as_of(u)))
    db.commit()
    return Ok()


def delete_scenario(db: Session, u: User, scenario_id: int) -> Ok:
    s = db.get(SavedScenario, scenario_id)
    if not s or s.user_id != u.id:
        raise ApiError(404, "Сценарий не найден")
    db.delete(s)
    db.commit()
    return Ok()
