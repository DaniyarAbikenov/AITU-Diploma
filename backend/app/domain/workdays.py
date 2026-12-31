"""Days off in Kazakhstan and the day a salary due on one of them is paid.

Labour Code, art. 113: a payday that falls on a weekend or a holiday is paid the day before it. Not the same list as
`calendar_features.holidays`: that one is the days people spend on (Oraza ait is there, a moved day off is not), and the
spending models are calibrated with it.

A public holiday on a weekend makes the next working day a day off; 7 January and Kurban ait are days off that do not
move. The government may also move single days off by a yearly order: those are not known here. Right for 2022 and later."""
from datetime import date, timedelta
from functools import lru_cache

from app.domain.calendar_features import KURBAN

ONE = timedelta(days=1)
MAX_SHIFT = 10  # longer than any run of days off


def _public(year: int) -> list[date]:
    days = [(1, 1), (1, 2), (3, 8), (3, 21), (3, 22), (3, 23), (5, 1), (5, 7), (5, 9), (7, 6), (10, 25), (12, 16)]
    # Constitution Day: 30 August until the law of 11 June 2026, 15 March after it
    days += [(3, 15)] if year >= 2027 else [(8, 30)] if year < 2026 else []
    return sorted(date(year, m, d) for m, d in days)


@lru_cache(maxsize=64)
def _off(year: int) -> frozenset[date]:
    public = _public(year)
    out = {*public, date(year, 1, 7)}
    if year in KURBAN:
        out.add(date(year, *KURBAN[year]))
    for d in public:
        if d.weekday() >= 5:
            while d.weekday() >= 5 or d in out:
                d += ONE
            out.add(d)
    return frozenset(out)


def is_day_off(d: date) -> bool:
    return d.weekday() >= 5 or d in _off(d.year)


def paid_on(due: date) -> date:
    """The day a salary due on `due` is paid: `due` itself, or the last working day before it."""
    while is_day_off(due):
        due -= ONE
    return due
