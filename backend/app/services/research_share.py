"""Monthly numbers for the forecast model, shared only by a person who agreed (docs/proposal/research-share.md).

What is taken: for each complete month one row of coarse numbers: the month, a band of income, spending to income,
the shares of the built-in categories (steps of 5 %) and how far the 30, 60 and 90-day forecast, made on the first
day of the month, missed. What never leaves: the file, operations, exact amounts and dates, merchants and
descriptions, names, card and account numbers, the person's id, email and city. Own categories fall into "other".

Consent is separate from sign-up, off by default and versioned. The rows are tied to the person only by a random key
kept in their own row (`users.research_key`): withdrawing deletes the rows at once and drops the key, switching on
again makes a new one. Because of the key the rows are pseudonymous, not anonymous, so they are personal data.
Only this module writes `research_rows`; a test checks its columns."""
import secrets
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

import numpy as np
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import RESERVED_EMAILS
from app.core.config import as_of as app_today
from app.domain import spend_models as sm
from app.domain.months import add_months, month_key
from app.models import ResearchRow, User
from app.services import ledger
from app.services.merchant_hints import VOTABLE

CONSENT_VERSION = "2026-12-25-research"  # the text in frontend/src/shared/i18n/legal.ts (researchConsent)
HORIZONS = (30, 60, 90)
MIN_HISTORY_DAYS = 90  # a forecast needs this much before its origin
MAX_MONTHS = 12
STEP = 5
# income bands in thousands of tenge a month: upper bounds, the last is open
BANDS = [(100, "до 100"), (200, "100–200"), (300, "200–300"), (500, "300–500"), (800, "500–800"), (1200, "800–1200")]
OPEN_BAND = "от 1200"
NO_BAND = "нет дохода"


def eligible(u: User) -> bool:
    return u.role == "user" and u.email not in RESERVED_EMAILS


def active(u: User) -> bool:
    return bool(u.research_key) and u.research_consent_at is not None and u.research_revoked_at is None


def band(income: float) -> str:
    if income <= 0:
        return NO_BAND
    k = income / 1000
    return next((label for top, label in BANDS if k < top), OPEN_BAND)


def step(pct: float) -> int:
    return int(round(pct / STEP)) * STEP


def banks_of(db: Session, u: User) -> int:
    from app.models import Account

    n = db.scalar(select(func.count(func.distinct(Account.bank))).where(Account.user_id == u.id)) or 1
    return min(max(n, 1), 3)


def _month_row(ctx, series_all: sm.Series, month: date, today: date) -> dict | None:
    """The numbers of one complete month, or None when there is nothing to say about it."""
    end = add_months(month, 1)
    txs = [t for t in ctx.txs if month <= t.on < end]
    if not txs:
        return None
    income = sum(t.amount for t in txs if t.earned and t.amount > 0)
    out = [t for t in txs if t.amount < 0 and t.category != "savings"]
    spent = sum(-t.amount for t in out)
    by: dict[str, float] = defaultdict(float)
    for t in out:
        by[t.category if t.category in VOTABLE else "other"] += -t.amount
    shares = {c: step(100 * v / spent) for c, v in by.items() if spent > 0 and step(100 * v / spent) > 0}
    origin = month - timedelta(days=1)
    before = [t for t in ctx.txs if t.on <= origin]
    errs: dict[int, float | None] = dict.fromkeys(HORIZONS)
    first = min((t.on for t in ctx.txs), default=None)
    if before and first is not None and (origin - first).days >= MIN_HISTORY_DAYS:
        fit = sm.METHODS[sm.DEFAULT].fit(sm.series(before, origin))
        last = series_all.as_of - timedelta(days=1)  # the last day with a full series
        for h in HORIZONS:
            if origin + timedelta(days=h) > min(last, today - timedelta(days=1)):
                continue
            mean = float(np.sum(fit.mean(sm.forecast_days(origin, h))))
            i = (origin - series_all.start).days + 1
            real = float(series_all.values[i:i + h].sum())
            if mean > 0:
                errs[h] = round((real - mean) / mean, 2)
    return {"month": month_key(month), "income_band": band(income),
            "spend_pct": step(100 * spent / income) if income > 0 else None, "shares": shares,
            "err30": errs[30], "err60": errs[60], "err90": errs[90],
            "history_months": max(0, (origin - first).days // 30) if first else 0}


def build_rows(db: Session, u: User) -> list[dict]:
    """Rows for the last complete months, from the person's own data. Nothing is stored here."""
    today = app_today(u)
    ctx = ledger.build_context(db, u, today, history_days=sm.MAX_DAYS)
    if not ctx.txs:
        return []
    series_all = sm.series(ctx.txs, today)
    cur = date(today.year, today.month, 1)
    rows = []
    for k in range(1, MAX_MONTHS + 1):
        r = _month_row(ctx, series_all, add_months(cur, -k), today)
        if r:
            rows.append(r)
    banks = banks_of(db, u)
    return [{**r, "banks": banks} for r in rows]


def preview(db: Session, u: User) -> dict | None:
    """The newest row on the person's own numbers: what the consent screen shows before anything is stored."""
    rows = build_rows(db, u)
    return rows[0] if rows else None


def sync(db: Session, u: User) -> int:
    """Store the months not stored yet (and refresh the stored ones). Only for a person who agreed."""
    if not active(u) or not eligible(u):
        return 0
    n = 0
    have = {r.month: r for r in db.scalars(select(ResearchRow).where(ResearchRow.research_key == u.research_key))}
    for r in build_rows(db, u):
        row = have.get(r["month"])
        if row is None:
            db.add(ResearchRow(research_key=u.research_key, **r))
            n += 1
        else:
            for k, v in r.items():
                setattr(row, k, v)
    db.commit()
    return n


def give_consent(db: Session, u: User) -> int:
    if not eligible(u):
        return 0
    u.research_key = secrets.token_hex(16)  # a new key each time: older rows, if any, cannot be linked back
    u.research_consent_at, u.research_consent_version = datetime.now(timezone.utc), CONSENT_VERSION
    u.research_revoked_at = None
    db.commit()
    return sync(db, u)


def forget(db: Session, u: User, commit: bool = True) -> int:
    """Withdraw: the rows are deleted now and the key is dropped."""
    n = 0
    if u.research_key:
        n = db.execute(delete(ResearchRow).where(ResearchRow.research_key == u.research_key)).rowcount or 0
    if u.research_consent_at is not None:
        u.research_revoked_at = datetime.now(timezone.utc)
    u.research_key, u.research_consent_at, u.research_consent_version = None, None, None
    if commit:
        db.commit()
    return n


def rows_of(db: Session, u: User) -> list[ResearchRow]:
    if not u.research_key:
        return []
    return list(db.scalars(select(ResearchRow).where(ResearchRow.research_key == u.research_key)
                           .order_by(ResearchRow.month.desc())))


def public(r: ResearchRow | dict) -> dict:
    g = (lambda k: r[k]) if isinstance(r, dict) else (lambda k: getattr(r, k))
    return {"month": g("month"), "incomeBand": g("income_band"), "spendPct": g("spend_pct"), "shares": g("shares"),
            "err30": g("err30"), "err60": g("err60"), "err90": g("err90"), "banks": g("banks"),
            "historyMonths": g("history_months")}


def status(db: Session, u: User) -> dict:
    rows = rows_of(db, u)
    return {"on": active(u), "consentAt": u.research_consent_at.isoformat() if u.research_consent_at else None,
            "consentVersion": u.research_consent_version, "currentVersion": CONSENT_VERSION,
            "available": eligible(u), "months": len(rows),
            "lastAt": max(r.created_at for r in rows).isoformat() if rows else None}
