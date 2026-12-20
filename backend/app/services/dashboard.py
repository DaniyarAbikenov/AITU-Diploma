"""The month in figures and the insight cards of the overview."""
import re
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import ApiError
from app.core.money import to_major
from app.domain import forecast as fc
from app.domain import insights as insight_svc
from app.domain import resilience as res
from app.domain.context import Context
from app.domain.months import add_months, month_key
from app.models import InsightDismissal, User
from app.schemas import DashboardSummaryOut, InsightOut, Ok, TopCategory
from app.services import analytics
from app.services import macro as macro_svc
from app.services.forecasts import MODEL
from app.services.ledger import context_for


def summary(db: Session, u: User, month: str) -> DashboardSummaryOut:
    y, m = (int(x) for x in month.split("-"))
    if not 1 <= m <= 12:
        raise ApiError(422, "month: некорректный месяц")
    prev = month_key(add_months(date(y, m, 1), -1))
    got = analytics.months(db, u, {month, prev})
    cur, old = got[month], got[prev]
    cats = sorted(set(cur.by_category) | set(old.by_category), key=lambda c: -cur.by_category.get(c, 0))
    top = [TopCategory(categoryId=c, amount=to_major(cur.by_category.get(c, 0)), prev=to_major(old.by_category.get(c, 0)))
           for c in cats]
    return DashboardSummaryOut(month=month, income=to_major(cur.income), expense=to_major(cur.expense),
                               net=to_major(cur.income - cur.expense), prevExpense=to_major(old.expense),
                               prevIncome=to_major(old.income), debtExtra=to_major(cur.debt_extra), topCategories=top)


def _income_monthly(ctx: Context) -> float:
    return res._monthly_income(ctx)


def insights(db: Session, u: User) -> list[InsightOut]:
    ctx = context_for(db, u)
    if not ctx.txs:
        return []
    me = fc.month_end(ctx, u.id, settings.mc_paths)
    bal = fc.balance_forecast(ctx, u.id, 60, settings.mc_paths)
    personal = macro_svc.personal_inflation(db, ctx, MODEL)
    items = insight_svc.build(ctx, me, bal["risk_days"], personal, _income_monthly(ctx))
    dismissed = {d.key for d in db.scalars(select(InsightDismissal).where(InsightDismissal.user_id == u.id))}
    return [InsightOut(**i) for i in items if i["id"] not in dismissed]


def dismiss(db: Session, u: User, insight_id: str) -> Ok:
    key = re.sub(r"[^a-z0-9\-]", "", insight_id.lower())[:80]
    if not db.get(InsightDismissal, (u.id, key)):
        db.add(InsightDismissal(user_id=u.id, key=key))
        db.commit()
    return Ok()
