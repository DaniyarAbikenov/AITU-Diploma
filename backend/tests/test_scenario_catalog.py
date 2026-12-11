"""The catalogue of 500 scenarios: the file, its schema, the idempotent loader, the API and the calculation from typed values."""
import copy
import json
import re
from pathlib import Path

import pytest

from app.scenario_catalog import build, loader
from app.scenario_catalog.schema import validate_file
from tests.conftest import API

DATA = json.loads(loader.PATH.read_text(encoding="utf-8"))
RECS = DATA["scenarios"]


def by_no(n):
    return next(r for r in RECS if r["no"] == n)


# ---- the file

def test_the_file_holds_the_whole_source_list():
    assert len(RECS) == 500 and [r["no"] for r in RECS] == list(range(1, 501))
    assert len(DATA["categories"]) == 28
    kinds = {k: sum(r["kind"] == k for r in RECS) for k in ("opportunity", "shock", "decision", "macro")}
    assert kinds == {"opportunity": 292, "shock": 64, "decision": 130, "macro": 14}
    assert sum(r["needs_specialist"] for r in RECS) == 50  # the asterisks of the source
    assert all(r["title_ru"] and not r["title_ru"].endswith("*") for r in RECS)


def test_catalog_json_is_what_the_build_makes_from_the_source(tmp_path):
    out = tmp_path / "c.json"
    build.build(out=out)
    assert json.loads(out.read_text(encoding="utf-8")) == DATA, "run `python -m app.scenario_catalog build` and commit"


def test_every_source_row_is_kept_as_written():
    src = Path(build.SOURCE).read_text(encoding="utf-8")
    rows = {int(m.group(1)): m.groups() for m in re.finditer(r"^(\d+)\t([^\t\n]*)\t([^\t\n]*)\t([^\t\n]*)\t([^\t\n]*)\t([^\t\n]*)$", src, re.M)}
    assert len(rows) == 500
    for r in RECS:
        _, title, kind, cond, impact, prev = rows[r["no"]]
        assert r["title_ru"] == title.rstrip("*").strip() and r["needs_specialist"] == title.endswith("*")
        assert r["kind"] == kind.lower() and r["conditions_ru"] == cond and r["impact_ru"] == impact and r["prevalence_ru"] == prev


def test_profile_conditions_follow_the_source():
    assert by_no(101)["requires"] == ["car"] and by_no(143)["requires"] == ["realty"]
    assert by_no(1)["requires"] == ["job"] and by_no(18)["requires"] == ["job"]
    assert by_no(122)["requires"] == ["car"] and by_no(495)["requires"] == []
    assert by_no(117)["requires"] == [] and by_no(116)["requires"] == ["savings"]
    assert all("car" in r["requires"] for r in RECS if r["category_no"] == 5 and r["no"] not in (116, 117))


def test_asterisk_and_investment_flags():
    s = by_no(58)
    assert s["needs_specialist"] and s["specialist"] == ["legal", "tax"]
    assert by_no(334)["specialist"] == ["financial"]
    assert all(r.get("investment_disclaimer") for r in RECS if r["category_no"] == 17)
    assert not by_no(1).get("investment_disclaimer")
    assert not any("specialist" in r for r in RECS if not r["needs_specialist"])


def test_prevalence_is_not_a_probability():
    assert not any("probability_hint" in r for r in RECS)
    assert {r["prevalence"] for r in RECS} == {"mass", "common", "niche"}
    assert "не вероятность" in DATA["prevalence_note_ru"] or "не статистика" in DATA["prevalence_note_ru"]


def test_overlapping_scenarios_point_to_each_other():
    assert set(by_no(1)["overlaps"]) >= {"cat-002", "cat-004"}
    assert "cat-121" in by_no(120)["overlaps"] and "cat-120" in by_no(121)["overlaps"]
    assert "cat-407" in by_no(410)["overlaps"]


# ---- the calculated ones: no number comes from the catalogue

CALC_NOS = [r["no"] for r in RECS if r["calc"]]


def test_sixteen_scenarios_have_a_calculation_and_none_has_a_default_amount():
    assert len(CALC_NOS) == 16
    for n in CALC_NOS:
        c = by_no(n)["calc"]
        assert all("default" not in p for p in c["params"]), n
        for e in c["effects"]:
            assert ("fixed" in e) != ("params" in e), n
            if "fixed" in e:
                assert e["change"] == "remove" and e["fixed"] == 1.0  # «the income is gone»: the definition of the event
        assert c["assumptions_ru"], n


# ---- schema

def test_the_shipped_file_is_valid():
    r = validate_file(DATA)
    assert r["ok"], r["errors"][:3]


@pytest.mark.parametrize("change,path", [
    (lambda r: r.update(kind="boom"), "kind"),
    (lambda r: r.update(requires=["spaceship"]), "requires"),
    (lambda r: r.update(prevalence="often"), "prevalence"),
    (lambda r: r.update(needs_specialist=True), "specialist"),
    (lambda r: r.update(effects=[{"target": "income"}]), "effects"),
    (lambda r: r.update(probability_hint=0.3), "probability_hint"),
    (lambda r: r.update(overlaps=["cat-999"]), "overlaps"),
    (lambda r: r.update(impact=[]), "impact"),
])
def test_schema_rejects_broken_records(change, path):
    d = copy.deepcopy(DATA)
    change(d["scenarios"][0])
    r = validate_file(d)
    assert not r["ok"] and any(e["path"].startswith(path) for e in r["errors"])


@pytest.mark.parametrize("change,needle", [
    (lambda c: c["params"][0].update(default=1000), "default"),
    (lambda c: c["effects"][0].update(params=["nope"]), "params"),
    (lambda c: c["effects"][0].update(sign=2), "sign"),
    (lambda c: c["effects"][0].update(target="asset"), "target"),
    (lambda c: c["effects"][0].update(duration_param="raise"), "duration_param"),
    (lambda c: c.update(assumptions_ru=[]), "assumptions_ru"),
    (lambda c: c["params"].append(dict(c["params"][0])), "params"),
])
def test_schema_rejects_broken_calc(change, needle):
    d = copy.deepcopy(DATA)
    rec = next(r for r in d["scenarios"] if r["no"] == 1)
    change(rec["calc"])
    r = validate_file(d)
    assert not r["ok"] and any(needle in e["path"] or needle in e["message"] for e in r["errors"])


def test_schema_rejects_a_duplicate_id_and_a_missing_category():
    d = copy.deepcopy(DATA)
    d["scenarios"][1]["id"] = d["scenarios"][0]["id"]
    d["scenarios"][2]["category_no"] = 99
    r = validate_file(d)
    assert not r["ok"] and {e["path"] for e in r["errors"]} >= {"id", "category_no"}
    assert not validate_file({"scenarios": "x"})["ok"] and not validate_file([])["ok"]


# ---- loader

@pytest.fixture()
def session(client):
    from app.core.db import SessionLocal

    with SessionLocal() as db:
        yield db


def count(db, source="catalog"):
    from app.models import ScenarioEntry

    return db.query(ScenarioEntry).filter(ScenarioEntry.source == source).count()


def test_loading_twice_does_not_duplicate_and_keeps_the_admins_switch(session):
    from app.models import ScenarioEntry

    first = loader.load_catalog(session)
    assert first["ok"] and count(session) == 500
    again = loader.load_catalog(session)
    assert again["ok"] and again["created"] == 0 and again["updated"] == 0 and again["unchanged"] == 500 and count(session) == 500
    row = session.get(ScenarioEntry, "cat-001")
    version = row.version
    row.active = False
    session.commit()
    try:
        loader.load_catalog(session)
        assert not session.get(ScenarioEntry, "cat-001").active and session.get(ScenarioEntry, "cat-001").version == version
    finally:
        session.get(ScenarioEntry, "cat-001").active = True
        session.commit()


def test_a_changed_record_is_updated_once_and_its_version_goes_up(session):
    from app.models import ScenarioEntry

    d = copy.deepcopy(DATA)
    d["scenarios"][4]["title_ru"] = "Оплачиваемые сверхурочные (правка)"
    v = session.get(ScenarioEntry, "cat-005").version
    r = loader.load_catalog(session, d)
    assert r["updated"] == 1 and r["unchanged"] == 499 and session.get(ScenarioEntry, "cat-005").version == v + 1
    assert loader.load_catalog(session, d)["updated"] == 0
    back = loader.load_catalog(session)
    assert back["updated"] == 1 and session.get(ScenarioEntry, "cat-005").title_ru == DATA["scenarios"][4]["title_ru"]


def test_an_invalid_file_loads_nothing(session):
    from app.models import ScenarioEntry

    d = copy.deepcopy(DATA)
    d["scenarios"][0]["kind"] = "boom"
    before = session.get(ScenarioEntry, "cat-001").version
    r = loader.load_catalog(session, d)
    assert not r["ok"] and r["created"] == r["updated"] == 0 and r["errors"]
    assert session.get(ScenarioEntry, "cat-001").version == before and session.get(ScenarioEntry, "cat-001").kind == "opportunity"


def test_a_record_that_left_the_file_is_reported_not_deleted(session):
    d = copy.deepcopy(DATA)
    d["scenarios"] = [r for r in d["scenarios"] if r["no"] != 500]
    d["scenarios"] = [{**r, "overlaps": [o for o in r.get("overlaps", []) if o != "cat-500"]} for r in d["scenarios"]]
    r = loader.load_catalog(session, d)
    assert r["missing"] == ["cat-500"] and count(session) == 500


def test_admin_cannot_overwrite_a_catalog_record_by_import(client, session):
    from tests.test_roles import person

    loader.load_catalog(session)
    admin = person(client, "admin")["h"]
    rec = [{"id": "cat-001", "title_ru": "Чужое", "kind": "shock", "category": "x",
            "effects": [{"target": "income", "change": "remove", "amount_min": 1, "amount_max": 1, "period": "monthly"}]}]
    r = client.post(f"{API}/admin/scenarios/validate", headers=admin, files={"file": ("s.json", json.dumps(rec), "application/json")})
    assert r.status_code == 200 and not r.json()["ok"]
    assert "каталог" in r.json()["items"][0]["errors"][0]["message"]
    listed = client.get(f"{API}/system/scenarios?all=1", headers=admin).json()
    assert not any(x["id"].startswith("cat-") for x in listed)  # the admin's list is not flooded with the catalogue
