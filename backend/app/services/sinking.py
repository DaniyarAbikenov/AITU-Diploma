"""Sinking funds («копилки») for yearly mandatory payments: tuition, insurance, property and vehicle tax, inspection.

A fund is an ordinary goal (`Goal.planned_id` names the payment) so the goals screen, contributions, a linked savings
account and the outlook (SoT-013) all work as for any goal. The payment owns the fund's target and date: amount of the
current occurrence in tenge and its month; `sync` keeps them in step and the API refuses to change them on the goal.

Monthly contribution = (amount − already saved) ÷ months left to the due month, rounded up to 1 000 ₸ — the
arithmetic of `goals.reach` (one owner). Less than a month left (the due month itself) or a date that has passed:
everything left at once. Fully saved: 0.

What the money of a fund does to the other numbers:
- the limit «можно тратить в день» protects what is still to be put aside this month (`reserve_minor`, inside
  `Snapshot.protected_minor`), like a confirmed payout split; not for a payment that falls inside the limit's own
  horizon: there the payment itself is deducted;
- on the due date the payment takes from the current accounts only what the fund does not cover
  (`Snapshot.sts_one_off`): the fund's money is assumed to lie outside them (a savings account; money set aside by word is held out of the limit and the pool, SoT-013);
- the radar (services/gap_radar.py) puts next month's contribution into its calendar and names the funds that will
  not be full by the due date at their pace.
"""
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import calclog
from app.core.money import to_major
from app.domain.months import month_key
from app.models import Goal, GoalContribution, PlannedPayment, User
from app.services import fx
from app.services import goals as goal_svc

# the common yearly payments offered as checkboxes on «Платежи и доходы» (frontend lib/sinking-presets.ts) carry
# their own names; any yearly mandatory expense gets a fund, not only these


def eligible(p: PlannedPayment) -> bool:
    """A yearly mandatory expense by itself; any other expense when the person asked for a fund (`fund_on`)."""
    wanted = p.fund_on is True or (p.repeat == "yearly" and p.mandatory and p.fund_on is not False)
    return wanted and p.direction == "expense" and not p.cancelled


@dataclass(frozen=True)
class Contribution:
    status: str  # saving | last_month | overdue | funded
    monthly_minor: int  # to put aside this month (and each month after, at this pace)
    left_minor: int
    months_left: int


def contribution(amount_minor: int, saved_minor: int, today: date, due: date) -> Contribution:
    """The monthly contribution to have `amount_minor` by `due`."""
    r = goal_svc.reach(amount_minor, saved_minor, 0, month_key(due), today)
    left, months = r["left_minor"], r["months_left"]
    if left == 0:
        status = "funded"
    elif due < today:
        status = "overdue"
    elif months == 0:
        status = "last_month"
    else:
        status = "saving"
    monthly = 0 if left == 0 else (left if months == 0 else r["required_minor"])
    return Contribution(status, monthly, left, months)


def amount_minor(db: Session, p: PlannedPayment) -> int:
    """The current occurrence in tenge: its rule or override, else as entered (as the plan reads it)."""
    from app.services.planned import amount_of

    return fx.kzt(db, amount_of(db, p)[0], p.currency)


def fund_of(db: Session, p: PlannedPayment) -> Goal | None:
    return db.scalar(select(Goal).where(Goal.planned_id == p.id))


def sync(db: Session, user: User, today: date) -> None:
    """One fund per yearly mandatory expense: created when missing, target, month and monthly amount kept in step.
    A fund whose payment is gone or no longer yearly and mandatory becomes an ordinary goal; an empty one is deleted.
    Does not commit."""
    db.flush()
    payments = {p.id: p for p in db.scalars(select(PlannedPayment).where(PlannedPayment.user_id == user.id))}
    funds = {g.planned_id: g for g in db.scalars(select(Goal).where(Goal.user_id == user.id, Goal.planned_id.is_not(None)))}
    for pid, g in funds.items():
        p = payments.get(pid)
        if p is None or not eligible(p):
            release(db, g)
    for p in payments.values():
        if not eligible(p):
            continue
        g = funds.get(p.id)
        if g is None:
            g = Goal(user_id=user.id, name=p.name[:200], target_minor=0, saved_minor=0, monthly_minor=0,
                     deadline=month_key(p.due_on), planned_id=p.id)
            db.add(g)
        g.target_minor = amount_minor(db, p)
        g.deadline = month_key(p.due_on)
        db.flush()
        saved = goal_svc.current_minor(db, g, today) - goal_svc.step_since(db, g, today.replace(day=1), today)
        g.monthly_minor = contribution(g.target_minor, max(0, saved), today, p.due_on).monthly_minor
    db.flush()


def release(db: Session, g: Goal) -> None:
    """The fund no longer has a payment: an empty one is deleted, one with money stays as an ordinary goal."""
    g.planned_id = None
    empty = g.account_id is None and g.saved_minor == 0 and db.scalar(
        select(GoalContribution.id).where(GoalContribution.goal_id == g.id)) is None
    if empty:
        goal_svc.drop_goal(db, g.id)
        db.delete(g)
    db.flush()


def before_delete(db: Session, p: PlannedPayment) -> None:
    """Called before a planned item is deleted: its fund lets go of it first (the goal points at the payment)."""
    g = fund_of(db, p)
    if g is not None:
        release(db, g)


def on_paid(db: Session, p: PlannedPayment) -> None:
    """A yearly payment was paid in full and moved to next year: the fund paid it, the next cycle starts empty (a fund
    on a linked account keeps reading the account). Call before `sync`."""
    g = fund_of(db, p)
    if g is not None and g.account_id is None:
        g.saved_minor = 0


@dataclass(frozen=True)
class Fund:
    goal_id: int
    planned_id: int
    name: str
    due: date
    target_minor: int
    saved_minor: int
    contribution: Contribution
    this_month_minor: int  # already put aside this month
    on_track: bool  # goals.outlook: at the pace, full by the due month
    pace_minor: int

    @property
    def still_this_month_minor(self) -> int:
        return max(0, self.contribution.monthly_minor - self.this_month_minor)


def funds(db: Session, user_id: int, planned: list[PlannedPayment], today: date,
          earmarked: dict[int, int] | None = None) -> list[Fund]:
    """The funds of the active yearly mandatory payments, as the limit and the radar read them. `earmarked`: money
    put aside for a payment on an account of its own (services/earmark.py), counted as saved for the month's pace."""
    by_pid = {p.id: p for p in planned if eligible(p)}
    if not by_pid:
        return []
    out = []
    for g in db.scalars(select(Goal).where(Goal.user_id == user_id, Goal.planned_id.in_(list(by_pid)))
                        .order_by(Goal.id)):
        p = by_pid[g.planned_id]
        lk = goal_svc.linked(db, g, today)
        o = goal_svc.outlook(db, g, today, lk=lk)
        this = goal_svc.step_since(db, g, today.replace(day=1), today, lk=lk)
        # the month's contribution is fixed by what was saved when the month began: putting money aside does not
        # shrink it, it only covers it
        c = contribution(g.target_minor, max(0, o.saved_minor - this + (earmarked or {}).get(p.id, 0)), today, p.due_on)
        out.append(Fund(g.id, p.id, g.name, p.due_on, g.target_minor, o.saved_minor, c, this,
                        o.reached or o.on_track, o.pace_minor))
    return out


def reserve_minor(funds_: list[Fund], horizon_end: date) -> int:
    """What the limit protects: the part of this month's contributions still to be put aside, for payments after the
    limit's horizon (a payment inside it is deducted itself)."""
    total = 0
    for f in funds_:
        if f.due > horizon_end:
            total += f.still_this_month_minor
    calclog.step("sinking_reserve", to_major(total), inputs={
        f"{f.name} (#{f.goal_id})": calclog.inp({"due": f.due, "target": to_major(f.target_minor),
                                                 "saved": to_major(f.saved_minor), "status": f.contribution.status,
                                                 "monthly": to_major(f.contribution.monthly_minor),
                                                 "thisMonth": to_major(f.this_month_minor),
                                                 "counted": f.due > horizon_end}, "computed")
        for f in funds_} or None,
        rules=["взнос = (сумма − накоплено) ÷ месяцев до месяца платежа, вверх до 1 000 ₸ (goals.reach)",
               "в «Отложено» — остаток взноса этого месяца; платёж внутри горизонта лимита вычитается сам"]
        if funds_ else None)
    return total


def horizon_end(today: date, income_days: list[int], settled: frozenset[date] = frozenset(),
                no_income_days: int = 30, delayed: frozenset[date] = frozenset()) -> date:
    """The last day of the limit's horizon, before the limit itself is known (it needs this reserve): the horizon
    of `safe_to_spend.compute` depends only on today, the paydays and the horizon without one."""
    from app.domain import safe_to_spend as sts_svc

    return sts_svc.compute(today, 0, income_days, [], settled=settled, no_income_days=no_income_days, delayed=delayed).until


def backfill(db: Session) -> None:
    """At startup: funds for the yearly mandatory payments typed before funds existed. Idempotent."""
    from app.core.config import as_of

    users = set(db.scalars(select(PlannedPayment.user_id).where(PlannedPayment.repeat == "yearly",
                                                                PlannedPayment.mandatory.is_(True),
                                                                PlannedPayment.direction == "expense",
                                                                PlannedPayment.cancelled.is_(False))))
    for uid in users:
        u = db.get(User, uid)
        if u is not None:
            sync(db, u, as_of(u))
    db.commit()
