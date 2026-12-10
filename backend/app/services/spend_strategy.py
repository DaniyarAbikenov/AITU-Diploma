"""Spending strategies (SoT-015): three paces of everyday spending on top of the daily limit.

- **max** ("Шиковать"): the largest everyday spending per day that keeps the current money above zero until the next
  payout after the payments, and still leaves the planned contributions of the goals. The limit's own arithmetic
  (services/safe_to_spend.compute) on the limit's own inputs (Snapshot: money, payments, set-aside), with the needs
  counted inside the pace instead of before it and the goals' share of the horizon set aside.
- **normal** ("Нормальный темп"): the average everyday spending per covered day of the last WINDOW_DAYS days
  (money_plan.everyday_ops and covered_days, the owners of "everyday spending" and "days the data speaks about").
- **save** ("Жёстко экономить"): the same average over the necessary categories only (categories.essential_ids).

Order: max >= normal >= save, always: a pace above what the money allows is cut to it and marked `capped`. A history
shorter than ENOUGH_DAYS covered days is marked `low_data`; without any history the stated daily needs stand in for
both paces (`source="stated"`), as in the forecast.

What a pace means for a goal: the money a pace leaves below `max`, per month, goes to the nearest goal on top of its
planned contribution; the date comes from goals.reach, the arithmetic of goals.outlook (the owner of the goal date). `max` leaves nothing extra,
so it never moves a goal. Nothing here is stored; the user's pick is `User.spend_strategy`."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from fractions import Fraction

from sqlalchemy import select

from app.insights.snapshot import GoalView, Snapshot
from app.models import IncomeAllocation
from app.services import categories as categories_svc
from app.services import goals as goal_svc
from app.services import money_plan
from app.services import safe_to_spend as sts_svc

STRATEGIES = ("save", "normal", "max")
WINDOW_DAYS = 90  # three months of history for the average pace
ENOUGH_DAYS = 60  # fewer covered days: the pace is shown with "мало данных"
MONTH_DAYS = 30  # a pace per day times this is the money of a month (as in reserve_days)


@dataclass
class GoalShift:
    goal: GoalView
    base_eta: str  # YYYY-MM with the planned contribution only
    eta: str  # with the money this pace leaves
    extra_monthly_minor: int

    @property
    def months_earlier(self) -> int | None:
        """How many months sooner than with the planned contribution; None when the goal never closes without it."""
        if self.base_eta >= NEVER:
            return None
        return _months(self.eta, self.base_eta)


@dataclass
class Preset:
    id: str
    daily_minor: int | None  # everyday spending per day, tenge minor units, whole tenge
    source: str  # limit | history | stated | none
    capped: bool = False  # the history pace was higher than the next pace up allows
    goal: GoalShift | None = None


@dataclass
class Strategies:
    days: int
    until: date
    history_days: int  # covered days in the window
    low_data: bool
    needs_per_day_minor: int | None
    goal_reserve_minor: int  # set aside for the goals over the horizon
    limit_minor: int  # the daily limit as the hero shows it (after needs)
    presets: list[Preset] = field(default_factory=list)

    def get(self, sid: str) -> Preset:
        return next(p for p in self.presets if p.id == sid)


NEVER = "9999"  # goals.reach gives no date (None) at pace 0 or past NEVER_MONTHS; "9999" compares above a real one


def _months(a: str, b: str) -> int:
    """Months from YYYY-MM `a` to YYYY-MM `b`."""
    (ay, am), (by, bm) = (int(x) for x in a.split("-")), (int(x) for x in b.split("-"))
    return (by - ay) * 12 + (bm - am)


def _tenge(minor: int | Fraction) -> int:
    """Down to whole tenge, as the daily limit."""
    return max(0, int(minor)) // 100 * 100


def goal_reserve(s: Snapshot, days: int) -> dict[int, int]:
    """Goal id -> money the goal plans to get over the `days` of the horizon (monthly contribution × days ÷ 30, not
    more than is left to the target), less what a confirmed payout split already set aside for it (that money is out
    of the limit already). A goal whose account is topped up by a confirmed savings payment is left out: the payment
    is in the limit's payments (SoT-012)."""
    by_payment = {o.account_id for o in s.obligations if o.confirmed and o.kind == "savings" and o.account_id}
    protected = _protected_goals(s)
    out = {}
    for g in s.goals:
        left = g.target_minor - g.saved_minor
        if g.monthly_minor <= 0 or left <= 0 or (g.account_id is not None and g.account_id in by_payment):
            continue
        share = min(left, -(-g.monthly_minor * min(days, MONTH_DAYS) // MONTH_DAYS))
        if (v := share - protected.get(g.id, 0)) > 0:
            out[g.id] = v
    return out


def _protected_goals(s: Snapshot) -> dict[int, int]:
    """Goal id -> money confirmed payout splits set aside for it (inside `Snapshot.protected_minor`)."""
    out: dict[int, int] = {}
    for r in s.db.scalars(select(IncomeAllocation).where(IncomeAllocation.user_id == s.user.id,
                                                         IncomeAllocation.status == "confirmed")):
        for x in r.items:
            if x.get("type") == "goal" and x.get("id"):
                out[int(x["id"])] = out.get(int(x["id"]), 0) + int(x["amountMinor"])
    return out


def ceiling_minor(s: Snapshot, reserve_minor: int) -> int:
    """The `max` pace: the limit's arithmetic on the limit's inputs with the needs inside the pace and the goals'
    share set aside. With no needs and no goals it is the daily limit itself."""
    return sts_svc.compute(s.as_of, s.liquid_minor - s.protected_minor - reserve_minor,
                           [i.day_of_month for i in s.confirmed_incomes], s.sts_monthly(), s.sts_one_off(),
                           None).safe_daily_minor


def history_pace(s: Snapshot, only: set[str] | None = None) -> tuple[int | None, int]:
    """(average everyday spending per covered day of the window, covered days); None without a covered day."""
    start, end = s.as_of - timedelta(days=WINDOW_DAYS), s.as_of - timedelta(days=1)
    days = len(money_plan.covered_days(s, start, end))
    if not days:
        return None, 0
    total = sum(v or 0 for _, v, _ in money_plan.everyday_ops(s, start, end, only))
    return _tenge(Fraction(total, days)), days


def _main_goal(s: Snapshot) -> GoalView | None:
    """The goal the spare money goes to: the nearest deadline among the open ones (as money_plan.targets)."""
    return next((g for g in sorted(s.goals, key=lambda x: (x.deadline, x.id)) if g.saved_minor < g.target_minor), None)


def _shift(s: Snapshot, g: GoalView, extra: int) -> GoalShift:
    def eta(monthly: int) -> str:
        # the goal date at a given monthly amount: goals.reach, the arithmetic of goals.outlook (SoT-013); no own formula
        return goal_svc.reach(g.target_minor, g.saved_minor, monthly, g.deadline, s.as_of)["eta_month"] or NEVER

    return GoalShift(g, eta(g.monthly_minor), eta(g.monthly_minor + extra), extra)


def compute(s: Snapshot) -> Strategies | None:
    """None when the limit itself is not computed (no current account)."""
    st = s.sts
    if st is None:
        return None
    reserve = goal_reserve(s, st.days)
    top = ceiling_minor(s, sum(reserve.values()))
    normal, covered = history_pace(s)
    save, _ = history_pace(s, categories_svc.essential_ids(s.db, s.user.id))
    needs = round(s.need_on(s.as_of)) if s.needs else None
    source = "history"
    if normal is None:
        normal = save = None if needs is None else _tenge(needs)
        source = "stated" if needs is not None else "none"
    presets = [Preset("max", top, "limit")]
    for sid, raw in (("normal", normal), ("save", save)):
        above = presets[-1].daily_minor
        presets.append(Preset(sid, None if raw is None else min(raw, above), source,
                              capped=raw is not None and raw > above))
    out = Strategies(st.days, st.until, covered, covered < ENOUGH_DAYS, needs, sum(reserve.values()),
                     st.safe_daily_minor, list(reversed(presets)))
    if (g := _main_goal(s)) is not None:
        for p in out.presets:
            if p.daily_minor is not None:
                p.goal = _shift(s, g, (top - p.daily_minor) * MONTH_DAYS)
    return out
