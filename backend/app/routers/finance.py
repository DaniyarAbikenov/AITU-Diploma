"""Overview figures, forecasts, resilience, scenarios."""
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.inputs import Month, PathId
from app.core.security import current_user
from app.deps import gate
from app.models import User
from app.schemas import (
    BalanceForecastOut,
    CompareIn,
    CompareOut,
    DashboardSummaryOut,
    InsightOut,
    MonthEndForecastOut,
    Ok,
    ResilienceHistoryPoint,
    ResilienceOut,
    SavedScenarioIn,
    SavedScenarioOut,
    ScenarioPresetOut,
    ScenarioResultOut,
    ScenarioRunIn,
)
from app.services import dashboard, forecasts, scenario_store

router = APIRouter(tags=["finance"])


@router.get("/dashboard/summary", response_model=DashboardSummaryOut)
def summary(month: Month, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return dashboard.summary(db, u, month)


@router.get("/forecast/month-end", response_model=MonthEndForecastOut)
def month_end(date_from: date | None = Query(default=None, alias="from"), date_to: date | None = Query(default=None, alias="to"),
              u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Spending over a period: the current month by default; past days are fact, the days ahead (up to half a year) a forecast."""
    return forecasts.month_end(db, u, date_from, date_to)


@router.get("/forecast/balance", response_model=BalanceForecastOut)
def balance(days: int = Query(default=60, ge=7, le=180), date_to: date | None = Query(default=None, alias="to"),
            u: User = Depends(current_user), db: Session = Depends(get_db)):
    """`to` (an end date, 7..180 days ahead) replaces `days`."""
    return forecasts.balance(db, u, days, date_to)


@router.post("/plan/compare", response_model=CompareOut, dependencies=[Depends(gate("compare"))])
def compare_variants(body: CompareIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """«Сравнить два варианта»: each set of decisions on the same forecast (services/decisions, SoT-018)."""
    return forecasts.compare_variants(db, u, body)


@router.get("/resilience", response_model=ResilienceOut)
def resilience(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return forecasts.resilience(db, u)


@router.get("/resilience/history", response_model=list[ResilienceHistoryPoint])
def resilience_history(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return forecasts.resilience_history(db, u)


@router.get("/scenarios/presets", response_model=list[ScenarioPresetOut])
def presets(u: User = Depends(current_user), db: Session = Depends(get_db)):
    """The presets; the loss-of-work one carries the published labour-market numbers (services/labor_stats.py)."""
    return scenario_store.presets(db, u)


@router.post("/scenarios/run", response_model=ScenarioResultOut)
def run_scenario(body: ScenarioRunIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return forecasts.run_scenario(db, u, body)


@router.get("/scenarios", response_model=list[SavedScenarioOut])
def saved_scenarios(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return scenario_store.saved_scenarios(db, u)


@router.post("/scenarios", response_model=Ok, status_code=201)
def save_scenario(body: SavedScenarioIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return scenario_store.save_scenario(db, u, body)


@router.delete("/scenarios/{scenario_id}", response_model=Ok)
def delete_scenario(scenario_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return scenario_store.delete_scenario(db, u, scenario_id)


@router.get("/insights", response_model=list[InsightOut])
def insights(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return dashboard.insights(db, u)


@router.post("/insights/{insight_id}/dismiss", response_model=Ok)
def dismiss(insight_id: str, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return dashboard.dismiss(db, u, insight_id)
