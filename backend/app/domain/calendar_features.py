"""Calendar of the forecast day: weekday, part of the month, days after an income, public holidays of Kazakhstan.

Everything here is known in advance (a holiday, a payday from the plan or the history), so a forecast may use it
without looking into the future."""
from datetime import date, timedelta

# Fixed public holidays and memorable days with spending (month, day). Republic Day (25 Oct) since 2022.
FIXED = [(1, 1), (1, 2), (1, 7), (3, 8), (3, 21), (3, 22), (3, 23), (5, 1), (5, 7), (5, 9), (7, 6), (8, 30), (12, 16)]
# Floating dates by the Islamic calendar (DUMK can shift a date by a day). Kurban ait is a day off; Oraza ait is not,
# but is a day of spending. Outside 2015-2031 the forecast simply does not know them (see `known_year`).
KURBAN = {2015: (9, 24), 2016: (9, 12), 2017: (9, 1), 2018: (8, 21), 2019: (8, 11), 2020: (7, 31), 2021: (7, 20),
          2022: (7, 9), 2023: (6, 28), 2024: (6, 16), 2025: (6, 6), 2026: (5, 27), 2027: (5, 16), 2028: (5, 5),
          2029: (4, 24), 2030: (4, 13), 2031: (4, 2)}
ORAZA = {2015: (7, 17), 2016: (7, 6), 2017: (6, 25), 2018: (6, 15), 2019: (6, 4), 2020: (5, 24), 2021: (5, 13),
         2022: (5, 2), 2023: (4, 21), 2024: (4, 10), 2025: (3, 30), 2026: (3, 20), 2027: (3, 9), 2028: (2, 26),
         2029: (2, 14), 2030: (2, 4), 2031: (1, 24)}


def known_year(year: int) -> bool:
    return year in KURBAN and year in ORAZA


def holidays(year: int) -> set[date]:
    out = {date(year, m, d) for m, d in FIXED}
    if year >= 2022:
        out.add(date(year, 10, 25))
    for table in (KURBAN, ORAZA):
        if year in table:
            out.add(date(year, *table[year]))
    return out


_cache: dict[int, set[date]] = {}


def is_holiday(d: date) -> bool:
    if d.year not in _cache:
        _cache[d.year] = holidays(d.year)
    return d in _cache[d.year]


def holiday_kind(d: date) -> str:
    """'holiday', 'eve' (the day before one, shopping for it) or 'none'."""
    if is_holiday(d):
        return "holiday"
    if is_holiday(d + timedelta(days=1)):
        return "eve"
    return "none"


def month_part(d: date) -> str:
    if d.day <= 5:
        return "start"
    if d.day >= 26:
        return "end"
    return "mid"


def paydays(incomes: list[tuple[date, float]], as_of: date, months: int = 3) -> list[int]:
    """Days of the month an income usually arrives on: the days (+-2 merged) that saw an income of at least a fifth of
    the largest one in at least two of the last `months` months."""
    since = as_of - timedelta(days=31 * months)
    recent = [(d, a) for d, a in incomes if since < d <= as_of]
    if not recent:
        return []
    big = max(a for _, a in recent) / 5
    clusters: list[list[date]] = []
    for d, a in sorted(recent, key=lambda x: x[0].day):
        if a < big:
            continue
        if clusters and d.day - clusters[-1][-1].day <= 2:
            clusters[-1].append(d)
        else:
            clusters.append([d])
    out = []
    for c in clusters:
        if len({(d.year, d.month) for d in c}) >= 2:
            days = [d.day for d in c]
            out.append(max(set(days), key=lambda x: (days.count(x), x)))  # the usual day (the latest on a tie)
    return sorted(out)


def days_after_income(d: date, income_days: list[date]) -> int | None:
    """Days since the last income on or before d (None when there is none in 40 days)."""
    best = None
    for x in income_days:
        if x <= d and (best is None or x > best):
            best = x
    if best is None or (d - best).days > 40:
        return None
    return (d - best).days


def projected_paydays(days_of_month: list[int], start: date, end: date) -> list[date]:
    """Income days from start to end by the usual days of the month (a short month takes its last day)."""
    import calendar

    out = []
    y, m = start.year, start.month
    while date(y, m, 1) <= end:
        last = calendar.monthrange(y, m)[1]
        out += [date(y, m, min(k, last)) for k in days_of_month]
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return sorted(d for d in out if start <= d <= end)
