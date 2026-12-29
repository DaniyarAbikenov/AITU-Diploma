"""Accounts, balance checkpoints and the effective type of an operation (user decision over the import)."""
from datetime import date

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, object_session

from app.core.config import as_of as app_today
from app.core.money import to_major, to_minor
from app.models import Account, AccountCheckpoint, Goal, ImportBatch, Transaction, TransactionEdit, User
from app.schemas import AccountOut
from app.services import fx


def guess_kind(name: str) -> str:
    low = name.lower()
    if "депозит" in low or "deposit" in low:
        return "deposit"
    if "накоп" in low or "savings" in low:
        return "savings"
    if "налич" in low or "cash" in low:
        return "cash"
    return "current"


def latest_checkpoint(db: Session, acc: Account) -> AccountCheckpoint | None:
    return db.scalar(select(AccountCheckpoint).where(AccountCheckpoint.account_id == acc.id)
                     .order_by(AccountCheckpoint.as_of.desc(), AccountCheckpoint.id.desc()).limit(1))


def add_checkpoint(db: Session, acc: Account, balance_minor: int, on: date, source: str) -> AccountCheckpoint:
    """Stores the checkpoint; the account balance follows it unless a newer checkpoint already exists."""
    cp = AccountCheckpoint(user_id=acc.user_id, account_id=acc.id, balance_minor=balance_minor, as_of=on, source=source)
    last = latest_checkpoint(db, acc)
    db.add(cp)
    if last is None or on >= last.as_of:
        acc.balance_minor = balance_minor
    db.flush()
    return cp


def manual_after(db: Session, a: Account, since: date):
    """SQL condition: a manual operation that the known balance (dated `since`) does not contain yet: dated after it,
    or dated that very day but entered after the balance was recorded (a statement ends on today's date, so an
    operation the user adds today would otherwise never move the balance). A balance the user typed in is «now»:
    what they record for that day afterwards is taken as already in it (settling today's payment), so it counts
    only from the next day."""
    cp = latest_checkpoint(db, a)
    later = eff_date > since
    if cp is None or cp.source != "statement":
        return later
    return or_(later, and_(eff_date == since, Transaction.id.in_(select(TransactionEdit.transaction_id).where(
        TransactionEdit.user_id == a.user_id, TransactionEdit.action == "create", TransactionEdit.created_at > cp.created_at))))


def account_out(db: Session, a: Account) -> AccountOut:
    cp = latest_checkpoint(db, a)
    known, as_of, source = cp is not None, cp.as_of.isoformat() if cp else None, cp.source if cp else None
    if cp is None:
        # Imports made before checkpoints existed set the balance from the statement header: report the newest
        # statement end for this bank as its date. Without any statement the balance is unknown, not zero.
        end = db.scalar(select(func.max(ImportBatch.period_to)).where(ImportBatch.user_id == a.user_id,
                                                                     ImportBatch.bank == a.bank))
        if end is not None:
            known, as_of, source = True, end.isoformat(), "statement"
    current = None
    if known:
        # manual operations entered after the known balance move it; imported ones are already in the statement
        since = date.fromisoformat(as_of)
        delta = db.scalar(select(func.coalesce(func.sum(eff_amount), 0)).where(
            Transaction.account_id == a.id, Transaction.source == "manual", Transaction.voided.is_(False),
            manual_after(db, a, since))) or 0
        current = to_major(a.balance_minor + int(delta))
    out = AccountOut(id=str(a.id), bank=a.bank, name=a.name, currency=a.currency, balance=to_major(a.balance_minor),
                     kind=a.kind, confirmed=a.confirmed, countTopups=a.kind == "savings" or a.count_topups, balanceKnown=known, balanceAsOf=as_of, balanceSource=source,
                     currentBalance=current)
    r = fx.latest(db, a.currency)
    if r is not None and a.currency != "KZT":
        out.rate, out.rateDate, out.rateStale = r.rate, r.rate_date.isoformat(), r.stale
    if r is not None and known:
        out.balanceKzt = to_major(round(a.balance_minor * r.rate))
        out.currentBalanceKzt = to_major(round(to_minor(current) * r.rate))
        then = fx.rate_on(db, a.currency, date.fromisoformat(as_of)) if a.currency != "KZT" else 1.0
        if then is not None:
            out.revaluationKzt = to_major(round(a.balance_minor * (r.rate - then)))
    out.creditLimit = None if a.credit_limit_minor is None else to_major(a.credit_limit_minor)
    out.interestRate, out.earlyWithdrawal, out.numberMask = a.interest_rate, a.early_withdrawal, a.number_mask
    if a.frozen_until is not None:
        out.frozenUntil = a.frozen_until.isoformat()
    if known:
        now_minor = to_minor(current)
        frozen = frozen_minor(a, now_minor)
        free = now_minor - frozen
        if a.credit_limit_minor:  # the limit is not money; the debt on the card is paid by its own payment
            own = own_minor(a, now_minor)
            free, out.creditDebt = max(0, own - frozen), to_major(max(0, -own))
        out.frozenAmount, out.availableBalance = to_major(frozen), to_major(free)
        if r is not None:
            out.frozenKzt = to_major(round(frozen * r.rate))
            out.availableKzt = to_major(round(free * r.rate))
    return out


SAVING_KINDS = ("savings", "deposit")


def goal_account_ids(db: Session, user_id: int) -> set[int]:
    """Accounts a goal of the user is linked to (Goal.account_id)."""
    return set(db.scalars(select(Goal.account_id).where(Goal.user_id == user_id, Goal.account_id.is_not(None))))


def is_saving(a: Account) -> bool:
    """Money kept aside for the reserve: a savings or deposit account."""
    return a.kind in SAVING_KINDS


def for_goal(a: Account, goal_accounts: set[int]) -> bool:
    """Money for a goal: a savings or deposit account that a goal is linked to. It stays in capital but is not
    spendable (not in the liquid pool, Safe-to-Spend or the money of a gap). Whether putting money in is spending is
    decided by services/savings: never for a deposit, always for a «накопительный» account."""
    return a.kind in SAVING_KINDS and a.id in goal_accounts


def is_liquid(a: Account, goal_accounts: set[int]) -> bool:
    """Spendable pool (Safe-to-Spend): current and cash accounts, and the open part of a deposit that is neither
    «накопительный» (kind "savings", never here) nor linked to a goal. The frozen part of a deposit stays out
    (Snapshot.available_kzt_minor)."""
    return a.kind in ("current", "cash") or (a.kind == "deposit" and a.id not in goal_accounts)


def frozen_minor(a: Account, balance_minor: int, today: date | None = None) -> int:
    """Blocked money today: none after frozen_until, the given part, or the whole (non-negative) balance."""
    if today is None:
        db = object_session(a)
        today = app_today(db.get(User, a.user_id) if db is not None else None)
    if a.frozen_until is None or a.frozen_until <= today or balance_minor <= 0:
        return 0
    return balance_minor if a.frozen_minor is None else min(a.frozen_minor, balance_minor)


def own_minor(a: Account, balance_minor: int) -> int:
    """The user's part of a balance: a credit card shows the bank's limit inside it. Below zero it is the debt on the card."""
    return balance_minor - (a.credit_limit_minor or 0)


def effective_kind(t: Transaction) -> str:
    if t.savings_topup:
        return "expense"
    if t.user_kind:
        return t.user_kind
    if t.internal:
        return "transfer_own"
    return "income" if t.amount_minor > 0 else "expense"


def is_cashflow():
    """SQL condition: the operation is income or spending, not a move between the user's own accounts and not
    cancelled by the user."""
    return and_(Transaction.voided.is_(False),
                or_(Transaction.savings_topup.is_(True),
                    and_(Transaction.user_kind.is_(None), Transaction.internal.is_(False)),
                    and_(Transaction.user_kind.is_not(None), Transaction.user_kind != "transfer_own")))


# Effective values: the user's correction when there is one, otherwise the imported value.
eff_amount = func.coalesce(Transaction.user_amount_minor, Transaction.amount_minor)
eff_date = func.coalesce(Transaction.user_booked_on, Transaction.booked_on)


def tx_amount(t: Transaction) -> int:
    return t.user_amount_minor if t.user_amount_minor is not None else t.amount_minor


def tx_date(t: Transaction) -> date:
    return t.user_booked_on or t.booked_on
