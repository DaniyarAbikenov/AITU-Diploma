"""Labour-market reference numbers of stat.gov.kz (services/labor_stats.py): parsed from the bureau's pages, shown beside
the loss-of-work scenario with period and source, never fed into a calculation."""
from datetime import date

from app.core.db import SessionLocal
from app.models import SystemVariable, SystemVariableVersion
from app.services import labor_stats as ls

EMPL_LIST = ('<a href="publications/355074/">Ситуация на рынке труда (III квартал 2026г.)</a>'
             '<a href="publications/511756/">Ситуация на рынке труда (II квартал 2026г.)</a>'
             '<a href="publications/346496/">Ситуация на рынке труда (I квартал 2026г.)</a>')
EMPL = ("<div>Ситуация на рынке труда (III квартал 2026г.) Дата опубликования: 12.11.2026 Уровень безработицы "
        "(по методологии Международной организации труда) составил 4,5%. Безработное лицо – физическое лицо.</div>")
WAGE_LIST = ('<a href="publications/514625/">Численность и заработная плата работников в Республике Казахстан (II квартал 2026г.)</a>'
             '<a href="publications/522881/">Численность и заработная плата работников в Республике Казахстан (III квартал 2026г.)</a>')
WAGE = ("<div>Дата опубликования: 09.12.2026 В III квартале 2026г. среднемесячная номинальная заработная плата одного работника "
        "в Республике Казахстан за год выросла 8% и составила 463834 тенге. Медианное значение заработной платы в Республике "
        "Казахстан по оценке за III квартал 2026г. составило 332259 тенге.</div>")
TODAY = date(2026, 12, 19)


def _get(url):
    if url == ls.EMPLOYMENT:
        return EMPL_LIST
    if url == ls.WAGES:
        return WAGE_LIST
    return EMPL if "355074" in url else WAGE if "522881" in url else ""


def _clean(db):
    ids = [v.id for v in db.query(SystemVariable).filter(SystemVariable.key == ls.KEY)]
    db.query(SystemVariableVersion).filter(SystemVariableVersion.variable_id.in_(ids)).delete()
    db.query(SystemVariable).filter(SystemVariable.key == ls.KEY).delete()
    db.commit()


def test_latest_publication_is_the_newest_quarter():
    assert ls.latest_publication(EMPL_LIST, "Ситуация на рынке труда") == ("publications/355074/", 2026, 3)


def test_parsers():
    assert ls.parse_unemployment(ls.plain(EMPL)) == 4.5
    assert ls.parse_wage(ls.plain(WAGE)) == {"mean": 463834, "median": 332259, "growthPct": 8.0}
    assert ls.published_on(ls.plain(WAGE)) == date(2026, 12, 9)
    assert ls.parse_unemployment("нет числа") is None


def test_load_stores_with_period_and_link_and_shows_notes(client):
    with SessionLocal() as db:
        _clean(db)
        ls.load(db, _get)
        rows = ls.reference(db, TODAY)
        assert [r["label"] for r in rows] == ["Безработица по стране", "Средняя зарплата по стране", "Медианная зарплата"]
        assert rows[0]["value"] == "4,5 %" and rows[0]["period"] == "III квартал 2026" and not rows[0]["old"]
        assert rows[1]["value"] == "463 834 ₸" and rows[1]["url"].startswith("https://stat.gov.kz/")
        assert "не вероятность" in rows[0]["note"]
        assert ls.reference(db, date(2027, 9, 1))[0]["old"]  # a quarterly number far past its quarter is marked old


def test_one_source_failing_keeps_the_other(client):
    def half(url):
        if url == ls.WAGES:
            raise OSError("down")
        return _get(url)

    with SessionLocal() as db:
        _clean(db)
        ls.load(db, half)
        assert [r["label"] for r in ls.reference(db, TODAY)] == ["Безработица по стране"]


def test_preset_of_job_loss_carries_the_reference(client, auth):
    with SessionLocal() as db:
        _clean(db)
        ls.load(db, _get)
    presets = {p["id"]: p for p in client.get("/api/v1/scenarios/presets", headers=auth).json()}
    assert presets["job3"]["reference"][0]["label"] == "Безработица по стране" and presets["fx20"]["reference"] == []
