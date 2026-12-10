"""Regular payments read from the history: loans, instalments, rent, utilities, subscriptions as dated events.

A payment is regular when the same merchant charges about the same amount about every month (30 +- 3 days; utilities
may move more in amount, by season) or every year (365 +- 7 days). It is still running when its last charge is not
older than one period and a little. The forecast puts such a payment on its day instead of spreading it evenly over
the month. Only what the history shows up to the forecast day is used: in the backtest this rebuilds the plan of
each past day without looking ahead.

Nothing is added to the user's plan from here: the app proposes, the user confirms (services/imports.detect_recurring
for the plan itself)."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np

MONTH = (27, 34)  # days between two monthly charges
YEAR = (358, 372)
MIN_MONTHLY = 3  # charges in a row before a monthly payment is believed
AMOUNT_TOL = {"housing": 0.45}  # utilities change with the season; the rest within 10%
DEFAULT_TOL = 0.10


@dataclass
class Found:
    merchant: str
    category: str
    day: int  # usual day of the month (monthly) or of the year's month (yearly)
    amount: float  # tenge, positive: median of the last charges
    period: str  # month | year
    last: date
    count: int
    month: int = 0  # yearly: the month of the charge

    def next_on(self, after: date) -> date:
        import calendar

        if self.period == "year":
            y = after.year
            while True:
                d = date(y, self.month, min(self.day, calendar.monthrange(y, self.month)[1]))
                if d > after:
                    return d
                y += 1
        y, m = after.year, after.month
        while True:
            d = date(y, m, min(self.day, calendar.monthrange(y, m)[1]))
            if d > after:
                return d
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def detect(txs, as_of: date, categories: set[str] | None = None) -> list[Found]:
    """Regular expenses still running on as_of, from the operations up to as_of."""
    groups: dict[str, list] = defaultdict(list)
    for t in txs:
        if t.amount < 0 and t.on <= as_of and t.merchant and (categories is None or t.category in categories):
            groups[t.merchant].append(t)
    out = []
    for merchant, items in groups.items():
        items.sort(key=lambda t: t.on)
        f = _monthly(merchant, items, as_of) or _yearly(merchant, items, as_of)
        if f:
            out.append(f)
    return out


def _run(items: list, lo: int, hi: int, tol: float) -> list:
    """The latest chain of charges spaced lo..hi days apart with amounts within tol of the chain's median."""
    chain = [items[-1]]
    for t in reversed(items[:-1]):
        gap = (chain[-1].on - t.on).days
        if gap < lo:
            continue  # a second charge in the same period (a split payment): the chain keeps the later one
        if gap > hi:
            break
        chain.append(t)
    chain.reverse()
    med = float(np.median([-t.amount for t in chain]))
    chain = [t for t in chain if abs(-t.amount - med) <= tol * med]
    # an everyday merchant (a shop seen every few days) is not a regular payment even if some of its charges line up
    if chain and len(chain) < 0.5 * sum(1 for t in items if chain[0].on <= t.on <= chain[-1].on):
        return []
    return chain


def _monthly(merchant: str, items: list, as_of: date) -> Found | None:
    if (as_of - items[-1].on).days > MONTH[1] + 3:
        return None  # stopped: an instalment that is paid off is not projected
    tol = AMOUNT_TOL.get(items[-1].category, DEFAULT_TOL)
    chain = _run(items, *MONTH, tol)
    if len(chain) < MIN_MONTHLY:
        return None
    days = [t.on.day for t in chain[-6:]]
    day = max(set(days), key=lambda x: (days.count(x), x))
    amount = float(np.median([-t.amount for t in chain[-3:]]))
    return Found(merchant, chain[-1].category, day, amount, "month", chain[-1].on, len(chain))


def _yearly(merchant: str, items: list, as_of: date) -> Found | None:
    if len(items) < 2 or (as_of - items[-1].on).days > YEAR[1]:
        return None
    chain = _run(items, *YEAR, DEFAULT_TOL)
    if len(chain) < 2:
        return None
    last = chain[-1]
    return Found(merchant, last.category, last.on.day, -last.amount, "year", last.on, len(chain), last.on.month)


def flow(found: list[Found], start: date, days: int) -> np.ndarray:
    """Tenge leaving on each of the days after `start` by the found payments (positive numbers)."""
    out = np.zeros(days)
    end = start + timedelta(days=days)
    for f in found:
        d = f.next_on(start)
        while d <= end:
            out[(d - start).days - 1] += f.amount
            d = f.next_on(d)
    return out


def covered_by(f: Found, obligations) -> bool:
    """A found payment the plan already has: the same name, or the same kind of payment of about the same amount and day."""
    name = f.merchant.lower()
    for o in obligations:
        if o.name and (o.name.lower() in name or name in o.name.lower()):
            return True
        if abs(o.amount - f.amount) <= 0.1 * max(o.amount, 1) and abs(o.day - f.day) <= 3:
            return True
    return False


def outside_plan(txs, as_of: date, obligations, uncovered_monthly: float) -> list[Found]:
    """Monthly loan and housing payments the history shows and the plan has not: the days for `uncovered_fixed`.
    Empty when nothing is uncovered (the plan already stands for these operations)."""
    if uncovered_monthly <= 0:
        return []
    from app.catalog import FIXED_CATEGORIES

    return [f for f in detect(txs, as_of, FIXED_CATEGORIES) if f.period == "month" and not covered_by(f, obligations)]
