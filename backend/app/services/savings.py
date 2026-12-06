"""Top-ups of savings counted as spending, by the user's mapping rules.

Moving money to savings is by default a move between own accounts. The user can map it to spending in two ways:
mark a savings or deposit account (`count_topups`: transfers into it count), or give a mask of the description (for a
deposit that is not an account in the app). The flag on the outgoing operation is derived data: `sync` rebuilds it.
The incoming leg stays a move between own accounts, so nothing is counted twice and nothing becomes income. A type the
user sets on an operation by hand wins over the rules.

An account marked `for_goals` is outside these rules: money put into it, for a goal or not, stays the user's and is
never spending, whatever `count_topups` says. Moving money out of it to another savings account is not spending either."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.engine.categorization import categorize
from app.models import Account, SavingsMask, Transaction, User
from app.services.accounts import tx_amount
from app.services.matching import matches, normalize

CATEGORY = "savings"
SAVING_KINDS = ("savings", "deposit")


def sync(db: Session, user: User) -> None:
    """Set and clear the flag on the user's operations. Does not commit."""
    db.flush()
    masks = list(db.scalars(select(SavingsMask.pattern_key).where(SavingsMask.user_id == user.id)))
    accounts = {a.id: a for a in db.scalars(select(Account).where(Account.user_id == user.id))}
    counted = {a.id for a in accounts.values() if a.count_topups and a.kind in SAVING_KINDS and not a.for_goals}
    goal_accounts = {a.id for a in accounts.values() if a.for_goals}
    if not masks and not counted and db.scalar(select(Transaction.id).where(
            Transaction.user_id == user.id, Transaction.savings_topup.is_(True)).limit(1)) is None:
        return
    txs = list(db.scalars(select(Transaction).where(Transaction.user_id == user.id)))
    into = {t.transfer_group for t in txs
            if t.transfer_group and not t.voided and tx_amount(t) > 0 and t.account_id in counted}
    into_goals = {t.transfer_group for t in txs
                  if t.transfer_group and not t.voided and tx_amount(t) > 0 and t.account_id in goal_accounts}
    for t in txs:
        # a type set by hand (or by a merchant rule) wins; the legs of a recorded transfer carry transfer_own themselves
        free = t.user_kind is None or (t.user_kind == "transfer_own" and t.transfer_group is not None)
        source = accounts.get(t.account_id)
        from_saving = source is not None and (source.kind in SAVING_KINDS or source.for_goals)
        by_account = t.transfer_group in into and not from_saving
        want = (free and not t.voided and not t.savings_optout and tx_amount(t) < 0
                and not (t.transfer_group in into_goals or (source is not None and source.for_goals))
                and (by_account or any(matches(k, normalize(t.merchant)) for k in masks)))
        if want:
            if t.category_id == "transfers" or t.category_source != "user":
                t.category_id = CATEGORY
        elif t.savings_topup and t.category_id == CATEGORY:
            found = categorize(t.merchant).category_id
            t.category_id = "transfers" if t.transfer_group or t.internal else found
        t.savings_topup = want
    db.flush()
