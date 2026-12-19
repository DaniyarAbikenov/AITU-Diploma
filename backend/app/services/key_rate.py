"""Base rate of the National Bank of Kazakhstan (nationalbank.kz, "График принятия решений по базовой ставке").

Only the official decisions are read; nothing about the next one is forecast. The page lists the decisions of a year in
a table (date, rate, corridor); the years are separate pages found through the links of the main one. The decisions are
kept in the system variable `rate.decisions`, and the monthly series `macro_series` code `rate` (the rate in force at
the end of each month, the current month: the latest) follows from them, replacing the demo points.
A value typed by the admin (`rate.manual`: {"value": 15.75, "asOf": "2026-12-07"}) is the fallback: it is used when the
loader has not succeeded for `STALE_DAYS` and the typed decision is not older than the loaded one."""
from __future__ import annotations

import html
import logging
import re
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.models import MacroSeries, SystemVariable
from app.services import sysvars
from app.services.ledger import add_months

BASE = "https://nationalbank.kz"
INDEX_URL = BASE + "/ru/news/grafik-prinyatiya-resheniy-po-bazovoy-stavke"
CODE = "rate"
STALE_DAYS = 14  # the loader has not succeeded for so long: the loaded value is shown as possibly outdated
MONTHS = 24
log = logging.getLogger(__name__)
last_run: dict = {}  # the latest run of this process, for the admin's health page


@dataclass(frozen=True)
class Decision:
    on: date
    rate: float
    low: float | None = None
    high: float | None = None


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as r:  # noqa: S310 (fixed https address)
        return r.read(4_000_000).decode("utf-8", "replace")


def _text(cell: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", cell))).replace("\xa0", " ").strip()


def _num(s: str) -> float | None:
    m = re.fullmatch(r"\d{1,2}(?:[.,]\d+)?", s.strip().replace(" ", ""))
    return float(m.group().replace(",", ".")) if m else None


def parse_decisions(page: str) -> list[Decision]:
    """Rows with a date and a rate. Announced future dates (with an asterisk, no rate) and the header are skipped."""
    out = []
    for row in re.findall(r"<tr.*?</tr>", page, re.S):
        cells = [_text(c) for c in re.findall(r"<t[dh].*?</t[dh]>", row, re.S)]
        if len(cells) < 2 or not re.fullmatch(r"\d{2}\.\d{2}\.\d{4}", cells[0]):
            continue
        rate = _num(cells[1])
        if rate is None or not 0 < rate < 100:
            continue
        d, m, y = cells[0].split(".")
        low = high = None
        if len(cells) > 2 and (c := re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*[-–—]\s*(\d+(?:[.,]\d+)?)", cells[2])):
            low, high = float(c[1].replace(",", ".")), float(c[2].replace(",", "."))
        out.append(Decision(date(int(y), int(m), int(d)), rate, low, high))
    return sorted(out, key=lambda x: x.on)


def year_pages(index: str, today: date) -> list[str]:
    """Addresses of the pages of this and the previous year, from the links "…/rubrics/<id>">2026"."""
    found = {int(y): path for path, y in re.findall(r'href="([^"]*/rubrics/\d+)"[^>]*>\s*(20\d\d)\s*<', index)}
    return [BASE + p if p.startswith("/") else p for y, p in sorted(found.items()) if y in (today.year, today.year - 1)]


def _var(db: Session, key: str):
    return db.scalar(select(SystemVariable).where(SystemVariable.key == key))


def stored(db: Session) -> list[Decision]:
    raw = sysvars.get(db, "rate.decisions") or []
    out = []
    for r in raw:
        try:
            out.append(Decision(date.fromisoformat(r["on"]), float(r["rate"]), r.get("low"), r.get("high")))
        except (KeyError, TypeError, ValueError):
            continue
    return sorted(out, key=lambda x: x.on)


def in_force(decisions: list[Decision], day: date) -> Decision | None:
    known = [d for d in decisions if d.on <= day]
    return known[-1] if known else None


def rebuild_series(db: Session, decisions: list[Decision], today: date) -> None:
    """Monthly points: the rate in force on the last day of the month (this month: today)."""
    db.execute(delete(MacroSeries).where(MacroSeries.code == CODE, MacroSeries.source == "demo-seed"))
    month = today.replace(day=1)
    have = {r.as_of: r for r in db.scalars(select(MacroSeries).where(MacroSeries.code == CODE))}
    for i in range(MONTHS):
        m = add_months(month, -i)
        d = in_force(decisions, today if i == 0 else add_months(m, 1) - timedelta(days=1))
        if d is None:
            continue
        row = have.get(m)
        if row is None:
            db.add(MacroSeries(code=CODE, as_of=m, value=d.rate, source="nbk"))
        else:
            row.value, row.source = d.rate, "nbk"


def refresh(db: Session, get: Callable[[str], str] = fetch, today: date | None = None) -> Decision:
    """Reads the decisions of this and the previous year and stores them. Returns the decision in force today."""
    today = today or datetime.now(timezone.utc).date()
    pages = year_pages(get(INDEX_URL), today)
    if not pages:
        raise ValueError("no year pages found on the base rate page")
    decisions: dict[date, Decision] = {}
    for url in pages:
        for d in parse_decisions(get(url)):
            decisions[d.on] = d
    found = sorted(decisions.values(), key=lambda x: x.on)
    if not found:
        raise ValueError("no decisions found on the base rate page")
    keep = {d.on: d for d in stored(db)}
    keep.update(decisions)
    merged = sorted(keep.values(), key=lambda x: x.on)
    payload = [{"on": d.on.isoformat(), "rate": d.rate, "low": d.low, "high": d.high} for d in merged]
    if sysvars.get(db, "rate.decisions") != payload:
        sysvars.put(db, "rate.decisions", payload, None, category="rate", title_ru="Базовая ставка НБ РК: решения (загружаются сами)",
                    unit="%", note="nationalbank.kz")
    meta = _var(db, "rate.checked")
    stamp = today.isoformat()
    if meta is None:
        sysvars.put(db, "rate.checked", stamp, None, category="rate", title_ru="Базовая ставка: когда проверена страница", note="nationalbank.kz")
    else:
        meta.value = stamp  # a check is not a change: no new version
    rebuild_series(db, merged, today)
    db.commit()
    last_run.update(at=datetime.now(timezone.utc), ok=True)
    return in_force(merged, today)  # type: ignore[return-value]


def check_variable(db: Session, key: str, value) -> None:
    """Called by the admin's PUT /admin/variables/{key}: the manual rate is {"value": 15.75, "asOf": "YYYY-MM-DD"}."""
    if key != "rate.manual":
        return
    try:
        ok = isinstance(value, dict) and 0 < float(value["value"]) < 100 and date.fromisoformat(value["asOf"]) <= date.today() + timedelta(days=1)
    except (KeyError, TypeError, ValueError):
        ok = False
    if not ok:
        raise ApiError(422, 'Базовая ставка вручную: {"value": 15.75, "asOf": "2026-12-07"}')


def current(db: Session, today: date) -> dict | None:
    """The rate for the screens: {value, asOf, low, high, source: nbk|manual, stale}. None when nothing is known."""
    loaded = in_force(stored(db), today)
    checked = sysvars.get(db, "rate.checked")
    fresh = False
    if checked:
        try:
            fresh = (today - date.fromisoformat(checked)).days <= STALE_DAYS
        except ValueError:
            pass
    manual = sysvars.get(db, "rate.manual")
    m = None
    try:
        if isinstance(manual, dict):
            m = Decision(date.fromisoformat(manual["asOf"]), float(manual["value"]))
    except (KeyError, TypeError, ValueError):
        m = None
    if m is not None and m.on <= today and (loaded is None or (m.on > loaded.on) or not fresh):
        pick, source = m, "manual"
        if loaded is not None and loaded.on > m.on:
            pick, source = loaded, "nbk"
    elif loaded is not None:
        pick, source = loaded, "nbk"
    else:
        return None
    return {"value": pick.rate, "asOf": pick.on.isoformat(), "low": pick.low, "high": pick.high, "source": source,
            "stale": source == "nbk" and not fresh}


def real_rate(rate: float, inflation: float) -> float:
    """Rate against inflation in percentage points (the exact Fisher form is not needed at these sizes)."""
    return round(rate - inflation, 2)
