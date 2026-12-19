"""Overview plan, everyday needs and the user's rules for splitting a payout. Nothing here moves money."""
import calendar
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import ApiError
from app.core.inputs import Month, PathId, parse_id
from app.core.money import to_major, to_minor
from app.core.security import current_user
from app.insights.snapshot import Snapshot
from app.models import AllocationRule, DailyNeed, IncomeAllocation, Transaction, User
from app.schemas import InModel, Ok
from app.services import analytics, basis
from app.services import limit_chance, limit_inputs, limit_messages, spend_strategy
from app.services import money_plan as svc
from app.services import plan_money as pm
from app.services.accounts import is_liquid

router = APIRouter(tags=["planning"])
PROPOSAL_DAYS = 14


class NeedIn(InModel):
    name: str = Field(min_length=1, max_length=80)
    amount: float = Field(gt=0, le=1e9)
    period: Literal["day", "month"] = "day"
    coveredBy: str | None = Field(default=None, pattern=r"^(ob|pl)_[0-9]{1,15}$")


class StrategyIn(InModel):
    strategy: Literal["save", "normal", "max"] | None


class RuleIn(InModel):
    name: str = Field(min_length=1, max_length=80)
    kind: Literal["tax", "reserve", "goals"]
    mode: Literal["percent", "fixed"]
    value: float = Field(gt=0, le=1e9)


def _need(n: DailyNeed, s: Snapshot) -> dict:
    per_day = s.need_per_day(n, s.as_of)  # the other period is derived from the days of the current month
    days = calendar.monthrange(s.as_of.year, s.as_of.month)[1]
    return {"id": str(n.id), "name": n.name, "amount": to_major(n.amount_minor), "period": n.period,
            "coveredBy": n.covered_by, "skipped": s._covered(n),
            "perDay": to_major(round(per_day)), "perMonth": to_major(round(per_day * days))}


def _items(items: list[dict]) -> list[dict]:
    """`rule` says which of the user's rules put this sum aside (items confirmed earlier may not carry it)."""
    return [{"type": x["type"], "id": x.get("id"), "name": x["name"], "amount": to_major(x["amountMinor"]), "rule": x.get("rule")}
            for x in items]


@router.get("/money-plan")
def money_plan(u: User = Depends(current_user), db: Session = Depends(get_db)):
    s = Snapshot(db, u)
    tags = limit_inputs.find(s)
    ev = svc.everyday_fact(s)
    odds = limit_chance.safe(s)
    st, aside, sug = s.sts, svc.set_aside(s), svc.suggested_daily_minor(s)
    week = svc.last_week(s)
    foreign = sum(s.available_kzt_minor(a) for a in s.usable_accounts
                  if is_liquid(a, s.goal_account_ids) and a.currency != "KZT")
    expected = [] if st is None else svc.expected_incomes(s, st.until)
    return {
        "asOf": s.as_of.isoformat(),
        "liquid": None if s.liquid_minor is None else to_major(s.liquid_minor), "liquidForeign": to_major(foreign),
        "protected": to_major(s.limit_held_minor),
        "liquidAccounts": _liquid_accounts(s),
        "protectedItems": [{"name": name, "amount": to_major(amount)} for name, amount in s.protected_items()],
        "plan": None if st is None else {
            "days": st.days, "until": st.until.isoformat(), "horizon": st.horizon, "committed": to_major(st.committed_minor),
            "needs": to_major(st.needs_minor), "safeDaily": to_major(st.safe_daily_minor),
            "deficit": to_major(st.deficit_minor),
            # the whole daily budget (needs included) and what of it is free over the needs
            "limitDaily": to_major(s.limit_daily_minor), "freeDaily": to_major(st.safe_daily_minor),
            "payments": [{"date": p.due.isoformat(), "name": p.name, "amount": to_major(p.amount_minor)}
                         for p in st.payments],
            # the mode and what it needs on the screen (services/safe_to_spend): the screens do not work it out again
            "mode": st.mode, "needsDaily": to_major(st.needs_daily_minor), "needsSource": s.limit_needs.source,
            "deficitDate": st.first_deficit_day.isoformat() if st.first_deficit_day else None,
            "runwayDays": st.runway_days, "paymentsCover": to_major(st.payments_cover_minor),
            "paymentOrder": [{"date": x.payment.due.isoformat(), "name": x.payment.name,
                              "amount": to_major(x.payment.amount_minor), "level": x.level, "covered": x.covered}
                             for x in st.payment_order],
            "skipped": [{"name": p.name, "amount": to_major(p.amount_minor)} for p in st.skipped],
            "dependents": s.limit_needs.dependents,
            "windfall": None if s.windfall is None else {
                "id": str(s.windfall[0].id), "held": to_major(s.windfall[1]), "include": s.windfall[0].windfall_include},
            # the limit with a probability, next to the simple one (an experiment): the main figure stays `limitDaily`
            "odds": None if odds is None else {"limitDaily": to_major(odds.limit_daily_minor),
                                               "chance": round(odds.chance, 3), "confidence": round(1 - odds.alpha, 3),
                                               "delaysKnown": odds.delays_known, "delaysVary": odds.delays_vary},
            # payouts that did not come: the screen asks what happened, the limit changes only by the answer
            "late": [{"id": str(i.id), "name": i.name, "date": d.isoformat(),
                      "amount": to_major(pm.inc_low(db, i, f"{d.year}-{d.month:02d}"))} for i, d in s.late_incomes],
            "tags": list(tags), "message": limit_messages.message(s, tags)},
        # money on the accounts as the overview shows it: the screens read these, they do not add up accounts
        "accounts": {"savings": _money(s.savings_available_minor), "total": _money(s.total_minor),
                     "onGoalAccounts": to_major(s.on_goal_accounts_minor), "frozen": to_major(s.frozen_total_minor),
                     "reserve": _reserve(s),
                     "reserveDays": s.reserve_days(),
                     "reserveDaysWithEarly": s.reserve_days(early=True) if any(
                         s.frozen_kzt_minor(a) for a in s.usable_accounts
                         if a.early_withdrawal in ("yes", "lose_interest")) else None},
        "expected": None if st is None else {
            "deficit": to_major(svc.deficit_with_expected(s, expected)),
            "items": [{"type": x["type"], "id": x["id"], "name": x["name"], "date": x["date"].isoformat(),
                       "amount": to_major(x["amountMinor"])} for x in expected]},
        "everydayKnown": s.essential.everyday_known,
        # the overview's little chart: the last seven days of everyday spending next to the daily limit
        "week": None if week is None else [{"date": d.isoformat(), "amount": to_major(v)} for d, v in week.items()],
        "needs": [_need(n, s) for n in s.needs], "needToday": to_major(round(s.need_on(s.as_of))) if s.needs else None,
        "everyday": None if ev is None else {
            "perDay": to_major(ev["perDayMinor"]), "total": to_major(ev["totalMinor"]), "days": ev["days"],
            "calendarDays": ev["calendarDays"], "from": ev["from"].isoformat(), "to": ev["to"].isoformat(),
            "lastOperation": ev["lastOperation"].isoformat() if ev["lastOperation"] else None,
            "foreign": to_major(ev["foreignMinor"]), "unconverted": ev["unconverted"]},
        "suggestedDaily": None if sug is None else to_major(sug),
        "setAside": {"amount": None if aside["amountMinor"] is None else to_major(aside["amountMinor"]),
                     "free": None if aside["freeMinor"] is None else to_major(aside["freeMinor"]),
                     "missing": aside["missing"], "items": _items(aside["items"]), "days": svc.SET_ASIDE_DAYS,
                     "hasTargets": bool(svc.targets(s))},
        "strategies": _strategies(s)}


def _liquid_accounts(s: Snapshot) -> list[dict]:
    """The accounts behind `liquid`, each with its available part: their tenge add up to it. A deposit that is frozen
    whole has nothing to spend and is not listed."""
    out = []
    for a in s.usable_accounts:
        if not is_liquid(a, s.goal_account_ids):
            continue
        kzt = s.available_kzt_minor(a)
        if not kzt and s.frozen_kzt_minor(a):
            continue
        view = s.account_views[a.id]
        out.append({"id": str(a.id), "bank": a.bank, "name": a.name, "kind": a.kind, "currency": a.currency,
                    "amount": view.availableBalance if view.availableBalance is not None else view.currentBalance,
                    "amountKzt": to_major(kzt)})
    return out


def _reserve(s: Snapshot) -> dict:
    """The savings reserve as the overview draws it: the days are those of `Snapshot.reserve_days`, the target is the
    reserve policy the set-aside suggestion fills (services/money_plan.targets)."""
    savings, essential = s.savings_available_minor, s.essential_minor
    months = s.th.targetReserveMonths
    missing = None
    if savings is not None and essential is not None and essential > 0:
        missing = max(0, round(months * essential) - (savings - s.earmarked_savings_minor))
    return {"days": s.reserve_days(), "earmarked": _money(s.earmarked_savings_minor or None), "onGoals": _money(s.goals_available_minor or None), "savings": _money(savings), "essentialMonth": _money(essential),
            "targetDays": round(months * 30), "missingToTarget": _money(missing)}


def _strategies(s: Snapshot) -> dict | None:
    """The three spending paces on top of the limit (services/spend_strategy, SoT-015): the screen only shows them."""
    out = spend_strategy.compute(s)
    if out is None:
        return None

    def goal(p: spend_strategy.Preset) -> dict | None:
        if p.goal is None:
            return None
        g = p.goal
        return {"id": str(g.goal.id), "name": g.goal.name, "baseEta": None if g.base_eta == spend_strategy.NEVER else g.base_eta,
                "eta": None if g.eta == spend_strategy.NEVER else g.eta, "monthsEarlier": g.months_earlier,
                "extraMonthly": to_major(g.extra_monthly_minor)}

    return {"chosen": s.user.spend_strategy, "days": out.days, "until": out.until.isoformat(),
            "historyDays": out.history_days, "lowData": out.low_data, "windowDays": out.window_days,
            "enoughDays": out.enough_days,
            "needsPerDay": _money(out.needs_per_day_minor), "goalReserve": to_major(out.goal_reserve_minor),
            "items": [{"id": p.id, "daily": _money(p.daily_minor), "source": p.source, "capped": p.capped,
                       "goal": goal(p)} for p in out.presets]}


class WindfallIn(InModel):
    transactionId: str = Field(max_length=20)
    include: bool


@router.put("/money-plan/strategy", response_model=Ok)
def put_strategy(body: StrategyIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """The strategy the user picked; null = none. It changes no figure: the paces are computed the same either way."""
    u.spend_strategy = body.strategy
    db.commit()
    return Ok()


@router.put("/money-plan/windfall", response_model=Ok)
def put_windfall(body: WindfallIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """A big one-off income: take all of it into the daily limit, or keep a part aside until a decision again."""
    t = db.get(Transaction, n) if (n := parse_id(body.transactionId)) else None
    if t is None or t.user_id != u.id:
        raise ApiError(404, "Операция не найдена")
    t.windfall_include = body.include
    db.commit()
    return Ok()


@router.post("/refresh", response_model=Ok)
def refresh(u: User = Depends(current_user)):
    """«Обновить данные»: the answers kept for this person are dropped (the middleware does it after any write), so the
    next read of the limit, the forecast and the cards is calculated again. It changes nothing in the data."""
    return Ok()


def _money(minor: int | None):
    return None if minor is None else to_major(minor)


@router.get("/profile/basis")
def profile_basis(month: Month | None = None, u: User = Depends(current_user),
                  db: Session = Depends(get_db)):
    """How essential expenses and planned income of a month are computed, item by item."""
    s = Snapshot(db, u)
    e, i = basis.essential(s, month), basis.income(s)
    return {
        "month": e.month, "days": basis.month_days(e.month), "asOf": s.as_of.isoformat(),
        "essential": {"value": _money(e.value_minor), "auto": _money(e.auto_minor), "source": e.source,
                      "everydayKnown": e.everyday_known, "manual": _money(u.essential_expenses_minor),
                      "manualOn": u.essential_set_on.isoformat() if u.essential_set_on else None,
                      "items": [{"type": x["type"], "name": x["name"], "amount": to_major(x["amountMinor"]), "note": x["note"],
                                 "perDay": _money(x.get("perDayMinor")), "days": x.get("days")} for x in e.items]},
        "income": {"value": _money(i["valueMinor"]), "auto": _money(i["autoMinor"]), "low": _money(i["lowMinor"]),
                   "high": _money(i["highMinor"]), "source": i["source"], "manual": _money(u.planned_income_minor),
                   "manualOn": u.planned_income_set_on.isoformat() if u.planned_income_set_on else None,
                   "items": [{"name": x["name"], "amount": to_major(x["amountMinor"]), "day": x["day"]} for x in i["items"]]}}


@router.post("/daily-needs", status_code=201, response_model=Ok)
def add_need(body: NeedIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    db.add(DailyNeed(user_id=u.id, name=body.name.strip(), amount_minor=to_minor(body.amount), period=body.period,
                     covered_by=body.coveredBy))
    db.commit()
    return Ok()


def _own_need(db: Session, u: User, need_id: int) -> DailyNeed:
    n = db.get(DailyNeed, need_id)
    if n is None or n.user_id != u.id:
        raise ApiError(404, "Потребность не найдена")
    return n


@router.put("/daily-needs/{need_id}", response_model=Ok)
def put_need(need_id: PathId, body: NeedIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    n = _own_need(db, u, need_id)
    n.name, n.amount_minor, n.period, n.covered_by = body.name.strip(), to_minor(body.amount), body.period, body.coveredBy
    db.commit()
    return Ok()


@router.delete("/daily-needs/{need_id}", response_model=Ok)
def delete_need(need_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(_own_need(db, u, need_id))
    db.commit()
    return Ok()


def _rules(db: Session, u: User) -> list[AllocationRule]:
    return list(db.scalars(select(AllocationRule).where(AllocationRule.user_id == u.id).order_by(AllocationRule.position)))


def _rule(r: AllocationRule) -> dict:
    return {"name": r.name, "kind": r.kind, "mode": r.mode, "value": r.value / 100}


@router.get("/allocation-rules")
def rules(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return [_rule(r) for r in _rules(db, u)]


@router.put("/allocation-rules")
def put_rules(body: list[RuleIn], u: User = Depends(current_user), db: Session = Depends(get_db)):
    if len(body) > 20:
        raise ApiError(422, "Не больше 20 правил")
    if sum(r.value for r in body if r.mode == "percent") > 100:
        raise ApiError(422, "Сумма процентов больше 100")
    db.execute(delete(AllocationRule).where(AllocationRule.user_id == u.id))
    for i, r in enumerate(body):
        db.add(AllocationRule(user_id=u.id, position=i, name=r.name.strip(), kind=r.kind, mode=r.mode,
                              value=round(r.value * 100)))
    db.commit()
    return [_rule(r) for r in _rules(db, u)]


def _rule_text(r: AllocationRule) -> str:
    v = r.value / 100
    return f"«{r.name}»: " + (f"{v:g} % от поступления" if r.mode == "percent" else f"фиксированно {v:,.0f}".replace(",", " ") + " ₸")


def _split(s: Snapshot, rules: list[AllocationRule], amount: int) -> tuple[list[dict], int]:
    left, where = amount, {t["type"] + str(t["id"]): dict(t) for t in svc.targets(s)}
    out: list[dict] = []
    for r in rules:
        want = min(left, amount * r.value // 10_000 if r.mode == "percent" else r.value)
        if r.kind == "tax":
            got = [{"type": "tax", "id": None, "name": r.name, "amountMinor": want}] if want else []
        else:
            kind = "reserve" if r.kind == "reserve" else "goal"
            got = svc.distribute(want, [t for t in where.values() if t["type"] == kind])
            for g in got:
                where[g["type"] + str(g["id"])]["needMinor"] -= g["amountMinor"]
        left -= sum(g["amountMinor"] for g in got)
        out += [{**g, "rule": _rule_text(r)} for g in got]
    return out, left


def _income_ops(s: Snapshot) -> list[Transaction]:
    """Payouts of the last two weeks: earned income as services/analytics decides it (the type the user set, else the
    income category), in every currency; a payout in another currency is split in tenge at the rate of its day."""
    return [t for t in s.cashflow_any(s.as_of - timedelta(days=PROPOSAL_DAYS), s.as_of)
            if analytics.is_received_income(t.user_kind, t.category_id, s.tenge(t) or 0)]


@router.get("/income-allocations")
def proposals(u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Payouts of the last two weeks without a decision, and confirmed splits not marked as done yet."""
    s, rules = Snapshot(db, u), _rules(db, u)
    known = {r.transaction_id: r for r in db.scalars(select(IncomeAllocation).where(IncomeAllocation.user_id == u.id))}
    new = []
    for t in _income_ops(s) if rules else []:
        if t.id not in known:
            items, left = _split(s, rules, s.tenge(t))
            new.append({"transactionId": str(t.id), "date": s.day(t).isoformat(), "name": t.merchant,
                        "amount": to_major(s.tenge(t)), "items": _items(items), "left": to_major(left)})
    return {"proposals": new, "confirmed": [{"transactionId": str(r.transaction_id), "items": _items(r.items)}
                                            for r in known.values() if r.status == "confirmed"]}


class DecisionIn(InModel):
    action: Literal["confirm", "skip", "done"]


@router.post("/income-allocations/{tx_id}", response_model=Ok)
def decide(tx_id: PathId, body: DecisionIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """confirm: protect the proposed sums; skip: no split; done: the user has moved the money, protection ends."""
    s = Snapshot(db, u)
    row = db.scalar(select(IncomeAllocation).where(IncomeAllocation.user_id == u.id,
                                                   IncomeAllocation.transaction_id == tx_id))
    if body.action == "done":
        if row is None or row.status != "confirmed":
            raise ApiError(404, "Подтверждённое распределение не найдено")
        row.status = "done"
    else:
        t = next((x for x in _income_ops(s) if x.id == tx_id), None)
        if t is None:
            raise ApiError(404, "Поступление не найдено")
        if row is not None:
            raise ApiError(409, "По этому поступлению решение уже принято")
        items = _split(s, _rules(db, u), s.tenge(t))[0] if body.action == "confirm" else []
        db.add(IncomeAllocation(user_id=u.id, transaction_id=tx_id, items=items,
                                status="confirmed" if body.action == "confirm" else "skipped"))
    db.commit()
    return Ok()
