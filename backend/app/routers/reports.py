"""«Свой отчёт» (services/custom_report.py)."""
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.config import as_of
from app.core.db import get_db
from app.core.security import current_user
from app.deps import documented
from app.models import User
from app.schemas.calculated import CustomReportOut
from app.services import custom_report

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/custom", response_model=None, responses=documented(CustomReportOut))
def custom(date_from: date | None = Query(default=None, alias="from"), date_to: date | None = Query(default=None, alias="to"),
           measure: custom_report.Measure = "expense", group: custom_report.Group = "category",
           split: custom_report.Split = "month", account_id: int | None = Query(default=None, ge=1, alias="accountId"),
           min_amount: float | None = Query(default=None, ge=0, le=1e12, alias="minAmount"),
           without_needs: bool = Query(default=False, alias="withoutNeeds"),
           u: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Spending, income or the number of operations of the days [from, to] by category, recipient or account, split
    by month or week. At most 366 days. Without `to` the period ends today, without `from` it starts 89 days before."""
    date_to = date_to or as_of()
    date_from = date_from or date_to - timedelta(days=89)
    return custom_report.build(db, u, date_from, date_to, measure, group, split, account_id, min_amount, without_needs)
