"""Macro indicators, personal inflation and city prices, built from macro_series / city_prices tables."""
import re
from datetime import date

import defusedxml.ElementTree as ET
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Category, CityPrice, MacroSeries
from app.services import key_rate
from app.services.ledger import Context


def _series(db: Session, code: str, limit: int = 12) -> list[float]:
    rows = db.scalars(select(MacroSeries).where(MacroSeries.code == code).order_by(MacroSeries.as_of.desc()).limit(limit)).all()
    return [r.value for r in reversed(rows)]


def _ru(x: float, digits: int = 1) -> str:
    return f"{x:.{digits}f}".replace(".", ",")


def _sign(x: float, digits: int = 1) -> str:
    return ("+" if x > 0 else "−" if x < 0 else "") + _ru(abs(x), digits)


def _trend(delta: float, eps: float = 1e-9) -> str:
    return "up" if delta > eps else "down" if delta < -eps else "flat"


def overview(db: Session, ctx: Context) -> list[dict]:
    out = []
    total_exp = sum(ctx.var_by_category.values()) or 1.0
    food_share = round(ctx.var_by_category.get("food", 0.0) / total_exp * 100)

    def get(code):
        return _series(db, code)

    usd, brent, cpi, rate, food = get("usdkzt"), get("brent"), get("cpi"), get("rate"), get("cpi_food")
    if usd:
        pct = (usd[-1] / usd[-2] - 1) * 100 if len(usd) > 1 else 0.0
        out.append({"code": "usdkzt", "name": "USD/KZT", "value": f"{_ru(usd[-1])} ₸", "change": f"{_sign(pct)}% за месяц",
                    "trend": _trend(pct), "series": usd,
                    "why": "Техника, лекарства и часть продуктов импортные: при росте доллара ваши покупки дорожают через 1–3 месяца."})
    if brent:
        pct = (brent[-1] / brent[-2] - 1) * 100 if len(brent) > 1 else 0.0
        out.append({"code": "brent", "name": "Нефть Brent", "value": f"${_ru(brent[-1])}", "change": f"{_sign(pct)}% за месяц",
                    "trend": _trend(pct), "series": brent,
                    "why": "Нефть — главный экспорт Казахстана. Её цена влияет на курс тенге и бюджет страны."})
    if cpi:
        d = cpi[-1] - cpi[-2] if len(cpi) > 1 else 0.0
        out.append({"code": "cpi", "name": "Инфляция, год к году", "value": f"{_ru(cpi[-1])}%", "change": f"{_sign(d)} п.п.",
                    "trend": _trend(d), "series": cpi,
                    "why": "Средний рост цен по стране. Ваша личная инфляция отличается: смотрите блок ниже."})
    now = key_rate.current(db, ctx.as_of)
    if rate or now:
        d = rate[-1] - rate[-2] if len(rate) > 1 else 0.0
        value = now["value"] if now else rate[-1]
        change = "без изменений" if d == 0 else f"{_sign(d, 2)} п.п."
        if now:  # the decision itself and its date, never a figure without them
            when = date.fromisoformat(now["asOf"]).strftime("%d.%m.%Y")
            change = f"решение от {when}" + (", введено вручную" if now["source"] == "manual" else ", данные могли устареть" if now["stale"] else "")
        why = "От неё зависят ставки по депозитам и новым кредитам. Сравните доходность депозита с инфляцией."
        if cpi:
            gap = key_rate.real_rate(value, cpi[-1])
            why += f" Сейчас ставка {'выше' if gap > 0 else 'ниже'} инфляции на {_ru(abs(gap))} п.п."
        out.append({"code": "rate", "name": "Базовая ставка НБРК", "value": f"{_ru(value, 2)}%", "change": change,
                    "trend": _trend(d), "series": rate or [value], "why": why})
    if food:
        d = food[-1] - food[-2] if len(food) > 1 else 0.0
        share = f" (у вас {food_share}% трат)" if food_share else ""
        out.append({"code": "food", "name": "Продукты, год к году", "value": f"{_ru(food[-1])}%", "change": f"{_sign(d)} п.п.",
                    "trend": _trend(d), "series": food,
                    "why": f"Рост цен на продукты{share} заметнее всего для бюджета, если эта категория крупная."})
    return out


# money that leaves an account without buying anything priced: it is not part of what inflation is measured on
_NOT_CONSUMPTION = {"credit", "savings", "transfers", "income"}


def personal_inflation(db: Session, ctx: Context, model_version: str) -> dict:
    """Weights = shares of the user's consumption spending over the last 90 days (without transfers, savings and loan
    payments); inflation per category group from the price series. `coverage` says which part of that spending has a
    price group; the rest (unsorted, or a category without a series) is left out and `uncategorized` of it can be
    sorted by the person. Without spending there is no personal figure: the national one is never shown in its place."""
    from datetime import timedelta

    start = ctx.as_of - timedelta(days=90)
    cats = {c.id: c for c in db.scalars(select(Category))}
    spend: dict[str, float] = {}
    left_out = uncategorized = 0.0
    for t in ctx.txs:
        if not start <= t.on <= ctx.as_of or t.category in _NOT_CONSUMPTION or (t.kind or "").startswith("transfer"):
            continue
        amount = t.spent  # a refund takes its part back
        c = cats.get(t.category)
        if c and c.cpi_group:
            spend[t.category] = spend.get(t.category, 0.0) + amount
        else:
            left_out += amount
            if t.category in (None, "other"):
                uncategorized += amount
    spend = {cid: amount for cid, amount in spend.items() if amount > 0}
    total = sum(spend.values())
    official = (_series(db, "cpi", 1) or [ctx.cpi_now])[-1]
    contributions, personal = [], 0.0
    for cid, amount in spend.items():
        rate = (_series(db, cats[cid].cpi_group, 1) or [official])[-1]
        share = amount / total
        personal += share * rate
        contributions.append({"category": ctx.cat_names.get(cid, cats[cid].name), "categoryId": cid,
                              "share": round(share, 4), "rate": round(rate, 1), "pp": round(share * rate, 1)})
    contributions.sort(key=lambda c: -c["pp"])
    known = total + max(left_out, 0.0)
    return {"as_of": ctx.as_of.isoformat(), "model_version": model_version,
            "personal": round(personal / 100, 4) if total else None, "official": round(official / 100, 4),
            "coverage": round(total / known, 4) if total else 0.0,
            "uncategorizedMinor": max(round(uncategorized * 100), 0), "contributions": contributions}


def _city_key(name: str) -> str:
    """Loose form of a city name: no case, ё=е, no spaces/hyphens, so "Усть Каменогорск" finds "Усть-Каменогорск"."""
    return re.sub(r"[\s\-'’`]+", "", name.casefold().replace("ё", "е"))


def city_prices(db: Session, city: str) -> list[dict]:
    """Prices of the city. A city with no price data (most of them, and every city in production) gives an empty
    list, never another city's prices under its name: the client shows "no prices for your city yet"."""
    key = _city_key(city)
    rows = [r for r in db.scalars(select(CityPrice)).all() if _city_key(r.city) == key]
    return [{"item": r.item, "unit": r.unit, "price": round(r.price, 2), "change": None if r.no_change else r.change,
             "asOf": r.as_of.isoformat(), "source": r.source} for r in rows]


def parse_nbk_rates(xml_text: str) -> tuple[date, dict[str, float]]:
    """Parse https://nationalbank.kz/rss/rates_all.xml: <item><title>USD</title><pubDate>20.10.2026</pubDate>
    <description>452.59</description><quant>1</quant>... Returns (publication date, tenge per 1 unit of currency).
    The archive feed (get_rates.cfm?fdate=..) has no pubDate in items, its date is in <rates><date>."""
    root = ET.fromstring(xml_text)
    rates: dict[str, float] = {}
    published: date | None = None
    if day := (root.findtext("date") or "").strip():
        d, m, y = day.split(".")
        published = date(int(y), int(m), int(d))
    for item in root.iter("item"):
        code = (item.findtext("title") or "").strip()
        raw = (item.findtext("description") or "").strip().replace(",", ".")
        quant = float((item.findtext("quant") or "1").strip() or 1)
        if not code or not re.fullmatch(r"\d+(\.\d+)?", raw):
            continue
        rates[code] = float(raw) / quant
        if published is None:
            d, m, y = (item.findtext("pubDate") or "").strip().split(".")
            published = date(int(y), int(m), int(d))
    if published is None:
        raise ValueError("no rates found in feed")
    return published, rates
