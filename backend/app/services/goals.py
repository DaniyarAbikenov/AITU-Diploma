import math
from dataclasses import dataclass
from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.money import to_minor
from app.models import Account, Goal, GoalContribution, Transaction, User
from app.services import fx
from app.services.accounts import account_out, tx_amount, tx_date
from app.services.ledger import add_months, month_key


def own_move(t: Transaction) -> bool:
    """Money that stayed the user's: a move between own accounts or a top-up of savings."""
    return t.savings_topup or t.user_kind == "transfer_own" or (t.user_kind is None and t.internal)


def legs(db: Session, t: Transaction) -> list[Transaction]:
    if not t.transfer_group:
        return [t]
    return list(db.scalars(select(Transaction).where(Transaction.user_id == t.user_id,
                                                     Transaction.transfer_group == t.transfer_group)
                           .order_by(Transaction.amount_minor)))


def value_minor(db: Session, t: Transaction) -> int | None:
    """Tenge moved by a transfer: its tenge side, else by the official rate of its date; None without a rate."""
    both = legs(db, t)
    if any(x.voided for x in both) or not own_move(t):
        return 0
    kzt = next((x for x in [t, *both] if x.currency == "KZT"), None)
    if kzt is not None:
        return abs(tx_amount(kzt))
    return fx.convert_on(db, abs(tx_amount(t)), t.currency, "KZT", tx_date(t))


def sync(db: Session, user: User) -> None:
    """Bring saved amounts of goals in line with the transfers behind their contributions. Does not commit."""
    rows = list(db.scalars(select(GoalContribution).where(GoalContribution.user_id == user.id)))
    if not rows:
        return
    db.flush()
    for c in rows:
        goal = db.get(Goal, c.goal_id)
        if c.transaction_id is not None:
            t = db.get(Transaction, c.transaction_id)
            if t is None or t.user_id != user.id:
                goal.saved_minor -= c.applied_minor
                db.delete(c)
                continue
            now = value_minor(db, t)
            if now is None:
                continue  # no rate: keep what is there
            if now:
                c.amount_minor, c.on = now, tx_date(t)
        else:
            now = c.amount_minor
        goal.saved_minor += now - c.applied_minor
        c.applied_minor = now
    db.flush()


def contribute(db: Session, goal: Goal, amount_minor: int, on: date, transaction_id: int | None = None,
               note: str | None = None) -> GoalContribution:
    c = GoalContribution(user_id=goal.user_id, goal_id=goal.id, amount_minor=amount_minor, applied_minor=amount_minor,
                         on=on, transaction_id=transaction_id, note=note)
    goal.saved_minor += amount_minor
    db.add(c)
    return c


def withdraw(db: Session, c: GoalContribution) -> None:
    db.get(Goal, c.goal_id).saved_minor -= c.applied_minor
    db.delete(c)


def of_transaction(db: Session, t: Transaction) -> GoalContribution | None:
    """The contribution of this operation or of the other side of its transfer."""
    ids = [x.id for x in legs(db, t)]
    return db.scalar(select(GoalContribution).where(GoalContribution.user_id == t.user_id,
                                                    GoalContribution.transaction_id.in_(ids)))


def drop_goal(db: Session, goal_id: int) -> None:
    db.execute(delete(GoalContribution).where(GoalContribution.goal_id == goal_id))


def projection(target: float, saved: float, monthly: float, deadline: str, as_of: date) -> dict:
    left = max(0.0, target - saved)
    # 999 months stands for "never": a tiny contribution must not push the date past year 9999
    months = min(999, math.ceil(left / monthly)) if monthly > 0 else 999
    eta = month_key(add_months(as_of.replace(day=1), months))
    dy, dm = (int(x) for x in deadline.split("-"))
    months_to_deadline = (dy - as_of.year) * 12 + (dm - as_of.month)
    required = math.ceil(left / max(1, months_to_deadline) / 1000) * 1000
    return {"etaMonth": eta, "requiredMonthly": required, "onTrack": eta <= deadline}


# ---- a goal linked to an account (usually a deposit): its saved amount is the balance of that account
@dataclass
class Linked:
    account: Account
    balance_minor: int | None  # tenge now; None when the balance or the rate is unknown
    as_of: str | None  # date of the known balance
    month_minor: int  # net inflow to the account in the current month, tenge, interest left out


INTEREST_WORDS = ("вознагражд", "капитализ", "процент", "interest")


def account_of(db: Session, g) -> Account | None:
    if not g.account_id:
        return None
    a = db.get(Account, g.account_id)
    return a if a is not None and a.user_id == g.user_id else None


def _interest(t: Transaction) -> bool:
    text = f"{t.merchant or ''} {t.user_note or ''} {t.category_id or ''}".lower()
    return tx_amount(t) > 0 and any(w in text for w in INTEREST_WORDS)


def linked(db: Session, g, today: date) -> Linked | None:
    a = account_of(db, g)
    if a is None:
        return None
    info = account_out(db, a)
    balance = to_minor(info.currentBalanceKzt) if info.currentBalanceKzt is not None else None
    first = today.replace(day=1)
    rows = db.scalars(select(Transaction).where(Transaction.user_id == g.user_id, Transaction.account_id == a.id,
                                                Transaction.voided.is_(False)))
    # every inflow is an event: in tenge at the rate of its day (services/fx.event_kzt); without any rate the month is
    # not known in tenge and stays 0, as the account's balance then shows "unknown" too
    month = sum(fx.event_kzt(db, tx_amount(t), t.currency, tx_date(t)) or 0
                for t in rows if first <= tx_date(t) <= today and not _interest(t))
    return Linked(a, balance, info.balanceAsOf, month)


def current_minor(db: Session, g, today: date) -> int:
    """Saved on the goal now: the balance of its account when linked and known, else the recorded amount."""
    lk = linked(db, g, today)
    return lk.balance_minor if lk is not None and lk.balance_minor is not None else g.saved_minor


def not_linked(db: Session, g: Goal) -> None:
    """Contributions by hand or by an operation make no sense for a goal that reads an account balance."""
    a = account_of(db, g)
    if a is not None:
        raise ApiError(409, f"Цель считается по остатку счёта «{a.name}»: вкладывать вручную не нужно, "
                            "пополните сам счёт. Чтобы вести взносы вручную, отвяжите цель от счёта.")


def link(db: Session, g: Goal, account: Account | None, today: date) -> None:
    """Link the goal to `account` (one goal per account) or unlink it with `None`. Unlinking keeps the last known
    balance as the saved amount, so the goal does not jump; contributions count again from there. Does not commit."""
    if account is not None and account.id == g.account_id:
        return
    if g.account_id:
        g.saved_minor = current_minor(db, g, today)
    if account is not None:
        # PostgreSQL: one link at a time per account, so two goals cannot take it together
        db.execute(select(Account.id).where(Account.id == account.id).with_for_update())
        other = db.scalar(select(Goal).where(Goal.user_id == g.user_id, Goal.account_id == account.id, Goal.id != g.id))
        if other is not None:
            raise ApiError(409, f"Счёт «{account.name}» уже связан с целью «{other.name}». Один счёт — одна цель.")
    g.account_id = account.id if account is not None else None


def release_account(db: Session, account: Account, today: date) -> None:
    """The account goes: its goal becomes an ordinary one with the last known balance. Does not commit."""
    for g in db.scalars(select(Goal).where(Goal.user_id == account.user_id, Goal.account_id == account.id)):
        link(db, g, None, today)
    db.flush()
