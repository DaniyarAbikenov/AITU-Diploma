"""How income that is not yet confirmed counts in the forecast engines (Monte Carlo and the stress module).

A confirmed payout is a fact the user (or a statement they confirmed) stands behind: it counts in full, within its
range «от N ₸» (a draw between the bounds). Everything else is an expectation and is discounted instead of being dropped
(dropping makes any user without confirmed income look bankrupt):

* detected from statements, not confirmed: arrives with probability P_DETECTED
* typed by the user, not confirmed:        P_MANUAL
* a planned one-off or yearly income:      P_PLANNED, on its date (a window due_on..due_to spreads the date)

An expected payout without a range counts between UNCONFIRMED_LOW × amount and the amount. The probability applies to
the source as a whole (it either exists in a given draw or not), so a draw never splits a salary into halves.
In deterministic views (cards, the cushion's «middle» plan) the expected value probability × middle is used.
"""
from dataclasses import dataclass
from datetime import date

P_DETECTED = 0.7
P_MANUAL = 0.5
P_PLANNED = 0.8
UNCONFIRMED_LOW = 0.8

CONFIRMED, EXPECTED, PLANNED = "confirmed", "expected", "planned"
STATUS_WORDS = {CONFIRMED: "подтверждён", EXPECTED: "ожидается, не подтверждён", PLANNED: "запланирован"}


@dataclass(frozen=True)
class Payout:
    name: str
    status: str  # confirmed | expected | planned
    lo: float  # tenge
    hi: float
    prob: float
    day: int | None = None  # monthly source: day of month
    on: date | None = None  # one-off: the date (or the start of the window)
    on_to: date | None = None  # end of the window
    currency: str = "KZT"  # the currency the source is paid in; lo and hi are already in tenge at today's rate

    @property
    def monthly(self) -> bool:
        return self.day is not None

    @property
    def mid(self) -> float:
        return (self.lo + self.hi) / 2

    @property
    def expected(self) -> float:
        """Probability-weighted middle: what the payout is worth on average."""
        return self.prob * self.mid


def monthly_payout(name: str, amount: float, day: int, confirmed: bool, detected: bool,
                   amin: float | None = None, amax: float | None = None, currency: str = "KZT") -> Payout:
    if confirmed:
        return Payout(name, CONFIRMED, amin or amount, amax or amount, 1.0, day=day, currency=currency)
    lo = amin or amount * UNCONFIRMED_LOW
    hi = max(amax or amount, lo)
    return Payout(name, EXPECTED, lo, hi, P_DETECTED if detected else P_MANUAL, day=day, currency=currency)


def planned_payout(name: str, amount: float, on: date, on_to: date | None = None) -> Payout:
    return Payout(name, PLANNED, amount * UNCONFIRMED_LOW, amount, P_PLANNED, on=on, on_to=on_to)


def split(payouts: list[Payout]) -> tuple[list[Payout], list[Payout]]:
    """(monthly, one-off)."""
    return [p for p in payouts if p.monthly], [p for p in payouts if not p.monthly]


def month_expected(payouts: list[Payout]) -> float:
    """Expected monthly income of the monthly sources."""
    return sum(p.expected for p in payouts if p.monthly)
