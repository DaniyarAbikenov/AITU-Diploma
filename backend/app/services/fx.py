"""Official exchange rates (nationalbank.kz) and conversion of foreign-currency money to tenge.

Money of every account stays in its own currency (integer minor units of that currency). Tenge equivalents are
derived at read time and are never stored back; see docs/decisions.md.

Two rules, one owner (docs/architecture/sources-of-truth.md, SoT-002):
- an event (an operation, a payment made, a payout received) is worth tenge at the rate of its day: `event_kzt`;
- a state now (a balance, a plan item still ahead) is worth tenge at the latest rate: `now_kzt`.
Both answer None when the currency has no rate at all: the caller decides what "unknown" means for it, never 0."""
import logging
from bisect import bisect_right
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.core.config import as_of, settings
from app.models import FxRate, FxRateHistory, MacroSeries

SUPPORTED = ("KZT", "USD", "EUR", "RUB")
log = logging.getLogger(__name__)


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
        # the history row of the same day holds the same value: the rate "now" and the rate of an event of that day
        # must never disagree (a re-published or corrected rate replaces the old one in both places)
        hist = db.scalar(select(FxRateHistory).where(FxRateHistory.currency == cur, FxRateHistory.rate_date == published))
        if hist is None:
            db.add(FxRateHistory(currency=cur, rate_date=published, rate=value))
        else:
            hist.rate = value
    db.flush()


def latest(db: Session, currency: str) -> Rate | None:
    if currency == "KZT":
        return Rate("KZT", 1.0, as_of(), None, "fixed")
    cache = db.info.setdefault("fx_latest", {})  # asked for every foreign-currency item; a miss is cached too
    if currency not in cache:
        cache[currency] = _latest(db, currency)
    return cache[currency]


def _latest(db: Session, currency: str) -> Rate | None:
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


def _history(db: Session, currency: str) -> tuple[list[date], list[float]]:
    """All published rates of a currency, oldest first, read once per session: an overview asks for the rate of
    every operation's day, hundreds of times per request, and each ask used to be a query of its own."""
    cache = db.info.setdefault("fx_history", {})
    got = cache.get(currency)
    if got is None:
        rows = db.execute(select(FxRateHistory.rate_date, FxRateHistory.rate)
                          .where(FxRateHistory.currency == currency).order_by(FxRateHistory.rate_date)).all()
        got = cache[currency] = ([r[0] for r in rows], [r[1] for r in rows])
    return got


@event.listens_for(Session, "after_flush")
def _forget_history(session, _ctx) -> None:
    if any(isinstance(o, (FxRateHistory, FxRate, MacroSeries)) for o in (*session.new, *session.dirty, *session.deleted)):
        session.info.pop("fx_history", None)
        session.info.pop("fx_latest", None)


def rate_on(db: Session, currency: str, day: date) -> float | None:
    """Official rate on a day (the last publication on or before it), or None when history does not reach back."""
    if currency == "KZT":
        return 1.0
    days, rates = _history(db, currency)
    i = bisect_right(days, day)
    return rates[i - 1] if i else None


def change_since(db: Session, currency: str, day: date, max_gap_days: int) -> tuple[float, Rate] | None:
    """(the official rate on `day`, the latest rate) to measure a change between them; None when the latest one is
    stale or the history has no publication within `max_gap_days` before the day."""
    now = latest(db, currency)
    days, rates = _history(db, currency)
    i = bisect_right(days, day)
    if now is None or now.stale or not i or (day - days[i - 1]).days > max_gap_days:
        return None
    return rates[i - 1], now


def factor_on(db: Session, currency: str, day: date) -> float | None:
    """Rate of an event that happened on `day`: the official one of that day; the latest one only when history
    does not reach back (the backfill in services/nbk.py closes such gaps)."""
    return rate_on(db, currency, day) or factor(db, currency)


def convert_on(db: Session, minor: int, source: str, target: str, day: date) -> int | None:
    """Minor units of one currency in another at the official rates of `day` (through tenge)."""
    a, b = factor_on(db, source, day), factor_on(db, target, day)
    return None if a is None or not b else round(minor * a / b)


def event_kzt(db: Session, minor: int, currency: str | None, day: date) -> int | None:
    """Minor units of an event of `day` in tenge at the rate of that day (the latest one when the history does not
    reach back); None when the currency has no rate at all."""
    if not currency or currency == "KZT":
        return minor
    f = factor_on(db, currency, day)
    return None if f is None else round(minor * f)


def now_kzt(db: Session, minor: int, currency: str | None) -> int | None:
    """Minor units of something held or due now in tenge at the latest rate; None when the currency has no rate."""
    if not currency or currency == "KZT":
        return minor
    f = factor(db, currency)
    return None if f is None else round(minor * f)


def to_kzt_minor(amount_minor: int, rate: Rate | None) -> int | None:
    return None if rate is None else round(amount_minor * rate.rate)


def factor(db: Session, currency: str) -> float | None:
    """Tenge per unit of the currency: 1 for tenge, the latest official rate, None when there is none."""
    r = latest(db, currency or "KZT")
    return None if r is None else r.rate


def kzt(db: Session, minor: int, currency: str | None) -> int:
    """Minor units of a plan item (a payment, an income, a planned item) in tenge at the latest rate.

    A plan item in a currency without a rate does not exist: every way to create one or to change its currency asks
    for the rate (`require_rate`; the detected payments skip such a currency), and rates are never deleted
    (SoT-008, tests/test_sources_of_truth.py). Should one appear anyway, it is a data error: it is written to the error
    log and the amount counts as 0, the screens do not change."""
    v = now_kzt(db, minor, currency)
    if v is None:
        log.error("plan item in %s without an official rate: its amount counts as 0 ₸", currency)
        return 0
    return v


def require_rate(db: Session, currency: str) -> None:
    """422 for a plan item in a currency that has no official rate yet."""
    from app.core.errors import ApiError

    if currency != "KZT" and factor(db, currency) is None:
        raise ApiError(422, f"Нет официального курса {currency}: сначала дождитесь курсов НБ или укажите тенге")
