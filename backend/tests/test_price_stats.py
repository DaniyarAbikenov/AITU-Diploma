"""stat.gov.kz loader on synthetic workbooks (no network, no real figures), in its own database."""
import io
import zipfile
from datetime import date
from xml.sax.saxutils import escape

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.core.db import Base
from app.models import CityPrice, MacroSeries, SystemVariable, SystemVariableVersion
from app.services import macro, sysvars
from app.services import price_stats as ps


def xlsx(book: dict[str, list[list]]) -> bytes:
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    buf = io.BytesIO()
    strings: list[str] = []
    with zipfile.ZipFile(buf, "w") as z:
        for n, rows in enumerate(book.values(), 1):
            xml = ""
            for i, row in enumerate(rows, 1):
                cells = ""
                for j, value in enumerate(row):
                    if value is not None:
                        strings.append(str(value))
                        cells += f'<c r="{chr(65 + j)}{i}" t="s"><v>{len(strings) - 1}</v></c>'
                xml += f'<row r="{i}">{cells}</row>'
            z.writestr(f"xl/worksheets/sheet{n}.xml", f'<worksheet xmlns="{main}"><sheetData>{xml}</sheetData></worksheet>')
        sheets = "".join(f'<sheet name="{escape(s)}" sheetId="{n}" r:id="r{n}"/>' for n, s in enumerate(book, 1))
        z.writestr("xl/workbook.xml", f'<workbook xmlns="{main}" xmlns:r="{rel}"><sheets>{sheets}</sheets></workbook>')
        rels = "".join(f'<Relationship Id="r{n}" Target="worksheets/sheet{n}.xml"/>' for n in range(1, len(book) + 1))
        z.writestr("xl/_rels/workbook.xml.rels", f"<Relationships>{rels}</Relationships>")
        z.writestr("xl/sharedStrings.xml",
                   f'<sst xmlns="{main}">' + "".join(f"<si><t>{escape(s)}</t></si>" for s in strings) + "</sst>")
    return buf.getvalue()


HEAD = [None, "Республика Казахстан", "Астана", "Алматы"]


def retail(bread, water, milk_label):
    return xlsx({"1": [HEAD, ["Хлеб пшеничный из муки первого сорта", 1, bread, "..."], [milk_label, 1, 50, 50]],
                 "2": [HEAD, ["Бензин АИ-92, литр", 1, 20, 30]],
                 "3": [HEAD, ["Холодная вода, за 1 куб. метр", 1, water, "99,501)"]]})


def housing(rent):
    return xlsx({"2": [[None, "Продажа", "Перепродажа", "Арендная плата за жилье"], ["Астана", 1, 2, rent]]})


CPI = xlsx({"ИПЦ": [["2026"] , ["Октябрь"] + [None] * 8 + [109, 107, 110, 111]]})
REGIONS = xlsx({"2": [["Tовары и услуги"], ["город Алматы", 100, 101, 108]]})
TITLES = {ps.RETAIL: {2026: {11: "октябрь 2026 года"}, 2025: {12: "октябрь 2025г."}},
          ps.HOUSING: {2026: {21: "cентябрь 2026г."}, 2025: {22: "сентябрь 2025г."}},  # latin "c", as on the site
          ps.INFLATION: {2026: {31: "октябрь 2026 года "}}}
FILES = {11: retail(110, 10, "Молоко 2,2-2,5% жирности, литр"), 12: retail(100, 8, "Молоко пастеризованное"),
         21: housing(220), 22: housing(200), 31: REGIONS, ps.CPI_ELEMENT: CPI}


def site(files=FILES):
    def get(url: str) -> bytes:
        for name, years in TITLES.items():
            for year, items in years.items():
                if url == ps.LISTING.format(year, name):
                    return "".join(f'<a href="/api/iblock/element/{i}/file/ru/">Цены ({t})</a>'
                                   f'<a href="/api/iblock/element/{i}/file/ru/">1 Кб, xlsx</a>'
                                   for i, t in items.items()).encode()
        for element, data in files.items():
            if url == ps.FILE.format(element):
                return data
        raise ps.PriceError(f"не удалось скачать {url}: 404")
    return get


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        s.add(CityPrice(city="Алматы", item="Выдуманное", unit="кг", price=1, change=0, as_of=date(2026, 1, 1)))
        s.add(MacroSeries(code="cpi_housing", as_of=date(2026, 1, 1), value=13))
        s.commit()
        yield s


def counts(db):
    return [db.scalar(select(func.count()).select_from(m)) for m in (CityPrice, MacroSeries, SystemVariable, SystemVariableVersion)]


def test_loads_replaces_demo_and_is_idempotent(db):
    first = ps.refresh(db, site(), date(2026, 12, 7))
    assert all(ok for ok, _ in first.values()), first
    astana = {r["item"]: r for r in macro.city_prices(db, "Астана")}
    assert astana["Хлеб пшеничный"] | {} == {"item": "Хлеб пшеничный", "unit": "кг", "price": 110, "change": 0.1,
                                             "asOf": "2026-10-01", "source": "stat.gov.kz"}
    assert astana["Аренда жилья"]["change"] == 0.1 and astana["Аренда жилья"]["asOf"] == "2026-09-01"
    assert astana["Молоко 2,5%"]["change"] is None  # redefined position: a price, no invented change
    almaty = {r["item"]: r for r in macro.city_prices(db, "Алматы")}
    assert "Выдуманное" not in almaty and "Хлеб пшеничный" not in almaty  # demo gone; "..." is not a price
    assert almaty["Холодная вода"]["price"] == 99.5  # the footnote mark is not part of the number
    assert sysvars.get(db, "price.rent")["cities"] == {"Астана": 220}
    assert sysvars.get(db, "price.inflation")["regions"]["Товары и услуги"] == {"город Алматы": 8}
    assert {r.code: r.value for r in db.scalars(select(MacroSeries))} == {"cpi": 9, "cpi_food": 7, "cpi_nonfood": 10, "cpi_services": 11}

    before = counts(db)
    second = ps.refresh(db, site(), date(2026, 12, 8))
    assert all(ok and "без изменений" in text for ok, text in second.values()), second
    assert counts(db) == before


def test_one_broken_dataset_does_not_stop_the_others(db):
    result = ps.refresh(db, site(FILES | {21: b"<html>503</html>"}), date(2026, 12, 7))
    assert not result["аренда"][0] and "xlsx" in result["аренда"][1]
    assert result["розничные цены и тарифы"][0] and result["инфляция"][0]
    assert sysvars.get(db, "price.rent") is None
