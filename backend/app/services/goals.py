from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.money import to_minor
from app.domain.months import add_months, month_key
from app.models import Account, Goal, GoalContribution, Transaction, User
from app.services import fx
from app.services.accounts import account_out, tx_amount, tx_date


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
                now = -now if c.amount_minor < 0 else now  # a withdrawal keeps its sign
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


def take_out(db: Session, goal: Goal, amount_minor: int, on: date, transaction_id: int | None = None,
             note: str | None = None) -> GoalContribution:
    """Money leaves the goal: a contribution with a minus. Never more than is saved."""
    if amount_minor > goal.saved_minor:
        raise ApiError(422, "Нельзя снять больше, чем накоплено в цели")
    return contribute(db, goal, -amount_minor, on, transaction_id, note)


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


def _inflows(db: Session, user_id: int, a: Account, since: date, until: date) -> dict[str, int]:
    """Net inflow to the account by month (YYYY-MM), tenge, interest left out. Every operation is an event: in tenge
    at the rate of its day (services/fx.event_kzt); without any rate it counts 0, as the account's balance then shows
    "unknown" too."""
    out: dict[str, int] = {}
    rows = db.scalars(select(Transaction).where(Transaction.user_id == user_id, Transaction.account_id == a.id,
                                                Transaction.voided.is_(False)))
    for t in rows:
        d = tx_date(t)
        if since <= d <= until and not _interest(t):
            k = month_key(d)
            out[k] = out.get(k, 0) + (fx.event_kzt(db, tx_amount(t), t.currency, d) or 0)
    return out


def linked(db: Session, g, today: date) -> Linked | None:
    a = account_of(db, g)
    if a is None:
        return None
    info = account_out(db, a)
    balance = to_minor(info.currentBalanceKzt) if info.currentBalanceKzt is not None else None
    month = _inflows(db, g.user_id, a, today.replace(day=1), today).get(month_key(today), 0)
    return Linked(a, balance, info.balanceAsOf, month)


def saved_of(g, lk: Linked | None) -> int:
    """Saved on the goal now: the balance of its account when linked and known, else the recorded amount."""
    return lk.balance_minor if lk is not None and lk.balance_minor is not None else g.saved_minor


def current_minor(db: Session, g, today: date) -> int:
    return saved_of(g, linked(db, g, today))


def not_linked(db: Session, g: Goal) -> None:
    """Contributions by hand or by an operation make no sense for a goal that reads an account balance."""
    a = account_of(db, g)
    if a is not None:
        raise ApiError(409, f"Цель считается по остатку счёта «{a.name}»: откладывать вручную не нужно, "
                            "пополните сам счёт. Чтобы отмечать отложенное вручную, отвяжите цель от счёта.")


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


# ---- the outlook of a goal: when it is reached and what it takes to reach it by the deadline. The ONE place of these
# formulas (SoT-013): the API (/goals), the smart cards R102/R103/R104/A006 and «Откуда это число» read `outlook`.
PACE_MONTHS = 3  # the pace is the average of the last full months, at most this many
ROUND_MINOR = 1000_00  # the monthly amount to the deadline is rounded up to 1 000 ₸
NEVER_MONTHS = 600  # further than 50 years is not a date: «не определена»


@dataclass(frozen=True)
class Outlook:
    target_minor: int
    saved_minor: int  # goals.current_minor: the linked account's balance or the recorded amount
    left_minor: int
    planned_minor: int  # the monthly amount the user planned (Goal.monthly_minor)
    actual_minor: int | None  # average real inflow of the last full months; None with less than one full month
    actual_months: int  # how many full months that average covers (0..3)
    pace: str  # "actual" | "planned": which of the two is the pace
    pace_minor: int
    months_left: int  # months from this month to the deadline month, 0 when it is this month or past
    required_minor: int  # a month, to reach the target by the deadline; rounded up to 1 000 ₸
    eta_month: str | None  # YYYY-MM at the pace; None when the pace is 0 (no date is made up)
    on_track: bool
    reached: bool


def _months_between(a: date, b: date) -> int:
    return (b.year - a.year) * 12 + (b.month - a.month)


def _history(db: Session, g, a: Account | None, since: date, until: date) -> tuple[date | None, dict[str, int]]:
    """First dated event and inflow by month: the account's operations for a linked goal, contributions otherwise."""
    if a is not None:
        first = min((tx_date(t) for t in db.scalars(select(Transaction).where(
            Transaction.user_id == g.user_id, Transaction.account_id == a.id, Transaction.voided.is_(False)))),
            default=None)
        return first, _inflows(db, g.user_id, a, since, until)
    rows = list(db.scalars(select(GoalContribution).where(GoalContribution.goal_id == g.id,
                                                          GoalContribution.applied_minor > 0)))
    by: dict[str, int] = {}
    for c in rows:
        if since <= c.on <= until:
            by[month_key(c.on)] = by.get(month_key(c.on), 0) + max(0, c.applied_minor)  # a withdrawal is not a pace
    return (min((c.on for c in rows), default=None)), by


def actual_pace(db: Session, g, today: date, lk: "Linked | None" = None) -> tuple[int | None, int]:
    """(average inflow a month over the last full months, how many months). The month of the first event counts only
    when it starts on the 1st; the current month never counts. An outflow does not make the pace negative."""
    this = today.replace(day=1)
    a = lk.account if lk is not None else account_of(db, g)
    since = add_months(this, -PACE_MONTHS)
    first, by = _history(db, g, a, since, this - timedelta(days=1))
    if first is None:
        return None, 0
    start = first.replace(day=1) if first.day == 1 else add_months(first.replace(day=1), 1)
    full = min(PACE_MONTHS, _months_between(start, this))
    if full < 1:
        return None, 0
    window = [month_key(add_months(this, -i)) for i in range(1, full + 1)]
    return max(0, sum(by.get(m, 0) for m in window) // full), full


def outlook(db: Session, g, today: date, lk: "Linked | None" = None) -> Outlook:
    """Saved is `saved_of` (= `current_minor`); pass `lk` when the caller has already read the link."""
    if lk is None:
        lk = linked(db, g, today)
    saved_minor = saved_of(g, lk)
    actual, n = actual_pace(db, g, today, lk)
    pace, pace_minor = ("actual", actual) if actual is not None else ("planned", max(0, g.monthly_minor))
    d = reach(g.target_minor, saved_minor, pace_minor, g.deadline, today)
    return Outlook(target_minor=g.target_minor, saved_minor=saved_minor, planned_minor=g.monthly_minor,
                   actual_minor=actual, actual_months=n, pace=pace, pace_minor=pace_minor, **d)


def reach(target_minor: int, saved_minor: int, pace_minor: int, deadline: str, today: date) -> dict:
    """The arithmetic of the outlook, without the database: what is left, the month it is reached at `pace_minor` a
    month, and what a month reaches it by the deadline month (YYYY-MM)."""
    left = max(0, target_minor - saved_minor)
    dy, dm = (int(x) for x in deadline.split("-"))
    months_left = max(0, (dy - today.year) * 12 + (dm - today.month))
    per = -(-left // max(1, months_left))
    required = -(-per // ROUND_MINOR) * ROUND_MINOR
    this = today.replace(day=1)
    if left == 0:
        eta = month_key(this)
    elif pace_minor <= 0 or -(-left // pace_minor) > NEVER_MONTHS:
        eta = None
    else:
        eta = month_key(add_months(this, -(-left // pace_minor)))
    return {"left_minor": left, "months_left": months_left, "required_minor": required, "eta_month": eta,
            "on_track": eta is not None and eta <= deadline, "reached": left == 0}


def step_since(db: Session, g, since: date, today: date, lk: "Linked | None" = None) -> int:
    """Money that came to the goal from `since` to `today`: the account's net inflow without interest, or
    contributions. The same inflow the pace reads."""
    a = lk.account if lk is not None else account_of(db, g)
    if a is not None:
        return sum(_inflows(db, g.user_id, a, since, today).values())
    return sum(c.applied_minor for c in db.scalars(select(GoalContribution).where(GoalContribution.goal_id == g.id))
               if since <= c.on <= today)
