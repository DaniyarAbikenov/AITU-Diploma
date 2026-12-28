"""The plan as the overview shows it: the daily limit and its parts, the reserve, the spending paces, the basis of a month."""
import calendar

from sqlalchemy.orm import Session

from app.core.money import to_major
from app.insights.snapshot import Snapshot
from app.models import DailyNeed, User
from app.services import basis, limit_chance, limit_inputs, limit_messages, spend_strategy
from app.services import money_plan as svc
from app.services import plan_money as pm
from app.services.accounts import is_liquid
from app.services.allocations import items_out


def _need(n: DailyNeed, s: Snapshot) -> dict:
    per_day = s.need_per_day(n, s.as_of)  # the other period is derived from the days of the current month
    days = calendar.monthrange(s.as_of.year, s.as_of.month)[1]
    return {"id": str(n.id), "name": n.name, "amount": to_major(n.amount_minor), "period": n.period,
            "coveredBy": n.covered_by, "skipped": s._covered(n),
            "perDay": to_major(round(per_day)), "perMonth": to_major(round(per_day * days))}


def money_plan(db: Session, u: User) -> dict:
    s = Snapshot(db, u)
    tags = limit_inputs.find(s)
    ev = svc.everyday_fact(s)
    odds = limit_chance.safe(s)
    st, aside, sug = s.sts, svc.set_aside(s), svc.suggested_daily_minor(s)
    strategies = _strategies(s)
    chosen = next((x for x in (strategies or {}).get("items", []) if x["id"] == s.user.spend_strategy), None)
    if chosen is not None and chosen["setAside"] is not None:  # the plan of the month under the pace the person picked
        aside = svc.set_aside(s, round(chosen["daily"] * 100))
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
            # what the limit rests on beyond the accounts: planned one-off incomes that are not received yet and count
            # from the day after, and the day whose money per day fixes the limit (the screen explains it, never re-adds)
            "incoming": [{"date": d.isoformat(), "amount": to_major(v)} for d, v in sorted(s.planned_income.items())
                         if d < st.until],
            "tightDay": st.tight_day, "tightLeft": to_major(st.tight_left_minor),
            "tightPayments": to_major(st.tight_payments_minor), "tightNeeds": to_major(st.tight_needs_minor),
            "tightIncome": to_major(st.tight_income_minor),
            # the whole daily budget (needs included) and what of it is free over the needs
            "limitDaily": to_major(s.limit_daily_minor), "freeDaily": to_major(st.safe_daily_minor),
            "payments": [{"date": p.due.isoformat(), "name": p.name, "amount": to_major(p.amount_minor)}
                         for p in st.payments],
            # the mode and what it needs on the screen (domain/safe_to_spend): the screens do not work it out again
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
                     "missing": aside["missing"], "items": items_out(aside["items"]), "days": svc.SET_ASIDE_DAYS,
                     "hasTargets": bool(svc.targets(s)),
                     "strategy": s.user.spend_strategy if chosen is not None and chosen["setAside"] is not None else None},
        "strategies": strategies}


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
                       "setAside": _money(p.set_aside_minor), "setAsideItems": items_out(p.set_aside_items),
                       "goal": goal(p)} for p in out.presets]}


def _money(minor: int | None):
    return None if minor is None else to_major(minor)


def profile_basis(db: Session, u: User, month: str | None) -> dict:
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


