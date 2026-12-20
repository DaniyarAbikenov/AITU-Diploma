"""Calendar months: keys like "2026-12", shifts, the last day of a short month."""
import calendar
from datetime import date


def month_key(d: date) -> str:
    return f"{d.year}-{d.month:02d}"


def add_months(d: date, n: int) -> date:
    idx = d.year * 12 + d.month - 1 + n
    return date(idx // 12, idx % 12 + 1, 1)


def clamp_day(year: int, month: int, day: int) -> int:
    return min(day, calendar.monthrange(year, month)[1])

