"""Masks of obligations: which operations are payments of which obligation.

A mask is searched anywhere in the description, case-insensitively; `*` stands for any text in between. Links made by
masks are derived data: `sync` rebuilds them from the rules, so it is safe to call after any change. One operation pays
at most one obligation; the user can reject a link, and a rejected pair is never linked again by a rule. A link the user
made by picking an operation (`manual`) wins over the masks and is never removed by them.

A linked payment takes the category of its obligation (`inherit_categories`), unless the user chose the category of
the operation themselves (`category_source == "user"`: by hand or by their own rule of the merchant)."""
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from datetime import date

from sqlalchemy import and_, delete, false, or_, select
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
        inherit_categories(db, user)
        return 0
    current = {x.transaction_id: x for x in links if not x.rejected and not x.manual}
    wanted, _ambiguous = resolve(db, user, rules, links)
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
    inherit_categories(db, user)
    return added


def resolve(db: Session, user: User, rules: list[ObligationMatchRule] | None = None,
            links: list[ObligationLink] | None = None) -> tuple[dict[int, ObligationMatchRule], list[tuple[Transaction, list[int]]]]:
    """Which rule links each operation, and the operations left for the user: those that fit the masks of several
    loans and match none of their planned amounts (services/loans.choose). Elsewhere the most specific rule wins."""
    from app.services import loans

    rules = active_rules(db, user) if rules is None else rules
    if links is None:
        links = list(db.scalars(select(ObligationLink).where(ObligationLink.user_id == user.id)))
    rejected = {(x.obligation_id, x.transaction_id) for x in links if x.rejected}
    kept = {x.transaction_id for x in links if x.manual}
    obligations = {o.id: o for o in db.scalars(select(Obligation).where(Obligation.user_id == user.id))} if rules else {}
    wanted: dict[int, ObligationMatchRule] = {}
    ambiguous: list[tuple[Transaction, list[int]]] = []
    for t in candidates(db, user) if rules else []:
        if t.id in kept:
            continue  # the user's own choice
        text = normalize(t.merchant)
        fit = [r for r in rules if (r.obligation_id, t.id) not in rejected and matches(r.pattern_key, text)]
        if not fit:
            continue
        ids = list(dict.fromkeys(r.obligation_id for r in fit))
        if len(ids) > 1 and all(loans.is_loan(obligations[i]) for i in ids):
            o = loans.choose(db, user, t, [obligations[i] for i in ids])
            if o is None:
                ambiguous.append((t, ids))
                continue
            wanted[t.id] = next(r for r in fit if r.obligation_id == o.id)
        else:
            wanted[t.id] = fit[0]
    return wanted, ambiguous


INHERITED = "obligation"  # category_source of a category taken from the linked obligation


def obligation_category(o: Obligation) -> str | None:
    """The category its payments take. Loans, instalments, rent and utilities always give the category of their kind
    (catalog.OBLIGATION_CATEGORY: "credit", "housing"): the engines read those as fixed payments, and repaying an
    instalment is not a purchase even when the obligation was filed under "Покупки". Others give the obligation's own
    category, else the one of their kind."""
    from app.catalog import FIXED_CATEGORIES, OBLIGATION_CATEGORY

    by_kind = OBLIGATION_CATEGORY.get(o.kind)
    if by_kind in FIXED_CATEGORIES:
        return by_kind
    return o.category_id or by_kind


def inherit_categories(db: Session, user: User) -> int:
    """The one place where a payment takes the category of its obligation. An obligation without a category gets the
    one of its kind; a live link gives it to the operation unless the user chose the operation's category; an operation
    that took it and is no longer linked goes back to what the dictionary and the user's rules say. Returns how many
    operations changed. Does not commit."""
    from app.catalog import OBLIGATION_CATEGORY
    from app.engine.categorization import categorize
    from app.services.imports import review_reason, user_rules

    obligations = {o.id: o for o in db.scalars(select(Obligation).where(Obligation.user_id == user.id))}
    for o in obligations.values():
        if not o.category_id and (cat := OBLIGATION_CATEGORY.get(o.kind)):
            o.category_id = cat
    live = dict(db.execute(select(ObligationLink.transaction_id, ObligationLink.obligation_id).where(
        ObligationLink.user_id == user.id, ObligationLink.rejected.is_(False))).all())
    rows = db.scalars(select(Transaction).where(Transaction.user_id == user.id, Transaction.category_source != "user",
                                                (Transaction.id.in_(live) if live else false()) |
                                                (Transaction.category_source == INHERITED)))
    changed, rules = 0, None
    for t in rows:
        o = obligations.get(live.get(t.id))
        if o is not None and not o.rejected and (cat := obligation_category(o)):
            if (t.category_id, t.category_source, t.needs_review) != (cat, INHERITED, False):
                t.category_id, t.category_source, t.needs_review, t.review_reason = cat, INHERITED, False, None
                changed += 1
        elif t.category_source == INHERITED:
            rules = user_rules(db, user) if rules is None else rules
            c = categorize(t.merchant or "", rules)
            t.category_id, t.category_source, t.needs_review, t.review_reason = (
                c.category_id, c.source, c.needs_review, review_reason(c))
            changed += 1
    db.flush()
    return changed


def backfill_inherited_categories(db: Session) -> int:
    """Payments linked before the rule existed: give them their obligation's category. Idempotent; commits."""
    users = db.scalars(select(User).where(User.id.in_(select(ObligationLink.user_id).distinct()))).all()
    changed = sum(inherit_categories(db, u) for u in users)
    db.commit()
    return changed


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
    return fx.event_kzt(db, -tx_amount(t), t.currency, tx_date(t))


def paid_by_month(db: Session, user: User) -> dict[int, dict[str, int]]:
    """Obligation id -> month -> tenge minor paid by linked operations."""
    from app.services import loans

    out: dict[int, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    links = paid_links(db, user)
    for p in links:
        if not loans.is_loan(p.obligation):
            out[p.obligation.id][p.month] += kzt_minor(db, p.transaction) or 0
    # a loan's month is paid by the planned parts only: an early repayment does not pay the next instalment
    for ob_id, months in loans.planned_by_month(loans.allocate(db, user, links)).items():
        for m, v in months.items():
            out[ob_id][m] += v
    for o, t in topups(db, user):
        out[o.id][period_of(o.day_of_month, tx_date(t))] += fx.event_kzt(db, tx_amount(t), t.currency, tx_date(t)) or 0
    return out


def topups(db: Session, user: User) -> list[tuple[Obligation, Transaction]]:
    """Money put into the account a savings payment tops up: it pays that payment. It arrives as a move between own
    accounts (the deposit statement shows the top-up, the card statement its twin), so it is never a link to an
    expense; interest and the state premium on the deposit are income, not top-ups."""
    stmt = (select(Obligation, Transaction).join(Transaction, Transaction.account_id == Obligation.account_id)
            .where(Obligation.user_id == user.id, Obligation.kind == "savings", Obligation.rejected.is_(False),
                   Transaction.user_id == user.id, Transaction.voided.is_(False), eff_amount > 0,
                   or_(Transaction.user_kind == "transfer_own",
                       and_(Transaction.user_kind.is_(None), Transaction.internal.is_(True)))))
    return [(o, t) for o, t in db.execute(stmt)]


def marked_months(db: Session, user: User) -> dict[int, set[str]]:
    """Obligation id -> months the user marked as paid."""
    out: dict[int, set[str]] = defaultdict(set)
    for o, m in db.execute(select(ObligationPaidMark.obligation_id, ObligationPaidMark.month)
                           .where(ObligationPaidMark.user_id == user.id)):
        out[o].add(m)
    return out


def left_minor(amount_minor: int, paid_minor: int) -> int:
    return 0 if paid_minor >= amount_minor * PAID_SHARE else amount_minor - paid_minor
