"""Official prices of the Bureau of National Statistics (stat.gov.kz): retail prices, tariffs, fuel, rent per m² and
inflation. The site allows free use, including in applications, with a link to the source
(https://stat.gov.kz/ru/description/). No key is needed; data.egov.kz is not used (its API requires a key).

Where it goes:
- system variables `price.*` (versioned): every item of every surveyed city, with source, URL and date of the data;
- `city_prices`: a short list per city for the "Цены и курс" screen, with the change against the same month a year ago;
- `macro_series`: national year-on-year inflation (`cpi`, `cpi_food`, `cpi_nonfood`, `cpi_services`).

Running it again changes nothing until the bureau publishes a new month. Each dataset is loaded on its own: a failure of
one is reported and leaves its previous values in place. Run by hand: `python -m app.services.price_stats`."""
import io
import logging
import re
import zipfile
from collections.abc import Callable
from datetime import date, datetime, timezone
from html import unescape

import defusedxml.ElementTree as ET
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import CityPrice, MacroSeries
from app.services import stat_http, sysvars

SITE = "https://stat.gov.kz"
LISTING = SITE + "/ru/industries/economy/prices/spreadsheets/?year={}&name={}&period=&type="
FILE = SITE + "/api/iblock/element/{}/file/ru/"
CPI_ELEMENT = 14511  # "ИПЦ и его составляющие": one file, updated in place every month
SOURCE = "stat.gov.kz"
RETAIL, HOUSING, INFLATION = 19087, 19521, 19117  # publication ids in the listing's filter
MONTHS = ("январ", "феврал", "март", "апрел", "ма[йя]", "июн", "июл", "август", "сентябр", "октябр", "ноябр", "декабр")
MAX_BYTES = 5_000_000
log = logging.getLogger(__name__)

# (label in the bureau's table, name on the screen, unit)
SCREEN_RETAIL = {
    "1": [("Хлеб пшеничный из муки первого сорта", "Хлеб пшеничный", "кг"), ("Рис шлифованный", "Рис", "кг"),
          ("Крупа гречневая", "Гречка", "кг"), ("Говядина с костями", "Говядина с костями", "кг"), ("Куры", "Куры", "кг"),
          ("Молоко 2,2-2,5%", "Молоко 2,5%", "л"), ("Яйца 1 категория", "Яйца", "10 шт"), ("Картофель", "Картофель", "кг"),
          ("Лук репчатый", "Лук", "кг"), ("Масло подсолнечное", "Масло подсолнечное", "л"), ("Сахар-песок", "Сахар", "кг")],
    "2": [("Бензин АИ-92", "Бензин АИ-92", "л"), ("Бензин АИ-95", "Бензин АИ-95", "л"),
          ("Дизельное топливо летнее", "Дизель летний", "л")],
    "3": [("Проезд городским автобусом", "Проезд в автобусе", "поездка"),
          ("Содержание и обслуживание жилья", "Содержание жилья", "м²"), ("Отопление центральное", "Отопление", "Гкал"),
          ("Холодная вода", "Холодная вода", "м³"), ("Горячая вода", "Горячая вода", "м³"),
          ("Водоотведение", "Водоотведение", "м³"),
          ("Электроэнергия, по тарифу первого уровня (для населения, не использующего", "Электричество, 1 уровень", "100 кВт·ч")],
}
RENT_ITEM, RENT_UNIT = "Аренда жилья", "м² в месяц"


class PriceError(Exception):
    """A message a person can act on: what was being loaded and what is wrong."""


class PriceFetchError(PriceError):
    """The site did not answer (timeout, refused, 5xx): usually passes by itself, unlike a changed page."""


def fetch(url: str) -> bytes:
    try:
        data = stat_http.read(url, "price-loader/1.0", 60, MAX_BYTES)
    except OSError as e:
        raise PriceFetchError(f"не удалось скачать {url}: {e}") from e
    if len(data) > MAX_BYTES:
        raise PriceError(f"файл больше {MAX_BYTES // 1_000_000} МБ: {url}")
    return data


Get = Callable[[str], bytes]


def publications(get: Get, name: int, year: int) -> dict[date, int]:
    """Monthly files of one publication in a year: first day of the month -> element id."""
    page = get(LISTING.format(year, name)).decode("utf-8", "replace")
    out: dict[date, int] = {}
    for element, title in re.findall(r'href="/api/iblock/element/(\d+)/file/ru/"[^>]*>(.*?)</a>', page, re.S):
        period = re.search(r"\(([^)]*?)\s*(\d{4})", unescape(re.sub(r"<[^>]+>|\s+", " ", title)))
        if not period:
            continue  # the second link of the same file shows its size
        word = period[1].strip().lower().replace("c", "с")  # a latin "c" occurs in the bureau's titles
        month = next((i for i, m in enumerate(MONTHS, 1) if re.match(m, word)), None)
        if month:
            out.setdefault(date(int(period[2]), month, 1), int(element))
    return out


def latest(get: Get, name: int, today: date) -> tuple[date, int]:
    for year in (today.year, today.year - 1):
        if found := publications(get, name, year):
            month = max(found)
            return month, found[month]
    raise PriceError(f"в списке публикаций {LISTING.format(today.year, name)} нет файлов (изменилась страница?)")


def sheets(data: bytes) -> dict[str, list[dict[str, str]]]:
    """xlsx -> {sheet name: rows}, a row being {column letters: text}. Only what these tables need, no extra dependency."""
    ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    rid = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        if sum(i.file_size for i in z.infolist()) > 10 * MAX_BYTES:
            raise PriceError("распакованный xlsx слишком большой")
        strings = []
        if "xl/sharedStrings.xml" in z.namelist():
            strings = ["".join(t.text or "" for t in si.iter(ns + "t")) for si in ET.fromstring(z.read("xl/sharedStrings.xml"))]
        targets = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
        out = {}
        for sheet in ET.fromstring(z.read("xl/workbook.xml")).iter(ns + "sheet"):
            path = "xl/" + targets[sheet.get(rid)].lstrip("/").removeprefix("xl/")
            rows = []
            for row in ET.fromstring(z.read(path)).iter(ns + "row"):
                cells = {}
                for c in row.iter(ns + "c"):
                    v = c.findtext(ns + "v")
                    if v is not None:
                        text = strings[int(v)] if c.get("t") == "s" else v
                        cells[c.get("r").rstrip("0123456789")] = text.strip()
                if cells:
                    rows.append(cells)
            out[sheet.get("name").strip()] = rows
        return out
    except (zipfile.BadZipFile, KeyError, IndexError, ValueError, ET.ParseError) as e:
        raise PriceError(f"файл не разбирается как xlsx: {e}") from e


def number(text: str | None) -> float | None:
    """`4394,991)` is 4394,99 with the footnote 1); "...", "-", "х" are missing values."""
    text = re.sub(r"\s*\d\)$", "", (text or "").strip()).replace(",", ".").replace("\xa0", "")
    return round(float(text), 2) if re.fullmatch(r"\d+(\.\d+)?", text) else None


def retail_table(rows: list[dict]) -> dict[str, dict[str, float]]:
    """{item: {city or "Республика Казахстан": price}}"""
    head = next((i for i, r in enumerate(rows) if "Республика Казахстан" in r.values() and "Астана" in r.values()), None)
    if head is None:
        raise PriceError("в таблице нет строки с названиями городов")
    cities = {col: name for col, name in rows[head].items() if col != "A"}
    out = {}
    for r in rows[head + 1:]:
        values = {city: v for col, city in cities.items() if (v := number(r.get(col))) is not None}
        if r.get("A") and values:
            out[r["A"]] = values
    return out


def rent_table(rows: list[dict]) -> dict[str, float]:
    col = next((c for r in rows for c, v in r.items() if v.startswith("Арендная плата")), None)
    if col is None:
        raise PriceError("в таблице рынка жилья нет столбца «Арендная плата»")
    return {r["A"]: v for r in rows if r.get("A") and (v := number(r.get(col))) is not None}


def read_retail(data: bytes) -> dict[str, dict]:
    book = sheets(data)
    if missing := [s for s in SCREEN_RETAIL if s not in book]:
        raise PriceError(f"в файле розничных цен нет листов {', '.join(missing)}")
    return {s: retail_table(book[s]) for s in SCREEN_RETAIL}


def read_rent(data: bytes) -> dict[str, float]:
    book = sheets(data)
    if "2" not in book:
        raise PriceError("в файле рынка жилья нет листа 2 со средними ценами")
    return rent_table(book["2"])


def _find(table: dict, label: str) -> dict[str, float]:
    return next((v for name, v in table.items() if name.startswith(label)), {})


def _screen(db: Session, as_of: date, rows: dict[tuple[str, str], tuple[str, float, float | None]], items: set[str]) -> None:
    """Replaces the official rows of these items with `rows` {(city, item): (unit, price, change or None)}."""
    db.execute(delete(CityPrice).where(CityPrice.source == "demo-seed"))  # never show invented and official prices together
    have = {(r.city, r.item): r for r in db.scalars(select(CityPrice).where(CityPrice.source == SOURCE)) if r.item in items}
    for (city, item), (unit, price, change) in rows.items():
        row = have.pop((city, item), None)
        if row is None:
            row = CityPrice(city=city, item=item, source=SOURCE)
            db.add(row)
        row.unit, row.price, row.change, row.no_change, row.as_of = unit, price, change or 0.0, change is None, as_of
    for row in have.values():
        db.delete(row)


def _register(db: Session, key: str, title: str, unit: str, value: dict) -> None:
    if sysvars.get(db, key) != value:
        sysvars.put(db, key, value, None, category="price", title_ru=title, unit=unit, note=f"{SOURCE}, {value['asOf']}")


def _meta(as_of: date, element: int) -> dict:
    return {"source": "Бюро национальной статистики РК, stat.gov.kz", "url": FILE.format(element),
            "asOf": as_of.isoformat(), "element": element}


def load_retail(db: Session, get: Get, today: date) -> str:
    month, element = latest(get, RETAIL, today)
    if (sysvars.get(db, "price.services") or {}).get("element") == element:
        return f"без изменений ({month:%m.%Y})"
    now = read_retail(get(FILE.format(element)))
    year_ago = month.replace(year=month.year - 1)
    before_id = publications(get, RETAIL, year_ago.year).get(year_ago)
    if before_id is None:
        raise PriceError(f"нет файла розничных цен за {year_ago:%m.%Y}: не с чем посчитать изменение за год")
    before = read_retail(get(FILE.format(before_id)))
    screen = {}
    for sheet, wanted in SCREEN_RETAIL.items():
        for label, item, unit in wanted:
            old = _find(before[sheet], label)
            found = _find(now[sheet], label)
            if not found:
                log.warning("price stats: no row %r in sheet %s", label, sheet)
            for city, price in found.items():
                # the bureau sometimes redefines a position: then there is nothing to compare with
                screen[city, item] = (unit, price, round(price / old[city] - 1, 4) if old.get(city) else None)
    if not screen:
        raise PriceError("в файле розничных цен не найдено ни одной ожидаемой позиции")
    _screen(db, month, screen, {item for wanted in SCREEN_RETAIL.values() for _, item, _ in wanted})
    for sheet, key, title in (("1", "price.food", "Розничные цены на продукты"),
                              ("2", "price.goods", "Розничные цены на непродовольственные товары и топливо"),
                              ("3", "price.services", "Тарифы ЖКУ и платные услуги")):
        _register(db, key, title, "тенге", _meta(month, element) | {"items": now[sheet]})
    return f"обновлено за {month:%m.%Y}"


def load_rent(db: Session, get: Get, today: date) -> str:
    month, element = latest(get, HOUSING, today)
    if (sysvars.get(db, "price.rent") or {}).get("element") == element:
        return f"без изменений ({month:%m.%Y})"
    now = read_rent(get(FILE.format(element)))
    year_ago = month.replace(year=month.year - 1)
    before_id = publications(get, HOUSING, year_ago.year).get(year_ago)
    if before_id is None:
        raise PriceError(f"нет файла рынка жилья за {year_ago:%m.%Y}: не с чем посчитать изменение за год")
    before = read_rent(get(FILE.format(before_id)))
    screen = {(c, RENT_ITEM): (RENT_UNIT, v, round(v / before[c] - 1, 4) if before.get(c) else None) for c, v in now.items()}
    _screen(db, month, screen, {RENT_ITEM})
    _register(db, "price.rent", "Аренда благоустроенного жилья", "тенге за м² в месяц", _meta(month, element) | {"cities": now})
    return f"обновлено за {month:%m.%Y}"


def regional_cpi(rows: list[dict]) -> dict[str, dict[str, float]]:
    """Sheet "2" of the inflation publication: sections of regions; column D = to the same month of the previous year."""
    out: dict[str, dict[str, float]] = {}
    section = None
    for r in rows:
        name = r.get("A", "")
        if name.endswith("овары и услуги") or name in ("Продовольственные товары", "Непродовольственные товары", "Платные услуги"):
            section = "Товары и услуги" if name.endswith("овары и услуги") else name  # the "T" in the file is latin
        elif section and (v := number(r.get("D"))) is not None:
            out.setdefault(section, {})[name] = round(v - 100, 1)
    return out


def national_cpi(rows: list[dict]) -> dict[date, dict[str, float]]:
    """"ИПЦ и его составляющие": year rows, then months; columns J..M = to the same month of the previous year."""
    out: dict[date, dict[str, float]] = {}
    year = None
    for r in rows:
        name = r.get("A", "").lower()
        if re.fullmatch(r"20\d\d", name):
            year = int(name)
            continue
        month = next((i for i, m in enumerate(MONTHS, 1) if re.match(m, name)), None)
        if year and month:
            values = {code: round(v - 100, 1) for code, col in
                      (("cpi", "J"), ("cpi_food", "K"), ("cpi_nonfood", "L"), ("cpi_services", "M"))
                      if (v := number(r.get(col))) is not None}
            if values:
                out[date(year, month, 1)] = values
    return out


def load_inflation(db: Session, get: Get, today: date) -> str:
    book = sheets(get(FILE.format(CPI_ELEMENT)))
    series = national_cpi(book.get("ИПЦ", []))
    if not series:
        raise PriceError("в файле ИПЦ нет помесячных значений (изменилась таблица?)")
    codes = ("cpi", "cpi_food", "cpi_nonfood", "cpi_services")
    # the bureau does not give housing, transport and health in this file: without demo points they fall back to `cpi`
    db.execute(delete(MacroSeries).where(MacroSeries.source == "demo-seed",
                                         MacroSeries.code.in_(codes + ("cpi_housing", "cpi_transport", "cpi_health"))))
    have = {(r.code, r.as_of): r for r in db.scalars(select(MacroSeries).where(MacroSeries.code.in_(codes)))}
    changed = 0
    for month, values in series.items():
        for code, value in values.items():
            row = have.get((code, month))
            if row is None:
                db.add(MacroSeries(code=code, as_of=month, value=value, source=SOURCE))
                changed += 1
            elif row.value != value or row.source != SOURCE:
                row.value, row.source = value, SOURCE
                changed += 1
    month, element = latest(get, INFLATION, today)
    if (sysvars.get(db, "price.inflation") or {}).get("element") != element:
        regions = regional_cpi(sheets(get(FILE.format(element))).get("2", []))
        if not regions:
            raise PriceError("в публикации ИПЦ нет таблицы по регионам")
        _register(db, "price.inflation", "Инфляция по регионам, год к году", "%", _meta(month, element) | {"regions": regions})
        changed += 1
    last = max(series)
    return f"обновлено, страна до {last:%m.%Y}" if changed else f"без изменений (страна до {last:%m.%Y})"


DATASETS = {"розничные цены и тарифы": load_retail, "аренда": load_rent, "инфляция": load_inflation}


last_run: dict = {}  # the latest run of this process, for the admin's health page


def refresh(db: Session, get: Get = fetch, today: date | None = None) -> dict[str, tuple[bool, str]]:
    """{dataset: (ok, message)}. Every dataset commits or rolls back by itself."""
    out = {}
    for name, load in DATASETS.items():
        try:
            out[name] = (True, load(db, get, today or date.today()))
            db.commit()
        except PriceError as e:
            db.rollback()
            out[name] = (False, str(e))
            # a silent site is expected now and then (the loop tries again, main.py raises the alarm if it lasts); a changed page is ours to fix
            log.log(logging.WARNING if isinstance(e, PriceFetchError) else logging.ERROR, "price stats, %s: %s", name, e)
        except Exception as e:  # noqa: BLE001 (one broken dataset must not stop the others)
            db.rollback()
            out[name] = (False, f"неожиданная ошибка: {e!r}")
            log.exception("price stats, %s", name)
    last_run.update(at=datetime.now(timezone.utc), results=out)
    return out


def main() -> int:
    from app.core.db import Base, SessionLocal, engine

    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        result = refresh(db)
    for name, (ok, message) in result.items():
        print(f"{'OK  ' if ok else 'FAIL'} {name}: {message}")
    return 0 if all(ok for ok, _ in result.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
