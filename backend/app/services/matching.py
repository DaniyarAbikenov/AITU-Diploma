"""Masks of obligations: which operations are payments of which obligation.

A mask is searched anywhere in the description, case-insensitively; `*` stands for any text in between. Links made by
masks are derived data: `sync` rebuilds them from the rules, so it is safe to call after any change. One operation pays
at most one obligation; the user can reject a link, and a rejected pair is never linked again by a rule. A link the user
made by picking an operation (`manual`) wins over the masks and is never removed by them."""
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import (
    Obligation,
    ObligationLink,
    ObligationMatchRule,
    ObligationPaidMark,
    PlannedSettlement,
    Transaction,
    User,
)
from app.services import fx
from app.services.accounts import eff_amount, is_cashflow, tx_amount, tx_date
from app.services.ledger import add_months, month_key
from app.services.safe_to_spend import monthly_date

MIN_CHARS = 3
NEAR_DAYS = 5  # a payment this close to a due date belongs to it even across the month border
PAID_SHARE = 0.9  # bills vary: 90 % of the planned amount closes the month (same share as the overdue signal R089)


def normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().replace("ё", "е").split())


def mask_key(pattern: str) -> str:
    """Canonical form of a mask. Raises ValueError when it is too short to mean anything."""
    key = search_key(pattern)
    if sum(ch.isalnum() for ch in key) < MIN_CHARS:
        raise ValueError(f"В маске нужно минимум {MIN_CHARS} буквы или цифры")
    return key


def search_key(pattern: str) -> str:
    return "*".join(p for p in (normalize(x) for x in pattern.split("*")) if p)


def matches(key: str, text: str) -> bool:
    """`key` and `text` are normalized."""
    pos = 0
    for part in key.split("*"):
        at = text.find(part, pos)
        if at < 0:
            return False
        pos = at + len(part)
    return True


def candidates(db: Session, user: User) -> list[Transaction]:
    """Operations that can be payments: money out, not cancelled, not between own accounts, not paying a planned item."""
    settled = select(PlannedSettlement.transaction_id).where(PlannedSettlement.user_id == user.id)
    return list(db.scalars(select(Transaction).where(Transaction.user_id == user.id, is_cashflow(), eff_amount < 0,
                                                     Transaction.id.not_in(settled)).order_by(Transaction.id)))


def active_rules(db: Session, user: User) -> list[ObligationMatchRule]:
    """Rules of not rejected obligations, the most specific (longest) first, then the oldest."""
    rows = db.scalars(select(ObligationMatchRule).join(Obligation, Obligation.id == ObligationMatchRule.obligation_id)
                      .where(ObligationMatchRule.user_id == user.id, Obligation.rejected.is_(False)))
    return sorted(rows, key=lambda r: (-len(r.pattern_key.replace("*", "")), r.id))


def sync(db: Session, user: User) -> int:
    """Rebuild the links from the rules; returns how many links were added. Does not commit."""
    from app.services import goals, savings  # savings uses the masks of this module

    savings.sync(db, user)  # first: a top-up counted as spending can pay an obligation
    goals.sync(db, user)
    settled = select(PlannedSettlement.transaction_id).where(PlannedSettlement.user_id == user.id)
    db.execute(delete(ObligationLink).where(ObligationLink.user_id == user.id, ObligationLink.manual.is_(True),
                                            ObligationLink.transaction_id.in_(settled)))
    rules = active_rules(db, user)
    links = list(db.scalars(select(ObligationLink).where(ObligationLink.user_id == user.id)))
    if not rules and not links:
        return 0
    rejected = {(x.obligation_id, x.transaction_id) for x in links if x.rejected}
    current = {x.transaction_id: x for x in links if not x.rejected and not x.manual}
    kept = {x.transaction_id for x in links if x.manual}
    wanted: dict[int, ObligationMatchRule] = {}
    for t in candidates(db, user) if rules else []:
        if t.id in kept:
            continue  # the user's own choice
        text = normalize(t.merchant)
        for r in rules:
            if (r.obligation_id, t.id) not in rejected and matches(r.pattern_key, text):
                wanted[t.id] = r
                break
    for tid, link in current.items():
        if tid not in wanted or wanted[tid].obligation_id != link.obligation_id:
            db.delete(link)
    db.flush()  # removals first: one operation has one live link
    added = 0
    for tid, r in wanted.items():
        link = current.get(tid)
        if link is not None and link.obligation_id == r.obligation_id:
            link.rule_id = r.id
        else:
            db.add(ObligationLink(user_id=user.id, obligation_id=r.obligation_id, transaction_id=tid, rule_id=r.id))
            added += 1
    db.flush()
    return added


def pick(db: Session, user: User, o: Obligation, t: Transaction) -> None:
    """Link this very operation: a link to another payment moves here, a rejection of the pair is forgotten."""
    for x in db.scalars(select(ObligationLink).where(ObligationLink.user_id == user.id, ObligationLink.transaction_id == t.id)):
        if x.obligation_id == o.id or not x.rejected:
            db.delete(x)
    db.flush()
    db.add(ObligationLink(user_id=user.id, obligation_id=o.id, transaction_id=t.id, manual=True))
    sync(db, user)


def unlink(db: Session, user: User, link: ObligationLink, t: Transaction) -> None:
    """Not this payment. The rejection is kept only where a mask of the payment would link the pair again."""
    keys = db.scalars(select(ObligationMatchRule.pattern_key).where(ObligationMatchRule.obligation_id == link.obligation_id))
    text = normalize(t.merchant)
    if link.manual and not any(matches(k, text) for k in keys):
        db.delete(link)
    else:
        link.rejected, link.manual = True, False
    sync(db, user)


def drop_obligation(db: Session, obligation_id: int) -> None:
    db.execute(delete(ObligationLink).where(ObligationLink.obligation_id == obligation_id))
    db.execute(delete(ObligationMatchRule).where(ObligationMatchRule.obligation_id == obligation_id))
    db.execute(delete(ObligationPaidMark).where(ObligationPaidMark.obligation_id == obligation_id))


def period_of(day_of_month: int, on: date) -> str:
    """Month (YYYY-MM) of the due date a payment belongs to: the due date within NEAR_DAYS, else the calendar month."""
    first = on.replace(day=1)
    months = [add_months(first, k) for k in (0, -1, 1)]
    due = min((monthly_date(m.year, m.month, day_of_month) for m in months), key=lambda d: abs((d - on).days))
    return month_key(due) if abs((due - on).days) <= NEAR_DAYS else month_key(on)


@dataclass
class Paid:
    transaction: Transaction
    obligation: Obligation
    link: ObligationLink
    month: str


def paid_links(db: Session, user: User, include_rejected: bool = False) -> list[Paid]:
    """Links that count: the operation is still a live payment (a cancelled one stops counting at once)."""
    stmt = (select(ObligationLink, Transaction, Obligation)
            .join(Transaction, Transaction.id == ObligationLink.transaction_id)
            .join(Obligation, Obligation.id == ObligationLink.obligation_id)
            .where(ObligationLink.user_id == user.id, Obligation.rejected.is_(False), is_cashflow(), eff_amount < 0))
    if not include_rejected:
        stmt = stmt.where(ObligationLink.rejected.is_(False))
    return [Paid(t, o, x, period_of(o.day_of_month, tx_date(t))) for x, t, o in db.execute(stmt)]


def kzt_minor(db: Session, t: Transaction) -> int | None:
    """Money paid in tenge; a foreign operation by the rate of its day, else the latest one, None without a rate."""
    amount = -tx_amount(t)
    if t.currency == "KZT":
        return amount
    rate = fx.rate_on(db, t.currency, tx_date(t))
    if rate is None:
        latest = fx.latest(db, t.currency)
        rate = latest.rate if latest else None
    return None if rate is None else round(amount * rate)


def paid_by_month(db: Session, user: User) -> dict[int, dict[str, int]]:
    """Obligation id -> month -> tenge minor paid by linked operations."""
    out: dict[int, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for p in paid_links(db, user):
        out[p.obligation.id][p.month] += kzt_minor(db, p.transaction) or 0
    return out


def marked_months(db: Session, user: User) -> dict[int, set[str]]:
    """Obligation id -> months the user marked as paid."""
    out: dict[int, set[str]] = defaultdict(set)
    for o, m in db.execute(select(ObligationPaidMark.obligation_id, ObligationPaidMark.month)
                           .where(ObligationPaidMark.user_id == user.id)):
        out[o].add(m)
    return out


def left_minor(amount_minor: int, paid_minor: int) -> int:
    return 0 if paid_minor >= amount_minor * PAID_SHARE else amount_minor - paid_minor
