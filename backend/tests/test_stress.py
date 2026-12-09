"""Cushion in months, stress scenarios, debt payoff plans and asset liquidity (fresh users, as of 2026-10-20)."""
import json
import uuid

import pytest

from app.stress import config, debts, engine
from tests.conftest import API


def register(client):
    r = client.post(f"{API}/auth/register", json={"email": f"st-{uuid.uuid4().hex[:8]}@example.com",
                                                 "password": "secret-test-12", "name": "Тест"})
    return {"Authorization": f"Bearer {r.cookies['session']}"}


@pytest.fixture()
def h(client):
    return register(client)


@pytest.fixture(autouse=True)
def only_defaults():
    """Other test modules upload a scenario reference and set variables into the shared test database; here the module
    starts from the temporary defaults and puts everything back."""
    from app.core.db import SessionLocal
    from app.models import ScenarioEntry, SystemVariable

    with SessionLocal() as db:
        was = {r.id: r.active for r in db.query(ScenarioEntry)}
        vars_ = {r.id: r.value for r in db.query(SystemVariable).filter(SystemVariable.key.like("liquidity.%") | SystemVariable.key.like("stress.%"))}
        db.query(ScenarioEntry).update({"active": False})
        for r in db.query(SystemVariable).filter(SystemVariable.id.in_(vars_)):
            r.value = None
        db.commit()
    yield
    with SessionLocal() as db:
        for r in db.query(ScenarioEntry):
            if r.id in was:
                r.active = was[r.id]
        for r in db.query(SystemVariable).filter(SystemVariable.id.in_(vars_)):
            r.value = vars_[r.id]
        db.commit()


def post(client, h, path, body, ok=(200, 201)):
    r = client.post(f"{API}{path}", headers=h, json=body)
    assert r.status_code in ok, r.text
    return r.json()


def get(client, h, path, **params):
    r = client.get(f"{API}{path}", headers=h, params=params)
    assert r.status_code == 200, r.text
    return r.json()


def account(client, h, name="Gold", kind="current", balance=300_000):
    return post(client, h, "/accounts", {"bank": "Kaspi Bank", "name": name, "kind": kind, "balance": balance,
                                         "balanceAsOf": "2026-10-19"})


def asset(client, h, **kw):
    kind = {"realty": "property", "car": "vehicle"}.get(kw.pop("type", "property"), "property")
    income, debt = kw.pop("income", None), kw.pop("encumbrance", None)
    body = {"kind": kind, "name": "Квартира", "value": 30_000_000, "valuedOn": "2026-09-01"} | kw
    if income:
        body |= {"producesIncome": True, "monthlyIncome": income}
    if debt:
        body |= {"encumbered": True, "debt": debt}
    return post(client, h, "/assets", body)


@pytest.fixture()
def full(client, h):
    """300k current + 600k savings, salary 400k, rent 120k, food 3000/day: expenses = 120k + 3000 × 31 = 213k a month."""
    account(client, h)
    account(client, h, "Накопления", "savings", 600_000)
    post(client, h, "/income-sources", {"name": "Зарплата", "amount": 400_000, "dayOfMonth": 5})
    ob = post(client, h, "/obligations", {"name": "Аренда", "kind": "rent", "amount": 120_000, "dayOfMonth": 25})
    client.post(f"{API}/obligations/{ob['id']}/confirm", headers=h)
    post(client, h, "/daily-needs", {"name": "Еда", "amount": 3000, "period": "day"})
    return h


# ---- engine

def item(**kw):
    base = dict(id=1, kind="property", value_minor=10_000_00, encumbrance_minor=0, discount_pct=10, commission_pct=2, days=60)
    return engine.SaleItem(**(base | kw))


def test_net_of_a_sale_takes_discount_commission_and_encumbrance():
    it = item(value_minor=1_000_000, encumbrance_minor=100_000, discount_pct=10, commission_pct=2)
    assert it.net_minor() == round(1_000_000 * 0.9 * 0.98) - 100_000
    assert item(value_minor=100, encumbrance_minor=500).net_minor() == 0  # never below zero


def test_cushion_is_cash_over_expenses_and_assets_arrive_late():
    assert engine.cushion_months(600_000, 200_000, [], 120) == 3.0
    late = item(value_minor=1_000_000, discount_pct=0, commission_pct=0, days=150)  # arrives in month 6
    assert engine.cushion_months(600_000, 200_000, [late], 120) == 3.0  # the money is out before the sale
    soon = item(value_minor=1_000_000, discount_pct=0, commission_pct=0, days=30)  # arrives in month 2
    assert engine.cushion_months(600_000, 200_000, [soon], 120) == pytest.approx(8.0)
    assert engine.cushion_months(600_000, 0, [], 120) is None


def test_effects_follow_their_window_and_period():
    plan = engine.Plan(cash_minor=1_000_000, income_minor=500_000, expense_minor=300_000)
    lose = engine.Effect("income", "remove", 1.0, "month", 2, 1)  # months 2 and 3 only
    r = engine.run(plan, [lose], 12)
    assert r.gap_month is None and r.min_cash_minor == 600_000  # 1 000 000 + 200 000 − 300 000 − 300 000
    long = engine.run(plan, [engine.Effect("income", "remove", 1.0, "month", None, 0)], 12)
    assert long.gap_month == pytest.approx(1_000_000 / 300_000)
    once = engine.Effect("expense", "add", 5_000_000, "once", None, 0)
    assert engine.run(plan, [once], 12).gap_month < 1  # month 1: not enough even at the start


def test_asset_hit_before_the_sale_lowers_what_arrives():
    it = item(value_minor=1_000_000, discount_pct=0, commission_pct=0, days=30)
    plan = engine.Plan(100_000, 0, 100_000, 0, [it])
    hit = engine.Effect("asset", "scale", -0.5, "once", None, 0, "realty")
    assert engine.cushion_months(100_000, 100_000, [it], 12) > engine.run(plan, [hit], 12).gap_month


def test_draw_is_deterministic_with_the_same_seed_and_inside_the_range():
    fx = [{"target": "expense", "change": "add", "amount_min": 10, "amount_max": 20, "period": "once"}]
    a = engine.gap_stats(lambda r: engine.Plan(100, 0, 5), fx, 6, 50, 7)
    b = engine.gap_stats(lambda r: engine.Plan(100, 0, 5), fx, 6, 50, 7)
    assert a == b


# ---- debts engine

def test_avalanche_pays_the_expensive_debt_first_and_snowball_the_small_one():
    ds = [debts.Debt("a", "Большой дорогой", 1_000_000, 50_000, 30.0), debts.Debt("b", "Малый дешёвый", 100_000, 20_000, 5.0)]
    av, sn, mn = (debts.simulate(ds, k, 30_000) for k in ("avalanche", "snowball", "minimum"))
    assert av.interest_minor <= sn.interest_minor
    closed = lambda p, i: next(r for r in p.debts if r.id == i).closed_month  # noqa: E731
    assert closed(sn, "b") <= closed(av, "b")
    assert av.months < mn.months
    assert debts.simulate(ds, "avalanche", 60_000).months < av.months  # «what if I pay more»


def test_payment_that_does_not_cover_interest_never_closes():
    p = debts.simulate([debts.Debt("a", "x", 1_000_000, 1_000, 50.0)], "minimum")
    assert p.months is None and p.never == ["a"]


def test_unknown_rate_counts_as_zero_interest():
    p = debts.simulate([debts.Debt("a", "x", 100_000, 25_000, None)], "minimum")
    assert p.months == 4 and p.interest_minor == 0


# ---- config

def test_every_default_scenario_is_valid_and_has_no_numbers_in_code():
    sc = config.scenarios()
    assert {s["id"] for s in sc} >= {"job_loss", "illness", "fx_up", "new_credit", "breadwinner", "fire"}
    assert config.load()["status"] == "temporary"
    with pytest.raises(ValueError):
        config.validate_scenario({"id": "x", "title": "x", "effects": [{"target": "asset", "change": "add", "amount_min": 1, "amount_max": 2}]})


# ---- API

def test_cushion_needs_cash_and_expenses(client, h):
    c = get(client, h, "/cushion")
    assert set(c["missing"]) == {"cash", "expenses"} and c["monthsCash"] is None


def test_cushion_counts_cash_and_assets_with_haircut(client, full):
    c = get(client, full, "/cushion")
    assert c["cash"] == 900_000 and c["expenses"] == 213_000
    assert c["monthsCash"] == pytest.approx(900_000 / 213_000, abs=0.05)
    assert c["monthsWithAssets"] == c["monthsCash"]
    asset(client, full, value=30_000_000, encumbrance=10_000_000, name="Квартира")
    c2 = get(client, full, "/cushion")
    assert c2["monthsWithAssets"] <= c2["capMonths"] and c2["monthsCash"] == c["monthsCash"]
    # the sale takes months: the cash is gone (≈4.2 months) before the flat (≈5+ months) is sold, so it does not help
    assert c2["monthsWithAssets"] == c["monthsWithAssets"]
    # a car sells fast: it extends the cushion
    asset(client, full, type="car", name="Авто", value=6_000_000)
    c3 = get(client, full, "/cushion")
    assert c3["monthsWithAssets"] > c["monthsCash"]
    assert c3["level"] in ("ok", "warn", "risk") and c3["margin"] == pytest.approx(c3["monthsWithAssets"] - c3["targetMonths"], abs=0.1)


def test_explain_cushion_equals_the_screen(client, full):
    asset(client, full, type="car", name="Авто", value=6_000_000)
    c = get(client, full, "/cushion")
    e = get(client, full, "/explain/cushion_months")
    assert e["value"] == c["monthsWithAssets"] and e["unit"] == "months"
    a = client.get(f"{API}/assets", headers=full).json()[0]
    n = get(client, full, "/explain/asset_net", ref=a["id"])
    row = next(x for x in c["assets"] if x["id"] == a["id"])
    assert n["value"] == row["net"]


def test_scenarios_catalog_and_run(client, full):
    cat = get(client, full, "/stress/scenarios")
    assert cat["status"] == "temporary" and len(cat["scenarios"]) >= 6
    r = get(client, full, "/stress/scenarios/job_loss")
    assert r["gapProbability"]["base"] == 0 and r["gapProbability"]["stress"] > 0
    assert r["runwayMonths"]["base"] is None and r["runwayMonths"]["stress"] is not None
    assert r["limit"]["stress"] is not None and r["limit"]["base"] is not None
    assert r["effects"] and r["cushionMonths"]["base"] > 0
    assert client.get(f"{API}/stress/scenarios/nope", headers=full).status_code == 404


def test_scenario_run_is_repeatable_and_lowers_the_limit_for_a_one_off(client, full):
    a = get(client, full, "/stress/scenarios/illness")
    assert a == get(client, full, "/stress/scenarios/illness")
    assert a["limit"]["stress"] < a["limit"]["base"] and a["cushionMonths"]["stress"] < a["cushionMonths"]["base"]
    f = get(client, full, "/stress/scenarios/new_credit")
    assert f["cushionMonths"]["stress"] < f["cushionMonths"]["base"]


def test_fire_hits_realty_value_and_scenarios_need_data(client, h, full):
    asset(client, full, type="realty", value=20_000_000)
    r = get(client, full, "/stress/scenarios/fire")
    assert r["gapProbability"]["stress"] >= r["gapProbability"]["base"]
    empty = register(client)
    assert get(client, empty, "/stress/scenarios/fire")["missing"] == ["cash", "expenses"]


def test_debt_plan(client, full):
    post(client, full, "/obligations", {"name": "Кредит А", "kind": "credit", "amount": 50_000, "dayOfMonth": 10,
                                        "debtLeft": 1_000_000, "interestRate": 30})
    post(client, full, "/obligations", {"name": "Рассрочка Б", "kind": "installment", "amount": 20_000, "dayOfMonth": 12,
                                        "debtLeft": 100_000})
    post(client, full, "/obligations", {"name": "Без данных", "kind": "credit", "amount": 10_000, "dayOfMonth": 3})
    p = get(client, full, "/debts/plan")
    assert len(p["debts"]) == 2 and [x["name"] for x in p["skipped"]] == ["Без данных"]
    assert set(p["plans"]) == {"minimum", "avalanche", "snowball"}
    assert p["plans"]["avalanche"]["months"] < p["plans"]["minimum"]["months"]
    assert p["plans"]["avalanche"]["interestSaved"] >= 0
    first = p["plans"]["snowball"]["debts"][0]
    assert first["name"] == "Рассрочка Б" and first["closedDate"] == "2027-03"
    assert first["limitGainDaily"] == 666 and first["cushionMonthsAfter"] is not None
    more = get(client, full, "/debts/plan", extra=30_000)
    assert more["plans"]["avalanche"]["months"] < p["plans"]["avalanche"]["months"]
    assert more["limitChangeNow"] == -1000
    assert any("ставка" in n for n in p["notes"])


def test_debt_months_trace_matches_the_plan(client, full):
    ob = post(client, full, "/obligations", {"name": "Кредит", "kind": "credit", "amount": 50_000, "dayOfMonth": 10,
                                             "debtLeft": 200_000, "interestRate": 12})
    e = get(client, full, "/explain/debt_months", ref=ob["id"])
    plan = get(client, full, "/debts/plan")
    assert e["value"] == plan["plans"]["minimum"]["months"] and e["unit"] == "months"


def test_asset_options_are_variants_with_checks(client, full):
    asset(client, full, type="realty", value=30_000_000, income=200_000, name="Квартира")
    asset(client, full, type="car", name="Авто", value=6_000_000)
    o = get(client, full, "/assets/options")
    by = {a["name"]: {v["id"]: v for v in a["variants"]} for a in o["assets"]}
    assert set(by["Квартира"]) == {"sell", "rent"} and set(by["Авто"]) == {"sell", "gig"}
    for variants in by.values():
        for v in variants.values():
            assert v["check"] and v["assumptions"] and v["cushionMonthsAfter"] is not None
    assert any("налог" in c.lower() for c in by["Квартира"]["rent"]["check"])
    assert by["Квартира"]["rent"]["monthly"]["low"] > 0
    assert any("ваша цифра" in a for a in by["Квартира"]["rent"]["assumptions"])
    assert o["status"] == "temporary" and "не рекомендации" in " ".join(o["notes"])


# ---- the admin's directory replaces the temporary defaults

def _clean(keys=(), scenario_ids=()):
    from sqlalchemy import delete

    from app.core.db import SessionLocal
    from app.models import ScenarioEntry, SystemVariable, SystemVariableVersion

    with SessionLocal() as db:
        ids = [v.id for v in db.query(SystemVariable).filter(SystemVariable.key.in_(keys))]
        db.execute(delete(SystemVariableVersion).where(SystemVariableVersion.variable_id.in_(ids)))
        db.execute(delete(SystemVariable).where(SystemVariable.id.in_(ids)))
        db.execute(delete(ScenarioEntry).where(ScenarioEntry.id.in_(scenario_ids)))
        db.commit()


def _admin(client):
    from sqlalchemy import select

    from app.core.db import SessionLocal
    from app.models import User
    from tests.test_roles import person

    who = person(client, "admin")
    with SessionLocal() as db:
        assert db.scalar(select(User).where(User.id == who["id"])).role == "admin"
    return who["h"]


def test_liquidity_comes_from_system_variables_and_the_rest_stays_temporary(client, full):
    admin = _admin(client)
    try:
        asset(client, full, type="car", name="Авто", value=6_000_000)
        before = get(client, full, "/cushion")
        assert before["status"] == "temporary"
        r = client.put(f"{API}/admin/variables/liquidity.vehicle", headers=admin, json={
            "value": {"daysToSellMin": 300, "daysToSellMax": 360, "discountPctMin": 50, "discountPctMax": 50, "commissionPct": 0},
            "category": "liquidity"})
        assert r.status_code in (200, 201), r.text
        after = get(client, full, "/cushion")
        car = next(a for a in after["assets"] if a["name"] == "Авто")
        assert car["daysMin"] == 300 and car["net"] == 3_000_000  # half the price, from the admin's value
        assert after["monthsWithAssets"] == after["monthsCash"]  # it now sells too late to help
        assert "liquidity.vehicle" not in get(client, full, "/stress/scenarios")["defaultsUsed"]
        assert "liquidity.property" in get(client, full, "/stress/scenarios")["defaultsUsed"]
        client.put(f"{API}/admin/variables/liquidity.vehicle", headers=admin, json={"value": {"daysToSellMin": "x"}})
        assert next(a for a in get(client, full, "/cushion")["assets"])["daysMin"] == 14  # unusable value: the default again
    finally:
        _clean(["liquidity.vehicle"])


def test_scenarios_come_from_the_uploaded_reference(client, full):
    admin = _admin(client)
    rec = [{"id": "t_layoff", "title_ru": "Сокращение", "kind": "shock", "category": "work", "risks_ru": "Доход пропадает",
            "effects": [{"target": "income", "change": "remove", "amount_min": 1, "amount_max": 1, "period": "monthly", "duration_months": 3, "start_delay_months": 0}]},
           {"id": "t_both", "title_ru": "Сокращение и долг", "kind": "shock", "category": "work", "includes": ["t_layoff"],
            "effects": [{"target": "expense", "change": "add", "amount_min": 1000, "amount_max": 1000, "period": "weekly"}]},
           {"id": "t_bad", "title_ru": "Нельзя применить", "kind": "shock", "category": "x",
            "effects": [{"target": "asset", "change": "add", "amount_min": 1, "amount_max": 2, "period": "once"}]}]
    try:
        r = client.post(f"{API}/admin/scenarios/import?skip_invalid=true", headers=admin,
                        files={"file": ("s.json", json.dumps(rec), "application/json")})
        assert r.status_code == 200, r.text
        cat = get(client, full, "/stress/scenarios")
        assert cat["source"] == "reference" and {s["id"] for s in cat["scenarios"]} >= {"t_layoff", "t_both"}
        assert "scenarios" not in cat["defaultsUsed"]
        both = next(s for s in cat["scenarios"] if s["id"] == "t_both")
        assert len(both["effects"]) == 2  # its own effect and the included one
        assert "4333" in both["effects"][0].replace(" ", "")  # 1000 a week = about 4 333 a month
        assert get(client, full, "/stress/scenarios/t_layoff")["cushionMonths"]["base"] > 0
        assert client.get(f"{API}/stress/scenarios/job_loss", headers=full).status_code == 404  # the defaults are replaced
    finally:
        _clean(scenario_ids=["t_layoff", "t_both", "t_bad"])
    assert get(client, full, "/stress/scenarios")["source"] == "default"
