"""Goals of the person: create, edit, contributions, and a goal as the screen shows it."""
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import as_of
from app.core.errors import ApiError
from app.core.money import to_major, to_minor
from app.domain.months import month_key
from app.models import Account, Goal, GoalContribution, PlannedPayment, Transaction, User
from app.repositories.owned import owned
from app.schemas import (
    GoalContributionIn,
    GoalContributionOut,
    GoalFundOut,
    GoalIn,
    GoalOut,
    GoalPatch,
    GoalProjectionOut,
    GoalWithdrawalIn,
    Ok,
)
from app.services import goals as goal_svc
from app.services import matching, promos, sinking
from app.services.plan_items import own


def _contribution(db: Session, c: GoalContribution) -> GoalContributionOut:
    out = GoalContributionOut(id=str(c.id), date=c.on.isoformat(), amount=to_major(c.applied_minor), note=c.note)
    t = db.get(Transaction, c.transaction_id) if c.transaction_id else None
    if t is not None:
        out.transactionId = str(t.id)
        for x in goal_svc.legs(db, t):
            if x.amount_minor < 0:
                out.fromAccountId = str(x.account_id)
            else:
                out.toAccountId = str(x.account_id)
    return out


def projection_out(g: Goal, o: "goal_svc.Outlook") -> GoalProjectionOut:
    return GoalProjectionOut(goalId=str(g.id), etaMonth=o.eta_month, requiredMonthly=to_major(o.required_minor),
                             onTrack=o.on_track, pace=o.pace, paceMonthly=to_major(o.pace_minor),
                             actualMonthly=to_major(o.actual_minor) if o.actual_minor is not None else None,
                             actualMonths=o.actual_months, plannedMonthly=to_major(o.planned_minor),
                             monthsLeft=o.months_left, left=to_major(o.left_minor), reached=o.reached)


def _why(value: str | None) -> str | None:
    return (value or "").strip() or None


def goal_out(db: Session, g: Goal, u: User, personal: bool = False) -> GoalOut:
    """`personal`: the goal's «зачем» is shown only to its owner (own_reader), never to staff."""
    today = as_of(u)
    lk = goal_svc.linked(db, g, today)
    o = goal_svc.outlook(db, g, today, lk=lk)  # the one owner of saved, pace, date and monthly amount (SoT-013)
    saved = o.saved_minor
    rows = list(db.scalars(select(GoalContribution).where(GoalContribution.goal_id == g.id)
                           .order_by(GoalContribution.on.desc(), GoalContribution.id.desc())))
    month = month_key(today)
    this_month = lk.month_minor if lk is not None else sum(c.applied_minor for c in rows if month_key(c.on) == month)
    out = GoalOut(id=str(g.id), name=g.name, target=to_major(g.target_minor), saved=to_major(saved),
                  monthly=to_major(g.monthly_minor), deadline=g.deadline,
                  projection=projection_out(g, o),
                  contributions=[_contribution(db, c) for c in rows], savedThisMonth=to_major(this_month),
                  why=g.why if personal else None, isReserve=bool(g.is_reserve),
                  promos=[] if g.is_reserve else promos.for_goal(g.name, today))
    if g.planned_id is not None and (p := db.get(PlannedPayment, g.planned_id)) is not None:
        c = sinking.contribution(g.target_minor, max(0, saved - this_month), today, p.due_on)  # as the limit reads it
        out.plannedId = str(p.id)
        out.fund = GoalFundOut(due=p.due_on.isoformat(), status=c.status, contribution=to_major(c.monthly_minor),
                               monthsLeft=c.months_left)
    if lk is not None:
        a = lk.account
        out.linked, out.accountId, out.accountName, out.accountKind = True, str(a.id), a.name, a.kind
        out.accountCurrency = a.currency
        out.accountBalanceAsOf = lk.as_of if lk.balance_minor is not None else None
    return out


def _goal_account(db: Session, u: User, value: str | None):
    if value is None:
        return None
    return owned(db, u, Account, value, "Счёт не найден")


def list_goals(db: Session, u: User, personal: bool) -> list[GoalOut]:
    return [goal_out(db, g, u, personal) for g in db.scalars(select(Goal).where(Goal.user_id == u.id).order_by(Goal.id))]


def add_goal(db: Session, u: User, body: GoalIn) -> Ok:
    acc = _goal_account(db, u, body.accountId)
    g = Goal(user_id=u.id, name=body.name, target_minor=to_minor(body.target), saved_minor=to_minor(body.saved),
             monthly_minor=to_minor(body.monthly), deadline=body.deadline, why=_why(body.why),
             is_reserve=body.isReserve)
    db.add(g)
    db.flush()
    if acc is not None:
        goal_svc.link(db, g, acc, as_of(u))
        matching.sync(db, u)  # money into a goal's deposit is never spending; into a savings account it stays spending
    db.commit()
    return Ok()


def update_goal(db: Session, u: User, personal: bool, goal_id: int, body: GoalPatch) -> GoalOut:
    g = own(db, Goal, goal_id, u, "Цель")
    sent = body.model_fields_set
    if g.planned_id is not None and any(getattr(body, f) is not None for f in ("target", "monthly", "deadline")):
        raise ApiError(409, "Сумма, срок и размер накоплений копилки меняются вместе с платежом в «Платежах и доходах»")
    if "accountId" in sent:
        goal_svc.link(db, g, _goal_account(db, u, body.accountId), as_of(u))
        db.flush()
        matching.sync(db, u)  # the savings rule of the account may have changed with the link
    if body.name is not None:
        g.name = body.name.strip() or g.name
    if body.target is not None:
        g.target_minor = to_minor(body.target)
    if body.monthly is not None:
        g.monthly_minor = to_minor(body.monthly)
    if body.deadline is not None:
        g.deadline = body.deadline
    if "why" in sent:
        g.why = _why(body.why)
    if body.isReserve is not None:
        g.is_reserve = body.isReserve
    db.commit()
    return goal_out(db, g, u, personal)


def delete_goal(db: Session, u: User, goal_id: int) -> Ok:
    g = own(db, Goal, goal_id, u, "Цель")
    if g.planned_id is not None:
        raise ApiError(409, "Копилка удаляется вместе с платежом или когда платёж перестаёт быть годовым и обязательным")
    goal_svc.drop_goal(db, g.id)  # the operations stay
    linked = g.account_id is not None
    db.delete(g)
    if linked:
        db.flush()
        matching.sync(db, u)  # the account is no longer for a goal: its own savings rule applies again
    db.commit()
    return Ok()


def add_contribution(db: Session, u: User, personal: bool, goal_id: int, body: GoalContributionIn) -> GoalOut:
    g = own(db, Goal, goal_id, u, "Цель")
    goal_svc.not_linked(db, g)
    on = date.fromisoformat(body.date)
    if on > as_of(u):
        raise ApiError(422, "Нельзя отложить на цель будущей датой")
    goal_svc.contribute(db, g, to_minor(body.amount), on, note=(body.note or "").strip() or None)
    db.commit()
    return goal_out(db, g, u, personal)


def add_withdrawal(db: Session, u: User, personal: bool, goal_id: int, body: GoalWithdrawalIn) -> GoalOut:
    g = own(db, Goal, goal_id, u, "Цель")
    goal_svc.not_linked(db, g)
    on = date.fromisoformat(body.date)
    if on > as_of(u):
        raise ApiError(422, "Снятие не может быть в будущем")
    goal_svc.take_out(db, g, to_minor(body.amount), on, note=(body.note or "").strip() or None)
    db.commit()
    return goal_out(db, g, u, personal)


def delete_contribution(db: Session, u: User, personal: bool, goal_id: int, contribution_id: int) -> GoalOut:
    g = own(db, Goal, goal_id, u, "Цель")
    c = db.get(GoalContribution, contribution_id)
    if c is None or c.goal_id != g.id:
        raise ApiError(404, "Запись о пополнении цели не найдена")
    goal_svc.withdraw(db, c)
    db.commit()
    return goal_out(db, g, u, personal)
