"""Official USD/KZT rate from the National Bank of Kazakhstan (nationalbank.kz RSS). Replaces the `demo-seed` points
of the `usdkzt` series: the current month holds the latest published rate, past months the rate on their last day."""
import logging
import urllib.request
from collections.abc import Callable
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import FxRateHistory, MacroSeries, Transaction
from app.services import fx
from app.services.ledger import add_months
from app.services.macro import parse_nbk_rates

LATEST_URL = "https://nationalbank.kz/rss/rates_all.xml"
ON_DATE_URL = "https://nationalbank.kz/rss/get_rates.cfm?fdate={:%d.%m.%Y}"
CODE = "usdkzt"
MONTHS = 12
log = logging.getLogger(__name__)


def fetch(url: str) -> str:
    with urllib.request.urlopen(url, timeout=15) as r:  # noqa: S310 (fixed https URL)
        return r.read(2_000_000).decode("utf-8")


def _store(db: Session, month, value: float) -> None:
    row = db.scalar(select(MacroSeries).where(MacroSeries.code == CODE, MacroSeries.as_of == month))
    if row is None:
        db.add(MacroSeries(code=CODE, as_of=month, value=value, source="nbk"))
    else:
        row.value, row.source = value, "nbk"


def refresh(db: Session, get: Callable[[str], str] = fetch) -> float:
    """Store the latest USD rate, then backfill past months that are still demo values. Returns the latest rate."""
    published, rates = parse_nbk_rates(get(LATEST_URL))
    fx.store(db, published, {c: v for c, v in rates.items() if c in fx.SUPPORTED})
    current = published.replace(day=1)
    _store(db, current, rates["USD"])
    done = set(db.scalars(select(MacroSeries.as_of).where(MacroSeries.code == CODE, MacroSeries.source == "nbk")))
    for i in range(1, MONTHS):
        month = add_months(current, -i)
        if month in done:
            continue
        _, past = parse_nbk_rates(get(ON_DATE_URL.format(add_months(month, 1) - timedelta(days=1))))
        _store(db, month, past["USD"])
    db.commit()
    backfill(db, get)
    return rates["USD"]


BACKFILL = 60  # archive requests per refresh


def backfill(db: Session, get: Callable[[str], str] = fetch) -> int:
    """History for the dates of foreign-currency operations, so each is converted at the rate of its own day."""
    days = set(db.scalars(select(Transaction.booked_on).where(Transaction.currency != "KZT").distinct()))
    have = set(db.scalars(select(FxRateHistory.rate_date).where(FxRateHistory.currency == "USD")))
    done = 0
    for day in sorted(days - have, reverse=True)[:BACKFILL]:
        try:
            _, rates = parse_nbk_rates(get(ON_DATE_URL.format(day)))
        except Exception:  # noqa: BLE001 (a feed gap must not stop the refresh; the next one tries again)
            log.warning("no NBK rates for %s", day)
            continue
        for cur, value in rates.items():
            if cur in fx.SUPPORTED and not db.scalar(select(FxRateHistory.id).where(
                    FxRateHistory.currency == cur, FxRateHistory.rate_date == day)):
                db.add(FxRateHistory(currency=cur, rate_date=day, rate=value))
        done += 1
        db.commit()
    return done
