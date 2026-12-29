"""Scenario presets and the scenarios the person saved."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalog import PRESETS
from app.core.config import as_of
from app.domain.context import Context
from app.models import MacroSeries, SavedScenario, User
from app.repositories.owned import owned
from app.schemas import Ok, SavedScenarioIn, SavedScenarioOut, ScenarioPresetOut
from app.services import labor_stats


def _cpi_now(db: Session) -> float:
    """Headline inflation, % y/y: the latest official figure, as the forecast reads it (services/ledger.py)."""
    cpi = db.scalar(select(MacroSeries).where(MacroSeries.code == "cpi").order_by(MacroSeries.as_of.desc()))
    return cpi.value if cpi else Context.cpi_now


def _resolved(p: dict, cpi: float) -> dict:
    """A preset «inflation +N points» is today's figure plus N: the run counts only what is above the current one."""
    pp = p.get("over_cpi_pp")
    out = {k: v for k, v in p.items() if k != "over_cpi_pp"}
    if pp is not None:
        out["shocks"] = [{"type": "inflation", "value": min(100.0, round(cpi + pp, 1))}]
    return out


def presets(db: Session, u: User) -> list[ScenarioPresetOut]:
    rows = labor_stats.reference(db, as_of(u))
    cpi = _cpi_now(db)
    return [{**_resolved(p, cpi), "reference": rows if any(s["type"] == "jobloss" for s in p["shocks"]) else []} for p in PRESETS]


def saved_scenarios(db: Session, u: User) -> list[SavedScenarioOut]:
    rows = db.scalars(select(SavedScenario).where(SavedScenario.user_id == u.id).order_by(SavedScenario.id.desc()))
    return [SavedScenarioOut(id=str(s.id), name=s.name, shocks=s.shocks, createdAt=s.created_at.isoformat()) for s in rows]


def save_scenario(db: Session, u: User, body: SavedScenarioIn) -> Ok:
    db.add(SavedScenario(user_id=u.id, name=body.name, shocks=[s.model_dump() for s in body.shocks], created_at=as_of(u)))
    db.commit()
    return Ok()


def delete_scenario(db: Session, u: User, scenario_id: int) -> Ok:
    s = owned(db, u, SavedScenario, scenario_id, "Сценарий не найден")
    db.delete(s)
    db.commit()
    return Ok()
