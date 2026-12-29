"""Safe-to-Spend (ТЗ BR-10–BR-13) on the server, integer minor units. Same rules as frontend/src/lib/safe-to-spend.ts;
both are pinned to the control example of the spec by tests (C=100 000, payment 90 000 on day 2, D=10 → 1 000).

Horizon: today (day 1) to the day before the nearest confirmed income after today, else a fixed number of days (30; 14
when the income is irregular).
F(d) = C − payments due on days 1..d + planned incomes of days 1..d−1 (a day's spending comes before its income; a
planned income never moves the horizon); SafeDaily = floor(max(0, min F(d)/d)); deficit = max(0, −min F(d)).

Modes (research/safe-limit/spec-v2.md): the same arithmetic runs a second time with the needs only (payments of level 0,
like food kept as a payment, are needs too).
  normal    no deficit in the full run: the limit is the needs and what is free over them
  needs     a deficit in the full run, none with the needs only: the limit is the needs, the shortage is said apart
  survival  a deficit even with the needs only: the money spread over the days, and how many days it lasts
A limit is never negative: what is missing is always in `deficit_minor`."""
import calendar
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta
from fractions import Fraction


def monthly_date(year: int, month: int, day: int) -> date:
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


def next_monthly(start: date, day: int) -> date:
    y, m = start.year, start.month
    for _ in range(3):
        d = monthly_date(y, m, day)
        if d >= start:
            return d
        m += 1
        if m > 12:
            y, m = y + 1, 1
    raise AssertionError("unreachable")


MATCH_DAYS = 10  # without a range of days: an operation further from the date is not that payout


def payout_window(d: date, day_from: int | None) -> tuple[date, date]:
    """The days an operation may be the payout of `d`: the range the user gave (it ends on `d`), else 10 days around."""
    if not day_from:
        return d - timedelta(days=MATCH_DAYS), d + timedelta(days=MATCH_DAYS)
    start = monthly_date(d.year, d.month, day_from)
    if start > d:
        before = d.replace(day=1) - timedelta(days=1)
        start = monthly_date(before.year, before.month, day_from)
    return start, d


def deadline(due: date, pay_until: int | None) -> date:
    """The last day the payment of `due` may be made: the next `pay_until` after it."""
    return next_monthly(due + timedelta(days=1), pay_until) if pay_until else due


@dataclass
class Payment:
    due: date
    amount_minor: int
    name: str = ""
    ref: str = ""
    overdue: bool = False  # already late: due today and first of its level


@dataclass
class OrderedPayment:
    """A payment of the horizon in the order the money covers them. The order is a heuristic, not a legal one."""
    payment: Payment
    level: int  # 0 needs, 1 housing and court, 2 secured, 3 bank loans, 4 microloans, 5 the rest
    covered: bool


@dataclass
class SafeToSpend:
    days: int
    until: date
    horizon: str  # income | fixed
    next_income: date | None
    safe_daily_minor: int
    deficit_minor: int
    first_deficit_day: date | None
    payments: list[Payment] = field(default_factory=list)
    needs_minor: int = 0
    due: list[int] = field(default_factory=list)  # everything due on each day of the horizon (payments and needs)
    incoming: list[int] = field(default_factory=list)  # planned income by the first day it can be spent
    mode: str = "normal"  # normal | needs | survival
    limit_daily_minor: int = 0  # the whole daily budget of the mode, needs included
    needs_daily_minor: int = 0  # the needs a day, the average of the horizon
    tight_day: int = 0  # the day (1 = today) whose money-per-day fixes `safe_daily_minor`; 0 when there is no horizon
    tight_left_minor: int = 0  # the money left on that day, after everything due and the planned income up to it
    tight_payments_minor: int = 0  # the parts of that sum: payments due up to the day, the needs up to it, the income
    tight_needs_minor: int = 0  # spendable by it (balance − payments − needs + income = tight_left_minor)
    tight_income_minor: int = 0
    runway_days: int | None = None  # full days the money lasts with no income; None: to the next payout at least
    payments_cover_minor: int = 0  # of the payments: what the money left after the needs covers
    payment_order: list[OrderedPayment] = field(default_factory=list)
    skipped: list[Payment] = field(default_factory=list)  # payments by choice the money does not reach: not counted
    balance_minor: int = 0  # the money the run started from: spendable accounts less what the limit holds back
    pay_due: list[int] = field(default_factory=list)  # the payments alone on each day (`due` less the needs)

    @property
    def net(self) -> list[int]:
        """What each day takes from the money: everything due less the planned income."""
        return net_by_day(self.due, self.incoming)

    @property
    def pay_net(self) -> list[int]:
        """The same with the payments alone: what is left of the day once the needs are not counted."""
        return net_by_day(self.pay_due, self.incoming)

    @property
    def closing_minor(self) -> int:
        """The money on the last day of the horizon, after everything due and the planned income."""
        return closing_balance(self.balance_minor, self.due, self.incoming)

    @property
    def committed_minor(self) -> int:
        return sum(p.amount_minor for p in self.payments)


def net_by_day(due: list[int], income: list[int] | None = None) -> list[int]:
    """What each day takes from the money: what is due less the income that can be spent that day."""
    return list(due) if not income else [x - y for x, y in zip(due, income, strict=False)]


def deficit(balance_minor: int, due: list[int], income: list[int] | None = None) -> int:
    """The one rule of «the money is short»: how much is missing at the worst day (0 when the money lasts).
    Every screen and signal that says «не хватает» takes this number, never its own subtraction."""
    return safe_daily(balance_minor, net_by_day(due, income))[1]


def first_deficit_index(balance_minor: int, due: list[int], income: list[int] | None = None) -> int | None:
    """Index of the first day the money is below zero, None when it lasts."""
    return safe_daily(balance_minor, net_by_day(due, income))[2]


def closing_balance(balance_minor: int, due: list[int], income: list[int] | None = None) -> int:
    """The money left after the last day of `due`, less the income that can be spent inside it."""
    return balance_minor - sum(net_by_day(due, income))


def safe_daily(balance_minor: int, due_by_day: list[int]) -> tuple[int, int, int | None]:
    """(safe daily, deficit, index of the first day the running balance is below zero) — all in minor units."""
    if not due_by_day:
        return 0, 0, None
    f, min_ratio, min_f, first_neg = balance_minor, None, None, None
    for i, due in enumerate(due_by_day):
        f -= due
        min_f = f if min_f is None else min(min_f, f)
        ratio = f // (i + 1) if f >= 0 else -((-f) // (i + 1))
        min_ratio = ratio if min_ratio is None else min(min_ratio, ratio)
        if f < 0 and first_neg is None:
            first_neg = i
    # floor in tenge: the daily amount is a whole number of tenge
    daily = max(0, min_ratio) // 100 * 100
    return daily, max(0, -min_f), first_neg


def tightest_day(balance_minor: int, due_by_day: list[int]) -> tuple[int, int] | None:
    """(index of the day that fixes the limit, money left on it): the day with the lowest left-per-day ratio, the
    earliest on a tie. Same arithmetic as safe_daily, for explaining it."""
    best: tuple[int, int, int] | None = None
    f = balance_minor
    for i, due in enumerate(due_by_day):
        f -= due
        ratio = f // (i + 1) if f >= 0 else -((-f) // (i + 1))
        if best is None or ratio < best[0]:
            best = (ratio, i, f)
    return None if best is None else (best[1], best[2])


def next_payout(start: date, day: int, settled: frozenset[date] = frozenset()) -> date:
    """The first payout date of the day of month `day` on or after `start` that is not settled: a payout the money of
    which has already arrived (the user linked the operation to it, maybe before its date) is not waited for."""
    d = next_monthly(start, day)
    while d in settled:
        d = next_monthly(d + timedelta(days=1), day)
    return d


NO_INCOME_DAYS = 30  # the horizon without a confirmed payout
RUNWAY_DAYS = 180  # how far "the money lasts for N days" looks when no payout is known
DEFAULT_LEVEL = 5


def _whole(minor: int | Fraction) -> int:
    """Down to whole tenge, never negative."""
    return max(0, int(minor // 100)) * 100


def previous_monthly(before: date, day: int) -> date:
    """The last day of month `day` strictly before `before`."""
    first = before.replace(day=1) - timedelta(days=1)
    d = monthly_date(before.year, before.month, day)
    return d if d < before else monthly_date(first.year, first.month, day)


def payments_in(today: date, days: int, monthly, one_off) -> list[Payment]:
    """Payments of the horizon on the day they leave. A payment with a window (`pay_until`, the 7th element of its row)
    is counted on the last day it may be made, the way the person said they will pay it: the one owner of that day is
    `deadline`, the limit, the forecast and the reminders read it. One whose day has passed but whose last day has not
    is still to be paid (its month's amount is what is left of it, 0 when paid)."""
    until = today + timedelta(days=days - 1)
    out: list[Payment] = []
    for day, amount, name, ref, ends_at, by_month, *rest in monthly:
        window = rest[0] if rest else None
        d = next_monthly(today, day)
        if window and (before := previous_monthly(today, day)) and deadline(before, window) >= today:
            d = before
        while True:
            last = deadline(d, window)
            if last > until:
                break
            key = f"{d.year}-{d.month:02d}"
            if not ends_at or key <= ends_at:
                a = (by_month or {}).get(key)
                a = amount if a is None else a
                if a > 0:  # already paid by linked operations
                    out.append(Payment(max(last, today), a, name, ref))
            d = next_monthly(d + timedelta(days=1), day)
    for p in one_off:
        d = max(p.due, today)
        if d <= until and p.amount_minor > 0:
            out.append(Payment(d, p.amount_minor, p.name, p.ref, p.overdue))
    return out


def _needs(today: date, days: int, needs: Callable[[date], Fraction] | None) -> list[int]:
    out, done = [0] * days, Fraction(0)
    if needs is not None:  # cumulative rounding: a monthly need never loses tiyn over the days
        for i in range(days):
            before = round(done)
            done += needs(today + timedelta(days=i))
            out[i] = round(done) - before
    return out


def _by_day(today: date, days: int, payments: list[Payment]) -> list[int]:
    out = [0] * days
    for p in payments:
        out[(p.due - today).days] += p.amount_minor
    return out


def income_by_day(today: date, days: int, incoming) -> list[int]:
    out = [0] * days
    for on, amount in incoming:
        k = (on - today).days + 1  # spendable from the day after it comes
        if 0 < k < days:
            out[k] += amount
    return out


def _add(a: list[int], b: list[int]) -> list[int]:
    return [x + y for x, y in zip(a, b, strict=False)]


def cover(pool_minor: int, payments: list[Payment], levels: dict[str, int]) -> list[OrderedPayment]:
    """Which payments the money covers: by level, inside a level the overdue and the earliest first; one that does not
    fit whole is passed over, so a smaller one after it can still be closed. The last level (subscriptions, savings) waits while anything above it is
    short: the money left there belongs to the rent or the loan."""
    level = lambda p: levels.get(p.ref, DEFAULT_LEVEL)  # noqa: E731
    out, left, short = [], max(0, pool_minor), False
    for p in sorted(payments, key=lambda p: (level(p), not p.overdue, p.due, p.amount_minor)):
        fits = p.amount_minor <= left and not (short and level(p) >= DEFAULT_LEVEL)
        short = short or not fits
        left -= p.amount_minor if fits else 0
        out.append(OrderedPayment(p, level(p), fits))
    return out


def compute(today: date, balance_minor: int, income_days: list[int],
            monthly: list[tuple[int, int, str, str, str | None, dict[str, int | None] | None]],
            one_off: list[Payment] = (), needs: Callable[[date], Fraction] | None = None,
            settled: frozenset[date] = frozenset(), *, no_income_days: int = NO_INCOME_DAYS,
            levels: dict[str, int] | None = None, flexible: frozenset[str] = frozenset(),
            delayed: frozenset[date] = frozenset(), incoming: list[tuple[date, int]] = ()) -> SafeToSpend:
    """monthly: (day of month, amount, name, ref, endsAt YYYY-MM or None, amounts by YYYY-MM from rules or None
    [, last day of the window the payment may be made in]); a payment with a window leaves on that last day.
    settled: payout dates already received (see `next_payout`): the horizon runs to the one after them.
    delayed: new dates of payouts the user said are late: the horizon ends before the nearest one too.
    flexible: refs of payments by choice (a debt to a person without a schedule). They count after the needs and the
    payments: when something is short they are the first to go, all of them, and are named in `skipped`.
    incoming: (day, amount) of planned one-off incomes, counted from the day after; the horizon does not change.
    levels: payment ref -> its level when the money does not cover everything (services/limit_inputs.level)."""
    if flexible:
        rest = dict(income_days=income_days, needs=needs, settled=settled, no_income_days=no_income_days, levels=levels,
                    delayed=delayed, incoming=incoming)
        r = compute(today, balance_minor, monthly=monthly, one_off=one_off, **rest)
        by_choice = [p for p in r.payments if p.ref in flexible]
        if r.deficit_minor and by_choice:
            r = compute(today, balance_minor, monthly=[m for m in monthly if m[3] not in flexible],
                        one_off=[p for p in one_off if p.ref not in flexible], **rest)
            r.skipped = by_choice
        return r
    levels = levels or {}
    # strictly after today: money expected today is not counted as received, and the next payout is a later one
    nxt = min([next_payout(today + timedelta(days=1), d, settled) for d in income_days]
              + [d for d in delayed if d > today], default=None)
    days = (nxt - today).days if nxt else no_income_days
    until = today + timedelta(days=days - 1)
    inside = payments_in(today, days, monthly, one_off)
    pay_due, need_due = _by_day(today, days, inside), _needs(today, days, needs)
    due = _add(pay_due, need_due)
    income = income_by_day(today, days, incoming)
    free, deficit, first_neg = safe_daily(balance_minor, net_by_day(due, income))
    needs_total = sum(need_due)
    tight = tightest_day(balance_minor, net_by_day(due, income))

    everyday = [p for p in inside if levels.get(p.ref) == 0]  # needs kept as payments
    living = needs_total + sum(p.amount_minor for p in everyday)
    if not deficit:
        mode, limit = "normal", safe_daily(balance_minor, net_by_day(pay_due, income))[0]
    elif not safe_daily(balance_minor, net_by_day(_add(need_due, _by_day(today, days, everyday)), income))[1]:
        mode, limit = "needs", _whole(Fraction(living, days))
    else:
        mode, limit = "survival", _whole(Fraction(min(living, balance_minor), days))

    runway = first_neg
    if runway is None and nxt is None:
        ahead = _add(_by_day(today, RUNWAY_DAYS, payments_in(today, RUNWAY_DAYS, monthly, one_off)),
                     _needs(today, RUNWAY_DAYS, needs))
        runway = safe_daily(balance_minor, net_by_day(ahead, income_by_day(today, RUNWAY_DAYS, incoming)))[2]
    return SafeToSpend(days, until, "income" if nxt else "fixed", nxt, free, deficit,
                       today + timedelta(days=first_neg) if first_neg is not None else None,
                       sorted(inside, key=lambda p: p.due), needs_total, due, income,
                       mode=mode, limit_daily_minor=limit, needs_daily_minor=_whole(Fraction(needs_total, days)),
                       runway_days=runway,
                       payments_cover_minor=min(max(0, balance_minor - needs_total), sum(p.amount_minor for p in inside)),
                       payment_order=cover(balance_minor - needs_total, inside, levels),
                       balance_minor=balance_minor, pay_due=pay_due,
                       tight_day=0 if tight is None else tight[0] + 1, tight_left_minor=0 if tight is None else tight[1],
                       tight_payments_minor=0 if tight is None else sum(pay_due[:tight[0] + 1]),
                       tight_needs_minor=0 if tight is None else sum(need_due[:tight[0] + 1]),
                       tight_income_minor=0 if tight is None else sum(income[:tight[0] + 1]))
