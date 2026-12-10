"""Which days the statements cover, account by account (DP-23).

An account loaded from statements knows its history only for the periods of its statements. Between two periods
the operations are simply missing: the totals of those days look low, the forecast reads a quiet stretch that
did not happen. Here the periods of the imports are merged and the holes are named, so the user can load the
missing statement. Accounts kept by hand (no imports) have no periods to check and are left out.

- a gap: days between two statement periods (at least MIN_GAP_DAYS);
- a quiet stretch: a current account with no operation for QUIET_DAYS days inside a covered period (the statement
  may be of another card of the account, or the account was idle: worth a look, not an error);
- short history: fewer than HISTORY_DAYS covered days, the probabilities of the forecast need more (ADR-0003)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Account, ImportBatch, Transaction, User
from app.services.accounts import eff_date

MIN_GAP_DAYS = 2  # a day between two monthly statements (30th and 1st) is not a gap
QUIET_DAYS = 30
HISTORY_DAYS = 90


@dataclass
class Span:
    start: date
    end: date

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1


@dataclass
class AccountCoverage:
    account: Account
    periods: list[Span]
    gaps: list[Span] = field(default_factory=list)
    quiet: list[Span] = field(default_factory=list)

    @property
    def covered_days(self) -> int:
        return sum(p.days for p in self.periods)

    @property
    def first(self) -> date:
        return self.periods[0].start

    @property
    def last(self) -> date:
        return self.periods[-1].end


def merge(spans: list[Span]) -> list[Span]:
    out: list[Span] = []
    for s in sorted(spans, key=lambda x: x.start):
        if out and s.start <= out[-1].end + timedelta(days=1):
            out[-1].end = max(out[-1].end, s.end)
        else:
            out.append(Span(s.start, s.end))
    return out


def holes(periods: list[Span]) -> list[Span]:
    return [Span(a.end + timedelta(days=1), b.start - timedelta(days=1)) for a, b in zip(periods, periods[1:], strict=False)
            if (b.start - a.end).days - 1 >= MIN_GAP_DAYS]


def quiet_stretches(periods: list[Span], days: list[date]) -> list[Span]:
    """Stretches of QUIET_DAYS or more without an operation inside the covered periods."""
    out = []
    for p in periods:
        marks = [p.start - timedelta(days=1)] + sorted(d for d in days if p.start <= d <= p.end) + [p.end + timedelta(days=1)]
        for a, b in zip(marks, marks[1:], strict=False):
            if (b - a).days - 1 >= QUIET_DAYS:
                out.append(Span(a + timedelta(days=1), b - timedelta(days=1)))
    return out


def for_user(db: Session, user: User) -> list[AccountCoverage]:
    batches = db.scalars(select(ImportBatch).where(ImportBatch.user_id == user.id, ImportBatch.account_id.is_not(None),
                                                   ImportBatch.period_from.is_not(None), ImportBatch.period_to.is_not(None)))
    spans: dict[int, list[Span]] = {}
    for b in batches:
        if b.period_from <= b.period_to:
            spans.setdefault(b.account_id, []).append(Span(b.period_from, b.period_to))
    out = []
    for acc in db.scalars(select(Account).where(Account.user_id == user.id, Account.id.in_(spans)).order_by(Account.id)):
        periods = merge(spans[acc.id])
        c = AccountCoverage(acc, periods, holes(periods))
        if acc.kind == "current":
            days = db.scalars(select(eff_date).where(Transaction.account_id == acc.id, Transaction.voided.is_(False))).all()
            c.quiet = quiet_stretches(periods, list(days))
        out.append(c)
    return out


def history_days(items: list[AccountCoverage]) -> int:
    """Days covered by at least one statement of any account."""
    return sum(p.days for p in merge([Span(p.start, p.end) for c in items for p in c.periods]))
