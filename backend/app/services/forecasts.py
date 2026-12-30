"""The forecasts a person sees: the end of the month, the balance, two variants, resilience, a scenario. Each run is logged."""
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import ApiError
from app.domain import calibration, plan_summary
from app.domain import forecast as fc
from app.domain import montecarlo as mc
from app.domain import resilience as res
from app.domain import scenarios as scenario_svc
from app.domain.context import Context
from app.domain.months import month_key
from app.models import ForecastRun, ResilienceSnapshot, User
from app.schemas import (
    BalanceForecastOut,
    CompareIn,
    CompareOut,
    MonthEndForecastOut,
    PrepayGapOut,
    ResilienceHistoryPoint,
    ResilienceOut,
    ScenarioResultOut,
    ScenarioRunIn,
)
from app.services import decisions, fx
from app.services.ledger import context_for

MODEL = settings.model_version


def log_run(db: Session, u: User, kind: str, ctx: Context, params: dict, result: dict) -> None:
    db.add(ForecastRun(user_id=u.id, kind=kind, model_version=MODEL, as_of=ctx.as_of, params=params, result=result))
    db.commit()


def month_end(db: Session, u: User, date_from: date | None = None, date_to: date | None = None) -> MonthEndForecastOut:
    ctx = context_for(db, u)
    if date_from or date_to:
        start = date_from or ctx.as_of.replace(day=1)
        end = date_to or ctx.as_of
        if end < start:
            raise ApiError(422, "Конец периода раньше начала")
        if (end - start).days > 366:
            raise ApiError(422, "Период длиннее года")
        if (end - ctx.as_of).days > 180:
            raise ApiError(422, "Конец периода дальше, чем на полгода вперёд")
        date_from, date_to = start, end
    me = fc.month_end(ctx, u.id, settings.mc_paths, date_from, date_to)
    log_run(db, u, "month-end", ctx, {"paths": settings.mc_paths, "from": me.date_from, "to": me.date_to}, {"median": me.median, "low": me.low, "high": me.high, "naive": me.naive, "basis": me.basis})
    return MonthEndForecastOut(
        as_of=ctx.as_of.isoformat(), model_version=MODEL, month=me.month, spentSoFar=round(me.spent_so_far), median=me.median,
        low=me.low, high=me.high, prevMonth=round(me.prev_month), pacePerDay=round(me.pace_per_day),
        drivers=[{"label": n, "delta": d} for n, d in me.drivers], basis=me.basis,
        creditSoFar=round(me.credit_so_far), prevCredit=round(me.prev_credit),
        dateFrom=me.date_from, dateTo=me.date_to)


def balance(db: Session, u: User, days: int, date_to: date | None = None) -> BalanceForecastOut:
    ctx = context_for(db, u)
    if date_to is not None:
        days = (date_to - ctx.as_of).days
        if not 7 <= days <= 180:
            raise ApiError(422, "Выберите дату от недели до полугода вперёд")
    out = fc.balance_forecast(ctx, u.id, days, settings.mc_paths)
    log_run(db, u, "balance", ctx, {"days": days, "paths": settings.mc_paths},
            {"pShortfall": mc.p_shortfall(out["paths"]), "riskDays": len(out["risk_days"])})
    r = res.compute(ctx, mc.p_shortfall(out["paths"]))
    summary = plan_summary.build(ctx, fc.seed_for(u.id, ctx), days, settings.mc_paths, out["paths"], out["history_paths"],
                                 out["payments"], r.runway_months, r.dti)
    enough = out["history_days"] >= fc.PROBABILITY_MIN_DAYS
    if not enough:  # ADR-0003: the line stays, the spread and every chance wait for 90 days of history
        for pace in ("plan", "fact"):
            if summary.get(pace):
                summary[pace]["pShortfall"] = None
    return BalanceForecastOut(as_of=ctx.as_of.isoformat(), model_version=MODEL,
                              days=out["points"] if enough else fc.flatten(out["points"]),
                              riskDays=out["risk_days"] if enough else [], probabilistic=enough, needDays=fc.PROBABILITY_MIN_DAYS,
                              payments=out["payments"], spendBasis=out["spend_basis"], dailySpend=out["daily_spend"],
                              history=out["history"] if enough else fc.flatten(out["history"]), historyDaily=out["history_daily"],
                              uncoveredMonthly=out["uncovered_monthly"],
                              quality=calibration.quality_of(ctx.spend_model)
                              if out["spend_basis"] == "history" and ctx.calibrate and not out["short_history"] else None,
                              historyDays=out["history_days"], shortHistory=out["short_history"],
                              historyRiskDays=out["history_risk_days"] if enough else None, summary=summary,
                              macro=ctx.macro_used.api() if ctx.macro_used and (ctx.macro_used.enabled or ctx.macro_used.index_rate is not None) else None)


def compare_variants(db: Session, u: User, body: CompareIn) -> CompareOut:
    ctx = context_for(db, u)
    days = (date.fromisoformat(body.until) - ctx.as_of).days
    if not 7 <= days <= 180:
        raise ApiError(422, "Выберите дату от недели до полугода вперёд")
    variants = [[d.model_dump() for d in v.decisions] for v in body.variants]
    try:
        out = decisions.compare(ctx, fc.seed_for(u.id, ctx), days, settings.mc_paths, variants,
                                decisions.loan_table(db, u), fx.factor(db, "USD"))
    except decisions.DecisionError as e:
        raise ApiError(e.status, str(e)) from e
    log_run(db, u, "compare", ctx, {"until": body.until, "variants": variants},
            {"pShortfall": [v["result"]["pShortfall"] for v in out]})
    return CompareOut(as_of=ctx.as_of.isoformat(), until=body.until, model_version=MODEL, variants=out)


def prepay_gap(db: Session, u: User, ob_id: int, amount: float, on: date, mode: str) -> tuple[int, PrepayGapOut | None]:
    """«Will the money last if I repay on this day»: the forecast with the repayment and without it (services/decisions).
    Returns the number of planned payments before the day and the gap check; None for the check when it cannot run."""
    ctx = context_for(db, u)
    day = max(on, date.fromordinal(ctx.as_of.toordinal() + 1))  # today's balance is already known
    ob = next((o for o in ctx.obligations if o.id == ob_id), None)
    if ob is None:
        return 0, None
    after = decisions.payments_before(ctx, ob, day)
    days = min(180, max(60, (day - ctx.as_of).days + 30))
    pay = {"type": "prepay", "enabled": True, "name": "", "amount": amount, "date": day.isoformat(),
           "loanId": str(ob_id), "mode": mode}
    try:
        without, with_ = decisions.compare(ctx, fc.seed_for(u.id, ctx), days, settings.mc_paths, [[], [pay]],
                                           decisions.loan_table(db, u), fx.factor(db, "USD"))
    except decisions.DecisionError:
        return after, None
    r = with_["result"]
    return after, PrepayGapOut(until=date.fromordinal(ctx.as_of.toordinal() + days).isoformat(),
                               firstNegative=r["firstNegative"], firstNegativeWithout=without["result"]["firstNegative"],
                               minBalance=r["minBalance"], minDate=r["minDate"])


def resilience(db: Session, u: User) -> ResilienceOut:
    ctx = context_for(db, u)
    seen = fc.history_days(ctx)
    enough = seen >= fc.PROBABILITY_MIN_DAYS
    odds = fc.chances(ctx, u.id, 90, settings.mc_paths) if enough else None
    r = res.compute(ctx, odds.p if odds else None)
    key = month_key(ctx.as_of)
    snap = db.scalar(select(ResilienceSnapshot).where(ResilienceSnapshot.user_id == u.id, ResilienceSnapshot.month == key))
    if snap:
        snap.score, snap.source = r.score, "computed"
    else:
        db.add(ResilienceSnapshot(user_id=u.id, month=key, score=r.score, source="computed"))
    db.commit()
    return ResilienceOut(as_of=ctx.as_of.isoformat(), model_version=MODEL, score=r.score,
                         pShortfall=None if r.p_shortfall is None else round(r.p_shortfall, 3),
                         pShortfallPlan=None if odds is None or odds.p_plan is None else round(odds.p_plan, 3),
                         dailySpend=odds.daily if odds else None, dailyPlan=odds.daily_plan if odds else None,
                         probabilistic=enough, historyDays=seen, needDays=fc.PROBABILITY_MIN_DAYS,
                         runwayMonths=r.runway_months, components=r.components)


def resilience_history(db: Session, u: User) -> list[ResilienceHistoryPoint]:
    rows = db.scalars(select(ResilienceSnapshot).where(ResilienceSnapshot.user_id == u.id).order_by(ResilienceSnapshot.month)).all()
    return [ResilienceHistoryPoint(month=r.month, score=r.score) for r in rows[-12:]]


def run_scenario(db: Session, u: User, body: ScenarioRunIn) -> ScenarioResultOut:
    ctx = context_for(db, u)
    shocks = [s.model_dump() for s in body.shocks]
    out = scenario_svc.run(ctx, u.id, shocks, body.days, settings.mc_paths)
    log_run(db, u, "scenario", ctx, {"shocks": shocks, "days": body.days},
            {"pBase": out["p_base"], "pScenario": out["p_scenario"]})
    return ScenarioResultOut(as_of=ctx.as_of.isoformat(), model_version=MODEL, base=out["base"], scenario=out["scenario"],
                             deltas=out["deltas"])
