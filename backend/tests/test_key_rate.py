"""Base rate of the National Bank (services/key_rate.py): the page is parsed, stored, shown with its date."""
from datetime import date

from app.core.db import SessionLocal
from app.models import MacroSeries, SystemVariable, SystemVariableVersion
from app.services import key_rate, macro as macro_svc

ROW = '<tr><td>{d}</td><td>{r}</td><td>{c}</td><td>&nbsp;</td></tr>'
PAGE = "<table><tr><th>Дата</th><th>Размер</th><th>Коридор</th></tr>" + "".join(
    ROW.format(d=d, r=r, c=c) for d, r, c in (("26.01.2026", "18,00", "17,00 - 19,00"), ("08.06.2026", "17,00", "16,00 - 18,00"),
                                                ("27.10.2026", "15,75", "14,75-16,75"), ("22.01.2027*", "&nbsp;", "&nbsp;"))) + "</table>"
INDEX = '<a href="/ru/news/x/rubrics/2683">2027</a><a href="/ru/news/x/rubrics/2365">2026</a><a href="/ru/news/x/rubrics/2237">2025</a>'
TODAY = date(2026, 12, 19)


def _get(url):
    if url == key_rate.INDEX_URL:
        return INDEX
    return PAGE if url.endswith("2365") or url.endswith("2237") else ""


def _clean(db):
    db.query(MacroSeries).filter(MacroSeries.code == "rate").delete()
    ids = [v.id for v in db.query(SystemVariable).filter(SystemVariable.key.like("rate.%"))]
    db.query(SystemVariableVersion).filter(SystemVariableVersion.variable_id.in_(ids)).delete()
    db.query(SystemVariable).filter(SystemVariable.key.like("rate.%")).delete()
    db.commit()


def test_parse_skips_announced_dates_and_header():
    got = key_rate.parse_decisions(PAGE)
    assert [(d.on, d.rate, d.low, d.high) for d in got] == [
        (date(2026, 1, 26), 18.0, 17.0, 19.0), (date(2026, 6, 8), 17.0, 16.0, 18.0), (date(2026, 10, 27), 15.75, 14.75, 16.75)]


def test_year_pages_are_this_and_previous_year():
    assert key_rate.year_pages(INDEX, TODAY) == [key_rate.BASE + "/ru/news/x/rubrics/2237", key_rate.BASE + "/ru/news/x/rubrics/2365"]


def test_refresh_stores_decisions_and_monthly_series(client):
    with SessionLocal() as db:
        _clean(db)
        d = key_rate.refresh(db, _get, TODAY)
        assert (d.on, d.rate) == (date(2026, 10, 27), 15.75)
        cur = key_rate.current(db, TODAY)
        assert cur["value"] == 15.75 and cur["source"] == "nbk" and not cur["stale"] and cur["low"] == 14.75
        series = {r.as_of: r.value for r in db.query(MacroSeries).filter(MacroSeries.code == "rate")}
        assert series[date(2026, 12, 1)] == 15.75 and series[date(2026, 9, 1)] == 17.0 and series[date(2026, 6, 1)] == 17.0
        key_rate.refresh(db, _get, TODAY)  # a second run changes nothing
        assert db.query(SystemVariable).filter(SystemVariable.key == "rate.decisions").one().version == 1


def test_old_check_marks_stale_and_manual_wins_when_newer(client):
    with SessionLocal() as db:
        _clean(db)
        key_rate.refresh(db, _get, date(2026, 11, 1))
        assert key_rate.current(db, TODAY)["stale"]
        from app.services import sysvars

        sysvars.put(db, "rate.manual", {"value": 15.0, "asOf": "2026-12-07"}, None, category="rate")
        db.commit()
        cur = key_rate.current(db, TODAY)
        assert cur["value"] == 15.0 and cur["source"] == "manual"
        sysvars.put(db, "rate.manual", {"value": 14.0, "asOf": "2026-09-01"}, None, category="rate")  # older than the loaded one
        db.commit()
        assert key_rate.current(db, TODAY)["value"] == 15.75


def test_nothing_known_gives_none(client):
    with SessionLocal() as db:
        _clean(db)
        assert key_rate.current(db, TODAY) is None


def test_overview_says_decision_date(client, auth):
    with SessionLocal() as db:
        _clean(db)
        key_rate.refresh(db, _get, date(2026, 10, 20))
    items = {i["code"]: i for i in client.get("/api/v1/macro/overview", headers=auth).json()}
    # the app's "today" in tests is 2026-10-20: the decision of 27 October is not yet in force
    assert "решение от 08.06.2026" in items["rate"]["change"] and items["rate"]["value"] == "17,00%"
