"""Labour market numbers of the Bureau of National Statistics (stat.gov.kz), quarterly: the unemployment rate and the
average and median monthly wage. They are reference numbers beside the "loss of income" scenario ("what the market looks
like"), never an input of the forecast: the rate of unemployment is not the chance that this person loses a job, and
nothing here says how long a search takes (the bureau's publication has no such figure).

Where it goes: the system variable `labor.reference` (versioned) with the period, the publication date and the link of
each number. Running again changes nothing until the bureau publishes a new quarter. A failure of one source leaves its
previous value. By hand: `python -m app.services.labor_stats`."""
from __future__ import annotations

import html
import logging
import re
import urllib.request
from collections.abc import Callable
from datetime import date, datetime, timezone

from sqlalchemy.orm import Session

from app.services import sysvars

SITE = "https://stat.gov.kz"
EMPLOYMENT = SITE + "/ru/industries/labor-and-income/stat-empt-unempl/"
WAGES = SITE + "/ru/industries/labor-and-income/stat-wags/"
KEY = "labor.reference"
ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4}
MAX_AGE_DAYS = 200  # a quarterly number older than this (a quarter plus the bureau's delay and a margin) is shown as old
log = logging.getLogger(__name__)
last_run: dict = {}


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "labor-loader/1.0"})
    with urllib.request.urlopen(req, timeout=40) as r:  # noqa: S310 (fixed https host)
        return r.read(3_000_000).decode("utf-8", "replace")


def plain(page: str) -> str:
    page = re.sub(r"<script.*?</script>|<style.*?</style>", "", page, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page))).replace("\xa0", " ").strip()


def latest_publication(listing: str, title: str) -> tuple[str, int, int] | None:
    """(path, year, quarter) of the newest publication whose title starts with `title`, from the listing's links."""
    best = None
    for path, text in re.findall(r'href="([^"]*publications/\d+/?)"[^>]*>(.*?)</a>', listing, re.S):
        t = plain(text)
        m = re.match(re.escape(title) + r"\s*\((I{1,3}|IV)\s*квартал\s*(\d{4})", t)
        if m and (best is None or (int(m[2]), ROMAN[m[1]]) > (best[1], best[2])):
            best = (path, int(m[2]), ROMAN[m[1]])
    return best


def _num(s: str) -> float:
    return float(s.replace(",", ".").replace(" ", ""))


def published_on(text: str) -> date | None:
    m = re.search(r"Дата опубликования:\s*(\d{2})\.(\d{2})\.(\d{4})", text)
    return date(int(m[3]), int(m[2]), int(m[1])) if m else None


def parse_unemployment(text: str) -> float | None:
    m = re.search(r"Уровень безработицы \(по методологии[^)]*\) составил\s*(\d{1,2}(?:,\d+)?)\s*%", text)
    return _num(m[1]) if m else None


def parse_wage(text: str) -> dict | None:
    mean = re.search(r"среднемесячная номинальная заработная плата.{0,160}?составила\s*(\d+)\s*тенге", text)
    median = re.search(r"Медианное значение заработной платы.{0,120}?составило\s*(\d+)\s*тенге", text)
    grow = re.search(r"за год (выросла|снизилась)\s*(\d+(?:,\d+)?)\s*%", text)
    if not mean:
        return None
    return {"mean": int(mean[1]), "median": int(median[1]) if median else None,
            "growthPct": (1 if not grow or grow[1] == "выросла" else -1) * _num(grow[2]) if grow else None}


def _period(year: int, quarter: int) -> str:
    return f"{'I' * quarter if quarter < 4 else 'IV'} квартал {year}"


def load(db: Session, get: Callable[[str], str] = fetch) -> dict:
    """Loads each number on its own; returns what was stored. Raises only when neither could be read."""
    ref = dict(sysvars.get(db, KEY) or {})
    errors = []
    jobs = (("unemployment", EMPLOYMENT, "Ситуация на рынке труда", lambda t: (v if (v := parse_unemployment(t)) is not None else None)),
            ("wage", WAGES, "Численность и заработная плата работников в Республике Казахстан", parse_wage))
    for name, listing_url, title, parse in jobs:
        try:
            found = latest_publication(get(listing_url), title)
            if not found:
                raise ValueError("публикация не найдена на странице списка")
            path, year, quarter = found
            url = path if path.startswith("http") else SITE + (path if path.startswith("/") else listing_url.removeprefix(SITE) + path)
            text = plain(get(url))
            value = parse(text)
            if value is None:
                raise ValueError("число не найдено в тексте публикации (изменилась страница?)")
            ref[name] = {"value": value, "period": _period(year, quarter), "year": year, "quarter": quarter,
                         "published": (published_on(text) or date.today()).isoformat(), "url": url, "source": "stat.gov.kz"}
        except Exception as e:  # noqa: BLE001 (one source failing keeps the other and the old value)
            errors.append(f"{name}: {e}")
            log.warning("labour stats, %s: %s", name, e)
    last_run.update(at=datetime.now(timezone.utc), ok=not errors, errors=errors)
    if len(errors) == len(jobs):
        raise ValueError("; ".join(errors))
    if ref != (sysvars.get(db, KEY) or {}):
        sysvars.put(db, KEY, ref, None, category="other", title_ru="Рынок труда: безработица и зарплата (stat.gov.kz, загружается само)",
                    note="stat.gov.kz")
        db.commit()
    return ref


def reference(db: Session, today: date) -> list[dict]:
    """Rows for the loss-of-income scenario: label, value, source, date, and whether the number is old."""
    ref = sysvars.get(db, KEY) or {}
    rows = []

    def old(item) -> bool:
        try:
            return (today - date.fromisoformat(item["published"])).days > MAX_AGE_DAYS
        except (KeyError, ValueError):
            return True

    if (u := ref.get("unemployment")):
        rows.append({"label": "Безработица по стране", "value": f"{u['value']:.1f}".replace(".", ",") + " %", "period": u["period"],
                     "source": u["source"], "url": u["url"], "old": old(u),
                     "note": "Доля безработных в рабочей силе. Это не вероятность потерять работу и не срок поиска новой."})
    if (w := ref.get("wage")):
        v = w["value"]
        rows.append({"label": "Средняя зарплата по стране", "value": f"{v['mean']:,}".replace(",", " ") + " ₸", "period": w["period"],
                     "source": w["source"], "url": w["url"], "old": old(w),
                     "note": "Среднемесячная номинальная, один работник; доход людей разный."})
        if v.get("median"):
            rows.append({"label": "Медианная зарплата", "value": f"{v['median']:,}".replace(",", " ") + " ₸", "period": w["period"],
                         "source": w["source"], "url": w["url"], "old": old(w),
                         "note": "Половина работников получает меньше (оценка бюро)."})
    return rows


def main() -> int:
    from app.core.db import SessionLocal

    with SessionLocal() as db:
        print(load(db))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
