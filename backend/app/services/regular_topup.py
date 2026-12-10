"""Savings products that expect a top-up every month (housing construction savings at Otbasy Bank).

Such a deposit is money for a goal (a flat): the import makes it a deposit "for goals" (`imports.get_or_create_account`),
proposes the monthly top-up as a payment of the plan (kind "savings", tied to the deposit) and proposes a goal for the
deposit. Nothing is decided for the user: the payment is a proposal found in a statement (`detected`, confirmed by the
user like every other found payment) and the goal is created or linked only by the user (the import report offers it).

A top-up moves the owner's money to their own account: it is never spending or income. As a payment of the plan it
holds money back in the month (Safe-to-Spend, the forecast) until the deposit's statement shows the top-up
(`matching.paid_by_month`); it is not a debt, so the debt-to-income ratio does not count it (services/dti.py)."""
from collections import defaultdict
from datetime import date

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.models import Account, Goal, Obligation, Transaction, User
from app.services import fx
from app.services.accounts import eff_amount, tx_amount, tx_date
from app.services.ledger import add_months, month_key

BANKS = {"Otbasy Bank"}
GOAL_NAME = "Квартира"
GOAL_WORDS = ("квартир", "жиль", "жилищ", "дом", "ипотек", "недвижим")
STABLE_SHARE = 0.05  # the same amount within 5 % every month, as found payments (imports.detect_recurring)
STABLE_DAYS = 3
MONTHS = 12  # the top-ups of the last year say what the payment is now


def expects_topup(acc: Account | None) -> bool:
    return acc is not None and acc.bank in BANKS


def _topups(db: Session, acc: Account) -> list[Transaction]:
    return list(db.scalars(select(Transaction).where(
        Transaction.account_id == acc.id, Transaction.voided.is_(False), eff_amount > 0,
        or_(Transaction.user_kind == "transfer_own", and_(Transaction.user_kind.is_(None), Transaction.internal.is_(True))))))


def _median(xs: list[int]) -> int:
    xs = sorted(xs)
    return xs[len(xs) // 2]


def estimate(topups: list[tuple[date, int]]) -> tuple[int, int, bool] | None:
    """(amount a month, typical day, estimated) from (day, amount) of the top-ups of the last year. The amount is the
    median of the monthly totals, the day the median of the first top-up of each month. `estimated` when the months
    differ by more than 5 % or 3 days, or there are fewer than three of them: the user should check the amount."""
    if not topups:
        return None
    newest = max(d for d, _ in topups)
    since = month_key(add_months(newest.replace(day=1), 1 - MONTHS))
    by_month: dict[str, int] = defaultdict(int)
    first_day: dict[str, int] = {}
    for d, amount in sorted(topups):
        key = month_key(d)
        if key < since:
            continue
        by_month[key] += amount
        first_day.setdefault(key, d.day)
    totals, days = list(by_month.values()), list(first_day.values())
    amount, day = _median(totals), _median(days)
    steady = (len(totals) >= 3 and all(abs(x - amount) <= STABLE_SHARE * amount for x in totals)
              and max(days) - min(days) <= STABLE_DAYS)
    return amount, day, not steady


def payment_of(db: Session, user: User, acc: Account) -> Obligation | None:
    return db.scalar(select(Obligation).where(Obligation.user_id == user.id, Obligation.account_id == acc.id,
                                              Obligation.kind == "savings").order_by(Obligation.id).limit(1))


def propose_payment(db: Session, user: User, acc: Account) -> Obligation | None:
    """The monthly top-up as a found payment to confirm. Never twice for one deposit: a payment the user rejected
    ("not mine") or changed stays as it is."""
    existing = payment_of(db, user, acc)
    if existing is not None:
        return existing
    if fx.factor(db, acc.currency or "KZT") is None:
        return None  # a plan item in a currency without a rate is never created (SoT-008)
    guess = estimate([(tx_date(t), tx_amount(t)) for t in _topups(db, acc)])
    if guess is None:
        return None
    amount, day, estimated = guess
    o = Obligation(user_id=user.id, name=f"Пополнение: {acc.name}"[:200], kind="savings", amount_minor=amount,
                   day_of_month=day, detected=True, confirmed=False, currency=acc.currency or "KZT", account_id=acc.id,
                   amount_estimated=estimated)
    db.add(o)
    db.flush()
    return o


def pending_payment(db: Session, user: User, acc: Account) -> Obligation | None:
    """The proposed top-up while the user has not decided on it."""
    o = payment_of(db, user, acc)
    return o if o is not None and o.detected and not o.confirmed and not o.rejected else None


def goal_proposal(db: Session, user: User, acc: Account) -> dict | None:
    """A goal for the deposit while none is tied to it: an existing goal about housing that has no account yet (link
    it, do not make a second one), else a new goal "Квартира"."""
    goals = list(db.scalars(select(Goal).where(Goal.user_id == user.id).order_by(Goal.id)))
    if any(g.account_id == acc.id for g in goals):
        return None
    match = next((g for g in goals if g.account_id is None and any(w in g.name.lower() for w in GOAL_WORDS)), None)
    return {"accountId": str(acc.id), "accountName": acc.name, "name": GOAL_NAME,
            "goalId": str(match.id) if match else None, "goalName": match.name if match else None}
