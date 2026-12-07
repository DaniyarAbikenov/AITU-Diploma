"""Official exchange rates (nationalbank.kz) and conversion of foreign-currency money to tenge.

Money of every account stays in its own currency (integer minor units of that currency). Tenge equivalents are
derived at read time from the latest official rate and are never stored back; see docs/decisions.md."""
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import as_of, settings
from app.models import FxRate, FxRateHistory, MacroSeries

SUPPORTED = ("KZT", "USD", "EUR", "RUB")


@dataclass
class Rate:
    currency: str
    rate: float  # tenge per 1 unit
    rate_date: date
    fetched_at: datetime | None
    source: str

    @property
    def stale(self) -> bool:
        """True when the official feed has not been received recently (or never): the value is the last known one."""
        if self.source != "nbk" or self.fetched_at is None:
            return True
        fetched = self.fetched_at if self.fetched_at.tzinfo else self.fetched_at.replace(tzinfo=timezone.utc)
        return datetime.now(timezone.utc) - fetched > timedelta(seconds=3 * settings.nbk_rates_interval)


def store(db: Session, published: date, rates: dict[str, float]) -> None:
    now = datetime.now(timezone.utc)
    for cur, value in rates.items():
        row = db.get(FxRate, cur)
        if row is None:
            db.add(FxRate(currency=cur, rate=value, rate_date=published, fetched_at=now, source="nbk"))
        else:
            row.rate, row.rate_date, row.fetched_at, row.source = value, published, now, "nbk"
        if not db.scalar(select(FxRateHistory.id).where(FxRateHistory.currency == cur, FxRateHistory.rate_date == published)):
            db.add(FxRateHistory(currency=cur, rate_date=published, rate=value))
    db.flush()


def latest(db: Session, currency: str) -> Rate | None:
    if currency == "KZT":
        return Rate("KZT", 1.0, as_of(), None, "fixed")
    row = db.get(FxRate, currency)
    if row is not None:
        return Rate(row.currency, row.rate, row.rate_date, row.fetched_at, row.source)
    if currency == "USD":  # no official feed yet: the last point of the USD/KZT macro series, clearly marked
        m = db.scalar(select(MacroSeries).where(MacroSeries.code == "usdkzt").order_by(MacroSeries.as_of.desc()))
        if m is not None:
            return Rate("USD", m.value, m.as_of, None, m.source)
    return None


def all_rates(db: Session) -> list[Rate]:
    return [r for c in SUPPORTED if c != "KZT" and (r := latest(db, c)) is not None]


def rate_on(db: Session, currency: str, day: date) -> float | None:
    """Official rate on a day (the last publication on or before it), or None when history does not reach back."""
    if currency == "KZT":
        return 1.0
    row = db.scalar(select(FxRateHistory).where(FxRateHistory.currency == currency, FxRateHistory.rate_date <= day)
                    .order_by(FxRateHistory.rate_date.desc()))
    return row.rate if row else None


def factor_on(db: Session, currency: str, day: date) -> float | None:
    """Rate of an event that happened on `day`: the official one of that day; the latest one only when history
    does not reach back (the backfill in services/nbk.py closes such gaps)."""
    return rate_on(db, currency, day) or factor(db, currency)


def convert_on(db: Session, minor: int, source: str, target: str, day: date) -> int | None:
    """Minor units of one currency in another at the official rates of `day` (through tenge)."""
    a, b = factor_on(db, source, day), factor_on(db, target, day)
    return None if a is None or not b else round(minor * a / b)


def to_kzt_minor(amount_minor: int, rate: Rate | None) -> int | None:
    return None if rate is None else round(amount_minor * rate.rate)


def factor(db: Session, currency: str) -> float | None:
    """Tenge per unit of the currency: 1 for tenge, the latest official rate, None when there is none."""
    r = latest(db, currency or "KZT")
    return None if r is None else r.rate


def kzt(db: Session, minor: int, currency: str | None) -> int:
    """Minor units of a plan item in tenge. Without a rate the amount is not known in tenge and counts as 0: creating an
    item in a currency without a rate is refused (`require_rate`), so this is only a safety net."""
    if not currency or currency == "KZT":
        return minor
    f = factor(db, currency)
    return 0 if f is None else round(minor * f)


def require_rate(db: Session, currency: str) -> None:
    """422 for a plan item in a currency that has no official rate yet."""
    from app.core.errors import ApiError

    if currency != "KZT" and factor(db, currency) is None:
        raise ApiError(422, f"Нет официального курса {currency}: сначала дождитесь курсов НБ или укажите тенге")
