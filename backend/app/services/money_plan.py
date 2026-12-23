"""One server calculation behind the overview: needs, the spending limit and what could be set aside."""
from collections.abc import Callable
from datetime import date, timedelta
from fractions import Fraction
from statistics import median

from sqlalchemy import select

from app.domain import safe_to_spend as sts_svc
from app.domain.months import add_months
from app.domain.safe_to_spend import monthly_date, next_monthly, payout_window
from app.domain.safe_to_spend import next_monthly as sts_next_monthly
from app.domain.safe_to_spend import next_payout as sts_next_payout
from app.insights.snapshot import Snapshot
from app.models import PlannedSettlement, Transaction
from app.services import analytics, fx, income_links
from app.services import plan_money as pm
from app.services.basis import is_everyday_payment

SET_ASIDE_DAYS = 35  # more than one month: covers both payouts and every monthly payment at least once
NOT_DAILY = {"housing", "credit", "savings"}
AWAITED_DAYS = 3  # a payout of today or of the last days may still be on its way; also how early it may come


def covered_days(s: Snapshot, start: date, end: date) -> set[date]:
    """Days the data speaks about: inside an imported statement or with at least one operation."""
    days = {s.day(t) for t in s.transactions if start <= s.day(t) <= end}
    for b in s.batches:
        if b.status == "done" and b.period_from and b.period_to:
            a, z = max(start, b.period_from), min(end, b.period_to)
            days |= {a + timedelta(days=k) for k in range((z - a).days + 1)}
    return days


def everyday_ops(s: Snapshot, start: date, end: date,
                 only: set[str] | None = None, want: Callable[[Transaction], bool] | None = None) -> list[tuple[date, int | None, str]]:
    """Everyday spending operations as (day, tenge minor or None without a rate, currency): no housing, loans, confirmed
    payments, paid planned items, one-off expenses the user marked («внеплановый») and moves between own accounts. Spending by the rule of the month totals
    (services/analytics.spending): the type the user set wins over the sign, so a refund marked "expense" counts
    negative. Foreign money by the official rate of that day, else by the current one. `only`: these categories only
    (the spending strategies read the necessary ones, SoT-015); `want`: these operations only (the limit's needs)."""
    paid = set(s.db.scalars(select(PlannedSettlement.transaction_id).where(PlannedSettlement.user_id == s.user.id)))
    # linked by a mask: a payment, not everyday spending (unless the payment itself is everyday, like food)
    paid |= {p.transaction.id for p in s.paid_links
             if p.obligation.confirmed and not is_everyday_payment(s, p.obligation, s.month)}
    names = [o.name.lower() for o in s.obligations if o.confirmed and not is_everyday_payment(s, o, s.month)]
    out = []
    for t in s.transactions:
        d, m = s.day(t), t.merchant.lower()
        if not (start <= d <= end) or s.is_own_transfer(t) or t.category_id in NOT_DAILY or t.id in paid or t.unplanned:
            continue
        if (only is not None and t.category_id not in only) or (want is not None and not want(t)):
            continue
        spent = analytics.spending(t.user_kind, s.amount(t), t.savings_topup)
        if not spent or (m and any(n in m or m in n for n in names)):
            continue
        out.append((d, fx.event_kzt(s.db, spent, t.currency, d), t.currency))
    return out


def everyday_fact(s: Snapshot) -> dict | None:
    """Average everyday spending per covered day of this month; None when no day is covered."""
    start = s.as_of.replace(day=1)
    days = covered_days(s, start, s.as_of)
    if not days:
        return None
    ops = everyday_ops(s, start, s.as_of)
    total = sum(v for _, v, _ in ops if v is not None)
    last = max((s.day(t) for t in s.transactions if start <= s.day(t) <= s.as_of), default=None)
    return {"totalMinor": total, "days": len(days), "perDayMinor": round(Fraction(total, len(days))), "from": start,
            "to": s.as_of, "lastOperation": last, "calendarDays": s.as_of.day,
            "foreignMinor": sum(v for _, v, c in ops if v is not None and c != "KZT"),
            "unconverted": sum(1 for _, v, _ in ops if v is None)}


def last_week(s: Snapshot) -> dict | None:
    """Everyday spending of the seven days that end with the latest operation, the days the daily limit is meant for.
    None without a single operation."""
    end = max((s.day(t) for t in s.transactions if s.day(t) <= s.as_of), default=None)
    if end is None:
        return None
    start = end - timedelta(days=6)
    per = {start + timedelta(days=n): 0 for n in range(7)}
    for d, v, _ in everyday_ops(s, start, end):
        per[d] += v or 0
    return {d: max(0, v) for d, v in per.items()}


def suggested_daily_minor(s: Snapshot) -> int | None:
    """Median everyday spending per covered day over 60 days; None with fewer than 30 covered days."""
    start, end = s.as_of - timedelta(days=60), s.as_of - timedelta(days=1)
    per = dict.fromkeys(covered_days(s, start, end), 0)
    if len(per) < 30:
        return None
    for d, v, _ in everyday_ops(s, start, end):
        per[d] += v or 0
    return int(median(per.values()))


def lowest_balance(s: Snapshot, pace_minor: int | None = None) -> int:
    """Lowest projected free money over SET_ASIDE_DAYS: payments and needs first, incomes by their lower bound.
    `pace_minor`: a chosen spending pace per day (services/spend_strategy); a day costs the pace when it is above the needs
    (the pace already contains them)."""
    flows: dict[date, int] = {}
    end = s.as_of + timedelta(days=SET_ASIDE_DAYS - 1)

    def add(d: date, v: int) -> None:
        flows[d] = flows.get(d, 0) + v

    for p in sts_svc.payments_in(s.as_of, SET_ASIDE_DAYS, s.sts_monthly(), []):  # the limit's own rule for the day of a payment
        add(p.due, -p.amount_minor)
    for p in s.sts_one_off():
        if max(p.due, s.as_of) <= end:
            add(max(p.due, s.as_of), -p.amount_minor)
    for i in s.confirmed_incomes:
        d = sts_next_payout(s.as_of + timedelta(days=1), i.day_of_month, s.settled_payouts)
        while d <= end:
            add(d + timedelta(days=1), pm.inc_low(s.db, i, f"{d.year}-{d.month:02d}"))  # spent before received on the same day
            d = next_monthly(d + timedelta(days=1), i.day_of_month)
    free = s.liquid_minor - s.protected_minor
    low, needs = free, Fraction(0)
    for k in range(SET_ASIDE_DAYS):
        d = s.as_of + timedelta(days=k)
        free += flows.get(d, 0)
        needs += max(s.need_on(d), pace_minor or 0)
        low = min(low, free - round(needs))
    return low


def awaited_payouts(s: Snapshot) -> list[tuple]:
    """Confirmed payouts dated today or in the last AWAITED_DAYS days with no matching income operation yet, as
    (source, date). The limit counts them nowhere: the money is not on the accounts and the horizon already runs to
    the next payout. An operation the user linked to the payout settles it; otherwise one matches by the payout's name
    or by at least half of its lower bound."""
    return [(i, d) for i, d in _unmatched(s, 0, AWAITED_DAYS, AWAITED_DAYS)
            if not (i.late_period == d and i.late_until and i.late_until > s.as_of)]


def arrived_early(s: Snapshot) -> frozenset[date]:
    """Payouts with a range of days whose money is already on the accounts, before the last of those days: the limit
    runs to the payout after them instead of spending the whole salary by that day."""
    out, used = set(), {r.transaction.id for r in income_links.receipts(s.db, s.user)}
    start = s.as_of + timedelta(days=1)
    for i in s.confirmed_incomes:
        if not i.day_from:
            continue
        d = sts_next_monthly(start, i.day_of_month)
        first = payout_window(d, i.day_from)[0]
        if first <= s.as_of and i.pays_in(f"{d.year}-{d.month:02d}"):
            got = next((t for t in s.cashflow_any(first, s.as_of) if t.id not in used and _is_payout(s, t, i, d)), None)
            if got is not None:
                used.add(got.id)
                out.add(d)
    return frozenset(out)


def late_payouts(s: Snapshot) -> list[tuple]:
    """Confirmed payouts that did not come: more than `income.grace_days` days late. Said only when the data can know it:
    statements cover the date and the days of grace after it, and the previous payout of the source is seen on the
    accounts (a salary paid to a bank that is not loaded here is never «late»). Money that came up to a week early
    settles it. It is a question to the user: the limit keeps the next payout of the source until they answer. A payout
    they said is delayed is not asked about until its new date and the days of grace pass."""
    grace = int(s.limit_settings["income.grace_days"])
    out = []
    for i, d in _unmatched(s, grace + 1, 31):
        if i.late_period == d and i.late_until and (s.as_of - i.late_until).days <= grace:
            continue
        loaded = all(any(b.status == "done" and b.period_from and b.period_to and b.period_from <= x <= b.period_to
                         for b in s.batches) for x in (d + timedelta(days=n) for n in range(grace + 1)))
        if loaded and any(_is_payout(s, t, i, d) for t in s.cashflow_any(d - timedelta(days=45), d - timedelta(days=15))):
            out.append((i, d))
    return out


def delayed_payouts(s: Snapshot) -> list[tuple]:
    """Payouts the user said will come later, as (source, new date), while the date is ahead and the money is not seen."""
    return [(i, i.late_until) for i, d in _unmatched(s, 0, 31)
            if i.late_period == d and i.late_until and i.late_until > s.as_of]


def unproven_alimony(s: Snapshot) -> list:
    """Alimony the limit does not wait for: the last two payouts in a row are not seen on the accounts."""
    grace = int(s.limit_settings["income.grace_days"])
    picked, out = income_links.by_payout(s.db, s.user), []
    for i in s.confirmed_incomes:
        if i.kind != "alimony":
            continue
        dates = [monthly_date(m.year, m.month, i.day_of_month) for m in (add_months(s.as_of.replace(day=1), -k) for k in range(4))]
        due = [d for d in dates if d + timedelta(days=grace) < s.as_of][:2]
        if not all(picked.get((i.id, d)) or any(_is_alimony(s, t, i, d) for t in s.cashflow_any(
                d - timedelta(days=7), d + timedelta(days=15))) for d in due):
            out.append(i)
    return out


def _is_alimony(s: Snapshot, t: Transaction, i, d: date) -> bool:
    """By the payer's name or an amount near the expected one: a salary is bigger and is not it."""
    low, got = pm.inc_low(s.db, i, f"{d.year}-{d.month:02d}"), s.tenge(t) or 0
    return _is_payout(s, t, i, d) and (t.merchant.strip().lower() == i.name.strip().lower() or 2 * got <= 3 * low)


def _is_payout(s: Snapshot, t: Transaction, i, d: date) -> bool:
    """An income operation that looks like the payout of `d`: by its name, or by at least half of its lower bound."""
    got = s.tenge(t) or 0
    return analytics.is_received_income(t.user_kind, t.category_id, got) and (
        t.merchant.strip().lower() == i.name.strip().lower() or 2 * got >= pm.inc_low(s.db, i, f"{d.year}-{d.month:02d}"))


def _unmatched(s: Snapshot, min_days: int, max_days: int, early: int | None = None) -> list[tuple]:
    """early: how many days before the date the money settles it; None = the days of the payout (sts.payout_window)."""
    due = []
    for i in s.incomes:  # one that ended last month may still be awaited
        if not i.confirmed:
            continue
        d = monthly_date(s.as_of.year, s.as_of.month, i.day_of_month)
        if d > s.as_of:
            before = s.as_of.replace(day=1) - timedelta(days=1)
            d = monthly_date(before.year, before.month, i.day_of_month)
        if min_days <= (s.as_of - d).days <= max_days and i.pays_in(f"{d.year}-{d.month:02d}"):
            due.append((i, d))
    picked = income_links.by_payout(s.db, s.user)
    # an operation the user linked to a payout answers only for that payout
    used, out = {t.id for ts in picked.values() for t in ts}, []
    for i, d in sorted(due, key=lambda x: (x[1], x[0].id)):
        if picked.get((i.id, d)):
            continue
        # a payout in another currency arrives in tenge at the rate of its day
        since = payout_window(d, i.day_from)[0] if early is None else d - timedelta(days=early)
        got = next((t for t in s.cashflow_any(since, s.as_of)
                    if t.id not in used and _is_payout(s, t, i, d)), None)
        if got is None:
            out.append((i, d))
        else:
            used.add(got.id)  # one operation answers for one payout
    return out


def expected_incomes(s: Snapshot, end: date) -> list[dict]:
    """Money to show as expected: awaited payouts (see above) and, after today up to `end`, detected
    payouts waiting for a decision (lower bound, FR-29) and open planned incomes (by the end of their window; the limit counts these too, from the day after)."""
    out = [{"type": "due", "id": str(i.id), "name": i.name, "date": d,
            "amountMinor": pm.inc_low(s.db, i, f"{d.year}-{d.month:02d}")}
           for i, d in awaited_payouts(s)]
    for i in s.incomes:
        if i.confirmed:
            continue
        d = next_monthly(s.as_of + timedelta(days=1), i.day_of_month)
        while d <= end:
            if amount := pm.inc_low(s.db, i, f"{d.year}-{d.month:02d}"):
                out.append({"type": "regular", "id": str(i.id), "name": i.name, "date": d, "amountMinor": amount})
            d = next_monthly(d + timedelta(days=1), i.day_of_month)
    for p in s.planned:
        if p.direction == "income" and s.as_of < (d := p.due_to or p.due_on) <= end:
            if (left := s.planned_left_minor(p)) > 0:
                out.append({"type": "planned", "id": str(p.id), "name": p.name, "date": d, "amountMinor": left})
    return sorted(out, key=lambda x: x["date"])


def deficit_with_expected(s: Snapshot, expected: list[dict]) -> int:
    """For the wording only: would the payments and needs of the limit's horizon still be short if the expected money
    arrived on its dates? A day's spending comes before that day's income. The limit itself stays as computed."""
    st = s.sts
    # an awaited payout of an earlier day can arrive today at the soonest; spendable from the day after, as in the limit
    arrives = sts_svc.income_by_day(s.as_of, st.days, [(max(x["date"], s.as_of), x["amountMinor"]) for x in expected])
    return sts_svc.deficit(st.balance_minor, st.due, arrives)


def targets(s: Snapshot) -> list[dict]:
    """Where money is missing: reserve first (global policy), then goals by the closest deadline."""
    out = []
    if s.essential_minor and s.savings_total_minor is not None:
        goal = int(s.th.targetReserveMonths * s.essential_minor)
        if goal > s.savings_total_minor:
            out.append({"type": "reserve", "id": None, "name": "Резерв", "needMinor": goal - s.savings_total_minor})
    for g in sorted(s.goals, key=lambda x: (x.deadline, x.id)):
        if g.saved_minor < g.target_minor:
            out.append({"type": "goal", "id": str(g.id), "name": g.name, "needMinor": g.target_minor - g.saved_minor})
    return out


def distribute(pool: int, where: list[dict]) -> list[dict]:
    out = []
    for t in where:
        a = min(pool, t["needMinor"])
        if a > 0:
            out.append({**t, "amountMinor": a})
            pool -= a
    return out


def set_aside(s: Snapshot, pace_minor: int | None = None) -> dict:
    """Suggestion only. Not computed while an input is unknown: needs and a confirmed income are required.
    With `pace_minor` the same suggestion for a spending pace (the strategies, SoT-015)."""
    missing = []
    if s.liquid_minor is None:
        missing.append("accounts")
    if not s.essential.everyday_known:
        missing.append("needs")
    if not s.confirmed_incomes:
        missing.append("income")
    if missing:
        return {"amountMinor": None, "missing": missing, "items": [], "freeMinor": None}
    free = max(0, lowest_balance(s, pace_minor))
    items = distribute(free, targets(s))
    return {"amountMinor": sum(x["amountMinor"] for x in items), "missing": [], "items": items, "freeMinor": free}
