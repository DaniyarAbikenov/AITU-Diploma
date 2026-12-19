"""Signals of the addendum 1.1.0 (K201–K204), see docs/insights/review-notes.md."""
from datetime import timedelta

from app.insights.signals import Signal, money, not_ready, signal, tenge
from app.insights.snapshot import Snapshot
from app.models import AmountRule
from app.services.ledger import add_months, month_key


@signal("A001")
def a001(s: Snapshot) -> Signal:
    """pace7 = variable spending of the last 7 days / 7; the ceiling is not a target (BR-13)."""
    if s.sts is None:
        return not_ready("A001", "нет подтверждённых текущих счетов")
    ceiling = s.limit_daily_minor  # the whole day, needs included, as the pace is
    if s.sts.mode != "normal" or ceiling <= 0:
        return Signal("A001", ready=True, triggered=False, evidence_valid=True, period=s.month, root_cause="ceiling")
    # every currency in tenge at the rate of its day, a refund lowers the spending (services/analytics)
    spent = [v for t in s.cashflow_any(s.as_of - timedelta(days=7), s.as_of - timedelta(days=1))
             if t.category_id not in ("housing", "credit") and (v := s.spent(t))]
    if not any(v > 0 for v in spent):
        return not_ready("A001", "нет трат за 7 дней")
    pace = max(0, sum(spent)) // 7
    hit = pace >= 0.9 * ceiling
    return Signal("A001", ready=True, triggered=hit, evidence_valid=True,
                  values={"pace7": money(pace), "ceiling": money(ceiling)},
                  summary=f"За последние 7 дней в среднем {tenge(pace)} в день при потолке {tenge(ceiling)} "
                          f"до {s.sts.until.strftime('%d.%m.%Y')}." if hit else None,
                  entity="liquid", period=s.month, root_cause="ceiling", effort=0.1, urgency=0.3)


@signal("A002")
def a002(s: Snapshot) -> Signal:
    """amount = min(plan surplus, unfunded need of the goals or the reserve) — one source with R042/R109/R092."""
    from app.insights.evaluators.debts_reserve import r092
    from app.insights.evaluators.goals_events import r102
    from app.insights.evaluators.plan import r042
    from app.services.money_plan import set_aside

    if set_aside(s)["amountMinor"] is not None:  # the overview already offers the same free money
        return Signal("A002", ready=True, triggered=False, evidence_valid=True, period=s.month, root_cause="surplus_use")

    plan = r042(s)
    if not plan.ready:
        return not_ready("A002", plan.values.get("notReady", "нет плана месяца"))
    surplus = plan.values["surplus"]["value_minor"]
    goal, reserve = r102(s), r092(s)
    needs = []
    if goal.ready and goal.triggered:
        needs.append(("цель", goal.values["required"]["value_minor"] - goal.values["current"]["value_minor"], goal))
    if reserve.ready and reserve.triggered:
        needs.append(("резерв", reserve.values["gap"]["value_minor"], reserve))
    if surplus <= 0 or not needs:
        return Signal("A002", ready=True, triggered=False, evidence_valid=True, period=s.month, root_cause="surplus_use")
    what, need, src = max(needs, key=lambda x: x[1])
    amount = min(surplus, need)
    hit = amount >= s.th.materialityMinor
    target = "в резерв" if what == "резерв" else "в цель"
    return Signal("A002", ready=True, triggered=hit, evidence_valid=True,
                  values={"amount": money(amount), "surplus": money(surplus)}, evidence_ids=src.evidence_ids,
                  summary=f"По плану месяца свободно {tenge(surplus)}; {target} не хватает — можно направить до {tenge(amount)}."
                  if hit else None,
                  entity="month", period=s.month, root_cause="surplus_use", impact_minor=amount, effort=0.3)


@signal("A003")
def a003(s: Snapshot) -> Signal:
    """Items with a «percent of income» rule: income came this month, the amount for the month is not paid yet."""
    from sqlalchemy import select

    rules = list(s.db.scalars(select(AmountRule).where(AmountRule.user_id == s.user.id,
                                                       AmountRule.kind == "percent_income")))
    if not rules:
        return not_ready("A003", "нет правил «процент от дохода»")
    first = s.as_of.replace(day=1)
    income = s.income_minor(first, s.as_of)
    if income <= 0:
        return Signal("A003", ready=True, triggered=False, evidence_valid=True, period=s.month, root_cause="tax_set_aside")
    due = []
    for r in {(x.target_type, x.target_id) for x in rules}:
        tt, tid = r
        if tt == "planned":
            p = next((x for x in s.planned if x.id == tid), None)
            if p is not None and p.due_on <= add_months(first, 2) and s.planned_left_minor(p) > 0:
                due.append((p.name, s.planned_left_minor(p), f"planned:{p.id}"))
        else:
            o = next((x for x in s.obligations if x.id == tid and x.confirmed and x.active_in(s.month)), None)
            amt = s.rule_amount_minor("obligation", tid, s.month) if o else None
            if o and amt:
                due.append((o.name, amt, f"obligation:{o.id}"))
    if not due:
        return Signal("A003", ready=True, triggered=False, evidence_valid=True, period=s.month, root_cause="tax_set_aside")
    total = sum(a for _, a, _ in due)
    return Signal("A003", ready=True, triggered=True, evidence_valid=True,
                  values={"setAside": money(total), "incomeMonth": money(income)}, evidence_ids=[e for *_, e in due],
                  summary=f"В {month_key(first)} пришло {tenge(income)}; по вашему правилу к оплате: "
                          + "; ".join(f"«{n}» {tenge(a)}" for n, a, _ in due) + ".",
                  entity="tax", period=s.month, root_cause="tax_set_aside", impact_minor=total, urgency=0.5)


@signal("A004")
def a004(s: Snapshot) -> Signal:
    """Guard for debt advice on the last complete month, the same point as the debts screen (services/dti): income
    missing, below half of the cautious expected income, or below the loan payments of the month."""
    from app.services import dti

    first = add_months(s.as_of.replace(day=1), -1)
    m = dti.month(s.db, s.user, month_key(first))
    if not m.payments:
        return not_ready("A004", "нет платежей по кредитам за прошлый месяц")
    bad = m.status != "ok"
    return Signal("A004", ready=True, triggered=bad, evidence_valid=True,
                  values={"income": money(m.income), "payments": money(m.debt),
                          "expected": money(m.expected) if m.expected else None},
                  summary=(f"За {m.key} в операциях дохода {tenge(m.income)}"
                           + (f" при ожидаемом {tenge(m.expected)}" if m.expected else "")
                           + f", а платежи по кредитам {tenge(m.debt)}. Часть поступлений может быть помечена как переводы "
                             f"между своими счетами или не загружена.") if bad else None,
                  entity="debts", period=s.month, root_cause="debt_income_check", effort=0.3, urgency=0.4)


TOPUP_AHEAD_DAYS = 5  # the reminder shows this many days before the day of the top-up


@signal("A005")
def a005(s: Snapshot) -> Signal:
    """Monthly top-up of a savings deposit (housing savings): confirmed «savings» payments of this month whose day is
    within TOPUP_AHEAD_DAYS or past and that the deposit's top-ups or the user's mark have not covered yet."""
    from app.services.safe_to_spend import monthly_date

    items = [o for o in s.obligations if o.kind == "savings" and o.confirmed and o.active_in(s.month)]
    if not items:
        return not_ready("A005", "нет подтверждённых пополнений накоплений")
    due = []
    for o in items:
        day = monthly_date(s.as_of.year, s.as_of.month, o.day_of_month)
        if day - timedelta(days=TOPUP_AHEAD_DAYS) <= s.as_of and not s.obligation_settled(o, s.month):
            left = s.obligation_left_minor(o, s.month)
            if left > 0:
                due.append((o, day, left))
    total = sum(left for *_, left in due)
    return Signal("A005", ready=True, triggered=bool(due), evidence_valid=True, values={"amount": money(total)},
                  evidence_ids=[f"obligation:{o.id}" for o, *_ in due],
                  summary="Пора пополнить: " + "; ".join(f"«{o.name}» на {tenge(left)} до {d.strftime('%d.%m.%Y')}"
                                                         for o, d, left in due) + "." if due else None,
                  entity="topup", period=s.month, root_cause="topup_due", impact_minor=total, effort=0.1, urgency=0.7)
