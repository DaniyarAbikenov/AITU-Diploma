"""Cushion in months, stress scenarios, debt payoff plans and asset liquidity (fresh users, as of 2026-10-20)."""
import json
import uuid

import pytest

from app.stress import config, engine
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


# ---- debts engine


# ---- config

def test_every_default_scenario_is_valid_and_has_no_numbers_in_code():
    sc = config.scenarios()
    assert {s["id"] for s in sc} >= {"job_loss", "illness", "fx_up", "new_credit", "breadwinner", "fire"}
    assert config.load()["status"] == "temporary"
    with pytest.raises(ValueError):
        config.validate_scenario({"id": "x", "title": "x", "effects": [{"target": "asset", "change": "add", "amount_min": 1, "amount_max": 2}]})


# ---- API

def _cushion(client, h):
    """The cushion as «Мой путь» and «Откуда это число» read it (stress.service.cushion; its screen is gone, SoT-018)."""
    from app.core.db import SessionLocal
    from app.insights.snapshot import Snapshot
    from app.models import User
    from app.stress import service

    email = client.get(f"{API}/me", headers=h).json()["email"]
    with SessionLocal() as db:
        return json.loads(json.dumps(service.cushion(Snapshot(db, db.query(User).filter_by(email=email).one()))))


def _defaults_used():
    from app.core.db import SessionLocal

    with SessionLocal() as db:
        return config.load(db)["defaultsUsed"]


def test_cushion_needs_cash_and_expenses(client, h):
    c = _cushion(client, h)
    assert set(c["missing"]) == {"cash", "expenses"} and c["monthsCash"] is None


def test_cushion_counts_cash_and_assets_with_haircut(client, full):
    c = _cushion(client, full)
    assert c["cash"] == 900_000 and c["expenses"] == 213_000
    assert c["monthsCash"] == pytest.approx(900_000 / 213_000, abs=0.05)
    assert c["monthsWithAssets"] == c["monthsCash"]
    asset(client, full, value=30_000_000, encumbrance=10_000_000, name="Квартира")
    c2 = _cushion(client, full)
    assert c2["monthsWithAssets"] <= c2["capMonths"] and c2["monthsCash"] == c["monthsCash"]
    # the sale takes months: the cash is gone (≈4.2 months) before the flat (≈5+ months) is sold, so it does not help
    assert c2["monthsWithAssets"] == c["monthsWithAssets"]
    # a car sells fast: it extends the cushion
    asset(client, full, type="car", name="Авто", value=6_000_000)
    c3 = _cushion(client, full)
    assert c3["monthsWithAssets"] > c["monthsCash"]
    assert c3["level"] in ("ok", "warn", "risk") and c3["margin"] == pytest.approx(c3["monthsWithAssets"] - c3["targetMonths"], abs=0.1)


def test_explain_cushion_equals_the_screen(client, full):
    asset(client, full, type="car", name="Авто", value=6_000_000)
    c = _cushion(client, full)
    e = get(client, full, "/explain/cushion_months")
    assert e["value"] == c["monthsWithAssets"] and e["unit"] == "months"
    a = client.get(f"{API}/assets", headers=full).json()[0]
    n = get(client, full, "/explain/asset_net", ref=a["id"])
    row = next(x for x in c["assets"] if x["id"] == a["id"])
    assert n["value"] == row["net"]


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
        before = _cushion(client, full)
        assert before["status"] == "temporary"
        r = client.put(f"{API}/admin/variables/liquidity.vehicle", headers=admin, json={
            "value": {"daysToSellMin": 300, "daysToSellMax": 360, "discountPctMin": 50, "discountPctMax": 50, "commissionPct": 0},
            "category": "liquidity"})
        assert r.status_code in (200, 201), r.text
        after = _cushion(client, full)
        car = next(a for a in after["assets"] if a["name"] == "Авто")
        assert car["daysMin"] == 300 and car["net"] == 3_000_000  # half the price, from the admin's value
        assert after["monthsWithAssets"] == after["monthsCash"]  # it now sells too late to help
        assert "liquidity.vehicle" not in _defaults_used() and "liquidity.property" in _defaults_used()
        client.put(f"{API}/admin/variables/liquidity.vehicle", headers=admin, json={"value": {"daysToSellMin": "x"}})
        assert next(a for a in _cushion(client, full)["assets"])["daysMin"] == 14  # unusable value: the default again
    finally:
        _clean(["liquidity.vehicle"])


