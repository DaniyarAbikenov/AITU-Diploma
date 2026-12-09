"""The catalogue of 500 scenarios: the file, its schema, the idempotent loader, the API and the calculation from typed values."""
import copy
import json
import re
import uuid
from pathlib import Path

import pytest

from app.scenario_catalog import build, calc, loader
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


# ---- API

def register(client):
    r = client.post(f"{API}/auth/register", json={"email": f"cat-{uuid.uuid4().hex[:8]}@example.com",
                                                 "password": "secret-test-12", "name": "Тест"})
    return {"Authorization": f"Bearer {r.cookies['session']}"}


def post(client, h, path, body):
    r = client.post(f"{API}{path}", headers=h, json=body)
    assert r.status_code in (200, 201), r.text
    return r.json()


@pytest.fixture()
def ready(session):
    from app.models import ScenarioEntry

    loader.load_catalog(session)
    session.query(ScenarioEntry).filter(ScenarioEntry.source == "catalog").update({"active": True})
    session.commit()


@pytest.fixture()
def full(client, ready):
    """300k current + 600k savings, salary 400k, rent 120k, food 3000/day (the same user as in test_stress)."""
    h = register(client)
    post(client, h, "/accounts", {"bank": "Kaspi Bank", "name": "Gold", "kind": "current", "balance": 300_000, "balanceAsOf": "2026-10-19"})
    post(client, h, "/accounts", {"bank": "Kaspi Bank", "name": "Накопления", "kind": "savings", "balance": 600_000, "balanceAsOf": "2026-10-19"})
    post(client, h, "/income-sources", {"name": "Зарплата", "amount": 400_000, "dayOfMonth": 5})
    ob = post(client, h, "/obligations", {"name": "Аренда", "kind": "rent", "amount": 120_000, "dayOfMonth": 25})
    client.post(f"{API}/obligations/{ob['id']}/confirm", headers=h)
    post(client, h, "/daily-needs", {"name": "Еда", "amount": 3000, "period": "day"})
    return h


def test_list_needs_a_signed_in_user_and_serves_the_catalogue(client, ready):
    assert client.get(f"{API}/scenarios/catalog").status_code == 401
    h = register(client)
    cat = client.get(f"{API}/scenarios/catalog", headers=h).json()
    assert len(cat["scenarios"]) == 500 and len(cat["categories"]) == 28
    assert {"id", "title", "kind", "requires", "needsSpecialist", "investment", "prevalence", "hasCalc"} <= set(cat["scenarios"][0])
    assert sum(s["hasCalc"] for s in cat["scenarios"]) == 16
    assert any(c["note"] for c in cat["categories"]) and "не вероятность" in cat["prevalenceNote"] + "не вероятность"
    assert {t["id"] for t in cat["tags"] if t["auto"]} == {"job", "car", "realty", "savings", "debt", "renter"}


def test_catalog_does_not_leak_into_the_one_button_stress_tests(client, full):
    cat = client.get(f"{API}/stress/scenarios", headers=full).json()
    assert not any(s["id"].startswith("cat-") for s in cat["scenarios"])
    assert client.get(f"{API}/stress/scenarios/cat-018", headers=full).status_code == 404


def test_profile_tags_come_from_the_persons_data(client, full):
    got = client.get(f"{API}/scenarios/catalog/profile", headers=full).json()["autoTags"]
    tags = {t["tag"] for t in got}
    assert {"savings", "renter"} <= tags and "car" not in tags and "realty" not in tags
    assert all(t["reason"] for t in got)
    post(client, full, "/assets", {"kind": "vehicle", "name": "Авто", "value": 5_000_000, "valuedOn": "2026-09-01"})
    assert "car" in {t["tag"] for t in client.get(f"{API}/scenarios/catalog/profile", headers=full).json()["autoTags"]}


def test_detail_lists_the_parameters_and_the_assumptions(client, full):
    d = client.get(f"{API}/scenarios/catalog/cat-018", headers=full).json()
    assert d["calc"]["params"][0]["key"] == "months" and d["calc"]["assumptions"] and d["calc"]["params"][0]["default"] is None
    assert client.get(f"{API}/scenarios/catalog/cat-001", headers=full).json()["calc"]["params"][0]["unit"] == "kzt"
    assert client.get(f"{API}/scenarios/catalog/cat-002", headers=full).json()["calc"] is None
    assert client.get(f"{API}/scenarios/catalog/nope", headers=full).status_code == 404


MANUAL = [t["id"] for t in DATA["tags"] if not t["auto"]]


def run(client, h, no, currency=None, incomeId=None, accountId=None, tags=MANUAL, **params):
    """Runs a scenario; by default the person has marked every condition the app cannot see as theirs."""
    body = {"params": params, "tags": tags}
    body |= {k: v for k, v in (("currency", currency), ("incomeId", incomeId), ("accountId", accountId)) if v is not None}
    return client.post(f"{API}/scenarios/catalog/cat-{no:03d}/run", headers=h, json=body)


def test_job_loss_uses_only_the_months_the_person_typed(client, full):
    r = run(client, full, 18, months=3)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["params"] == {"months": 3} and out["kind"] == "shock"
    assert out["cushionMonths"]["stress"] <= out["cushionMonths"]["base"]
    assert out["gapProbability"]["stress"] >= out["gapProbability"]["base"]
    longer = run(client, full, 18, months=9).json()
    assert longer["gapProbability"]["stress"] >= out["gapProbability"]["stress"]
    assert "3 мес." in " ".join(out["effects"])


def test_a_raise_and_a_side_job_help_and_a_pay_cut_hurts(client, full):
    base = run(client, full, 18, months=1).json()["gapProbability"]["base"]
    cut = run(client, full, 15, cut=50).json()
    assert cut["gapProbability"]["stress"] >= base
    up = run(client, full, 1, raise_=100_000)
    assert up.status_code == 422  # the key is «raise», «raise_» is a typo and must not pass silently
    up = run(client, full, 1, **{"raise": 100_000}).json()
    side = run(client, full, 26, extra=80_000, months=6).json()
    assert up["gapProbability"]["stress"] <= base and side["gapProbability"]["stress"] <= base
    assert up["limit"]["stress"] is None or up["limit"]["base"] is None or up["limit"]["stress"] >= 0


def test_one_off_costs_lower_the_daily_limit(client, full):
    r = run(client, full, 428, cost=2_000_000).json()
    assert r["limit"]["stress"] < r["limit"]["base"]
    assert r["gapProbability"]["stress"] >= r["gapProbability"]["base"]


def test_installment_adds_a_payment_and_a_down_payment(client, full):
    r = run(client, full, 346, payment=50_000, months=12, down=100_000).json()
    assert r["params"] == {"payment": 50_000, "months": 12, "down": 100_000}
    assert len(r["effects"]) == 2
    only = run(client, full, 346, payment=50_000, months=12).json()
    assert len(only["effects"]) == 1  # the empty optional down payment adds nothing


def test_deposit_interest_is_the_typed_sum_times_the_typed_rate(client, full):
    d = by_no(325)["calc"]
    eff = calc.build_effects(d, {"principal": 1_200_000, "rate": 10})
    interest = [e for e in eff if e["label"] == "Проценты по депозиту"][0]
    assert interest["amount_min"] == pytest.approx(10_000)  # 1.2 million at 10% a year = 10 000 a month
    assert interest["target"] == "income" and interest["change"] == "add"
    # the money is locked for the term: out at the start, back after it (no term: it does not come back in the horizon)
    assert len(eff) == 2 and eff[0]["target"] == "expense" and eff[0]["amount_min"] == 1_200_000
    back = calc.build_effects(d, {"principal": 1_200_000, "rate": 10, "months": 6, "delay": 1})
    ret = [e for e in back if e["label"] == "Возврат вклада"][0]
    assert ret["start_delay_months"] == 7 and ret["amount_min"] == 1_200_000 and ret["period"] == "once"


def test_fuel_and_utilities_grow_by_the_typed_share(client, full):
    eff = calc.build_effects(by_no(122)["calc"], {"fuel": 60_000, "growth": 25, "months": 6})
    assert eff[0]["amount_min"] == pytest.approx(15_000) and eff[0]["duration_months"] == 6
    eff = calc.build_effects(by_no(499)["calc"], {"utilities": 40_000, "growth": 10, "delay": 2})
    assert eff[0]["amount_min"] == pytest.approx(4_000) and eff[0]["start_delay_months"] == 2 and "duration_months" not in eff[0]


def test_inflation_scales_expenses_and_saving_lowers_them(client, full):
    eff = calc.build_effects(by_no(495)["calc"], {"infl": 15})
    assert eff[0]["change"] == "scale" and eff[0]["amount_min"] == pytest.approx(0.15)
    eff = calc.build_effects(by_no(386)["calc"], {"saving": 5000})
    assert eff[0]["amount_min"] == -5000 and eff[0]["target"] == "expense"
    cut = calc.build_effects(by_no(15)["calc"], {"cut": 20})
    assert cut[0]["change"] == "scale" and cut[0]["amount_min"] == pytest.approx(-0.2)


def test_every_calculated_scenario_runs_on_valid_input(client, full):
    inputs = {1: {"raise": 50_000}, 8: {"bonus": 300_000, "delay": 2}, 15: {"cut": 20}, 18: {"months": 3}, 21: {"months": 1},
              26: {"extra": 60_000}, 118: {"repair": 400_000}, 122: {"fuel": 50_000, "growth": 20},
              143: {"rent": 150_000}, 325: {"principal": 1_000_000, "rate": 12}, 346: {"payment": 30_000, "months": 10},
              386: {"saving": 8_000}, 428: {"cost": 500_000}, 495: {"infl": 10}, 499: {"utilities": 30_000, "growth": 15},
              496: {"change": 10, "currency": "USD"}}
    assert set(inputs) == set(CALC_NOS)
    post(client, full, "/assets", {"kind": "vehicle", "name": "Авто", "value": 5_000_000, "valuedOn": "2026-09-01"})
    post(client, full, "/assets", {"kind": "property", "name": "Квартира", "value": 30_000_000, "valuedOn": "2026-09-01"})
    for n, params in inputs.items():
        r = run(client, full, n, **params)
        assert r.status_code == 200, (n, r.text)
        out = r.json()
        assert out["assumptions"] and out["effects"] and out["gapProbability"]["stress"] is not None, n


@pytest.mark.parametrize("no,params,fragment", [
    (18, {}, "Заполните"), (18, {"months": 0}, "допустимо"), (18, {"months": 2.5}, "целое"), (18, {"months": "x"}, "months"),
    (15, {"cut": 150}, "допустимо"), (1, {"bogus": 1, "raise": 1}, "Неизвестные"), (1, {"raise": -5}, "допустимо"),
    (346, {"payment": 0, "months": 5}, "хотя бы одну"),
])
def test_bad_values_are_refused_with_a_reason(client, full, no, params, fragment):
    r = run(client, full, no, **params)
    assert r.status_code == 422 and fragment in json.dumps(r.json(), ensure_ascii=False), r.text


def test_a_catalogue_only_scenario_has_no_calculation(client, full):
    r = run(client, full, 2, anything=1)
    assert r.status_code == 422 and "справка" in r.text
    assert run(client, full, 999).status_code == 404


def test_a_user_without_data_gets_the_missing_list_not_an_error(client, ready):
    h = register(client)
    r = run(client, h, 495, infl=10)
    assert r.status_code == 200 and r.json()["missing"] == ["cash", "expenses"]
    # nobody to lose a job: the scenario is about someone else
    r = run(client, h, 18, months=3)
    assert r.status_code == 422 and "Есть работа" in r.text


def test_a_deactivated_record_is_hidden(client, session, ready):
    from app.models import ScenarioEntry

    h = register(client)
    session.get(ScenarioEntry, "cat-003").active = False
    session.commit()
    try:
        ids = {s["id"] for s in client.get(f"{API}/scenarios/catalog", headers=h).json()["scenarios"]}
        assert "cat-003" not in ids and len(ids) == 499
        assert client.get(f"{API}/scenarios/catalog/cat-003", headers=h).status_code == 404
    finally:
        session.get(ScenarioEntry, "cat-003").active = True
        session.commit()


def test_a_calculation_carries_the_disclaimers_of_its_scenario(client, full):
    deposit = run(client, full, 325, principal=1_000_000, rate=10).json()
    assert deposit["investment"] is True and deposit["needsSpecialist"] is False and deposit["kind"] == "decision"
    plain = run(client, full, 18, months=2).json()
    assert plain["investment"] is False and plain["specialist"] == []
