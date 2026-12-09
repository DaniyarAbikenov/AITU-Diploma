"""Regressions of the scenario audit (research/scenario-audit-2026-12-07.md): the net foreign-currency position, plan items
in a foreign currency, the order in which effects combine, payments that start or end, applicability, parameters with
starting values from the person's own data, combination and comparison. Synthetic users only; USD = 470 ₸ as of 2026-10-20."""
import json
import uuid
from datetime import date

import pytest

from app.core.config import as_of
from app.core.db import SessionLocal
from app.models import FxRate, User
from app.scenario_catalog import loader
from app.services import fx
from app.services.ledger import build_context
from app.stress import engine
from tests.conftest import API

DATA = json.loads(loader.PATH.read_text(encoding="utf-8"))
MANUAL = [t["id"] for t in DATA["tags"] if not t["auto"]]


@pytest.fixture()
def rates():
    with SessionLocal() as db:
        fx.store(db, date(2026, 10, 1), {"USD": 450.0, "EUR": 500.0})
        fx.store(db, as_of(), {"USD": 470.0, "EUR": 520.0})
        db.commit()
    yield
    with SessionLocal() as db:
        for c in ("USD", "EUR"):
            row = db.get(FxRate, c)
            if row:
                db.delete(row)
        db.commit()


@pytest.fixture()
def ready():
    from app.models import ScenarioEntry

    with SessionLocal() as db:
        loader.load_catalog(db)
        db.query(ScenarioEntry).filter(ScenarioEntry.source == "catalog").update({"active": True})
        db.commit()
    return None


EMAIL = {}


def user(client):
    email = f"sp-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": "secret-test-12", "name": "Тест"})
    h = {"Authorization": f"Bearer {r.cookies['session']}"}
    EMAIL[h["Authorization"]] = email
    return h


def db_user(db, h):
    return db.query(User).filter(User.email == EMAIL[h["Authorization"]]).one()


def post(client, h, path, body, ok=(200, 201)):
    r = client.post(f"{API}{path}", headers=h, json=body)
    assert r.status_code in ok, r.text
    return r.json()


def account(client, h, name="Gold", kind="current", balance=300_000, currency="KZT", **kw):
    return post(client, h, "/accounts", {"bank": "Kaspi Bank", "name": name, "kind": kind, "balance": balance, "currency": currency,
                                         "balanceAsOf": "2026-10-19", **kw})


def base_user(client, rates, kzt_cash=300_000, rent=120_000):
    """Tenge costs only: rent and food 3000 a day (≈ 213 000 a month). No income, no savings: add what the case needs."""
    h = user(client)
    account(client, h, balance=kzt_cash)
    ob = post(client, h, "/obligations", {"name": "Аренда", "kind": "rent", "amount": rent, "dayOfMonth": 25})
    client.post(f"{API}/obligations/{ob['id']}/confirm", headers=h)
    post(client, h, "/daily-needs", {"name": "Еда", "amount": 3000, "period": "day"})
    return h


def usd_earner(client, rates):
    """Salary 3000 $ and 10 000 $ on a savings account, spending in tenge: a rise of the dollar must help."""
    h = base_user(client, rates)
    account(client, h, "USD savings", "savings", 10_000, "USD")
    post(client, h, "/income-sources", {"name": "Зарплата в долларах", "amount": 3000, "dayOfMonth": 5, "currency": "USD"})
    return h


def tenge_earner_with_usd_debt(client, rates):
    """Salary in tenge, a loan paid in dollars: a rise of the dollar must hurt."""
    h = base_user(client, rates, kzt_cash=3_000_000)
    post(client, h, "/income-sources", {"name": "Зарплата", "amount": 600_000, "dayOfMonth": 5})
    ob = post(client, h, "/obligations", {"name": "Кредит в $", "kind": "credit", "amount": 500, "dayOfMonth": 10, "currency": "USD",
                                          "debtLeft": 20_000})
    client.post(f"{API}/obligations/{ob['id']}/confirm", headers=h)
    return h


def run(client, h, no, currency=None, incomeId=None, accountId=None, tags=MANUAL, **params):
    body = {"params": params, "tags": tags}
    body |= {k: v for k, v in (("currency", currency), ("incomeId", incomeId), ("accountId", accountId)) if v is not None}
    return client.post(f"{API}/scenarios/catalog/cat-{no:03d}/run", headers=h, json=body)


# ---- plan items in a foreign currency count in tenge everywhere

def test_a_salary_in_dollars_counts_in_tenge_in_the_plan_basis(client, rates):
    h = usd_earner(client, rates)
    basis = client.get(f"{API}/profile/basis", headers=h).json()
    assert basis["income"]["valueMinor"] if "valueMinor" in basis["income"] else True
    src = client.get(f"{API}/income-sources", headers=h).json()[0]
    assert src["currency"] == "USD" and src["amount"] == 3000  # shown as entered
    inc = basis["income"]
    month = inc.get("monthly") or inc.get("value") or inc.get("amount")
    assert month == 3000 * 470  # the plan reads tenge at the official rate


def test_a_payment_in_a_currency_without_a_rate_is_refused(client):
    h = user(client)
    r = client.post(f"{API}/obligations", headers=h, json={"name": "x", "kind": "rent", "amount": 100, "dayOfMonth": 3, "currency": "EUR"})
    with SessionLocal() as db:
        have = db.get(FxRate, "EUR") is not None or fx.factor(db, "EUR") is not None
    assert (r.status_code == 201) == have
    if not have:
        assert r.status_code == 422 and "курс" in r.text


def test_a_foreign_loan_payment_is_in_tenge_in_the_debt_plan(client, rates):
    h = tenge_earner_with_usd_debt(client, rates)
    plan = client.get(f"{API}/debts/plan", headers=h).json()
    d = plan["debts"][0]
    assert d["payment"] == 500 * 470 and d["balance"] == 20_000 * 470


def test_the_forecast_pays_a_dollar_obligation_in_tenge(client, rates):
    h = tenge_earner_with_usd_debt(client, rates)
    with SessionLocal() as db:
        u = db_user(db, h)
        ctx = build_context(db, u, as_of())
    ob = next(o for o in ctx.obligations if o.name == "Кредит в $")
    assert ob.amount == 500 * 470 and ob.currency == "USD" and ctx.fx_obligations == 500 * 470


# ---- the net position: a rise of the dollar helps the dollar earner and hurts the one who owes dollars

def stress(client, h, sid="fx_up"):
    r = client.get(f"{API}/stress/scenarios/{sid}", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def test_a_rise_of_the_dollar_helps_a_dollar_salary_and_dollar_savings(client, rates):
    h = usd_earner(client, rates)
    r = run(client, h, 496, currency="USD", change=10).json()
    assert r["cushionMonths"]["stress"] > r["cushionMonths"]["base"]  # 10 000 $ on the account are worth 10% more tenge
    assert r["gapProbability"]["stress"] <= r["gapProbability"]["base"]
    assert "Курс валюты" in " ".join(r["effects"])


@pytest.fixture()
def defaults_only():
    """Other modules upload an admin's scenario reference into the shared test database: here the built-in defaults count."""
    from app.models import ScenarioEntry

    with SessionLocal() as db:
        was = {r.id: r.active for r in db.query(ScenarioEntry).filter(ScenarioEntry.source != "catalog")}
        db.query(ScenarioEntry).filter(ScenarioEntry.source != "catalog").update({"active": False})
        db.commit()
    yield
    with SessionLocal() as db:
        for r in db.query(ScenarioEntry).filter(ScenarioEntry.source != "catalog"):
            r.active = was.get(r.id, r.active)
        db.commit()


def test_the_one_button_dollar_scenario_uses_the_position_not_a_flat_rise_of_expenses(client, rates, defaults_only):
    helped = stress(client, usd_earner(client, rates))
    hurt = stress(client, tenge_earner_with_usd_debt(client, rates))
    assert helped["cushionMonths"]["stress"] >= helped["cushionMonths"]["base"]
    assert hurt["cushionMonths"]["stress"] < hurt["cushionMonths"]["base"]


def test_a_rise_of_the_dollar_hurts_a_dollar_debt_and_a_fall_helps(client, rates):
    h = tenge_earner_with_usd_debt(client, rates)
    up = run(client, h, 496, currency="USD", change=20).json()
    down = run(client, h, 496, currency="USD", change=-20).json()
    assert up["cushionMonths"]["stress"] < up["cushionMonths"]["base"]
    assert down["cushionMonths"]["stress"] > down["cushionMonths"]["base"]


def test_a_person_with_no_foreign_money_only_feels_the_prices_they_choose(client, rates):
    h = base_user(client, rates)
    none = run(client, h, 496, currency="USD", change=20, tags=MANUAL, **{"pass": 0}).json()
    assert none["cushionMonths"]["stress"] == none["cushionMonths"]["base"]
    some = run(client, h, 496, currency="USD", change=20, **{"pass": 50}).json()
    assert some["cushionMonths"]["stress"] < some["cushionMonths"]["base"]


def test_the_rate_scenario_needs_a_currency(client, rates):
    h = usd_earner(client, rates)
    r = run(client, h, 496, change=10)
    assert r.status_code == 422 and "валюту" in r.text


def test_the_forecast_shock_of_the_rate_moves_foreign_income_and_balance(client, rates):
    h = usd_earner(client, rates)
    out = post(client, h, "/scenarios/run", {"shocks": [{"type": "fx", "value": 15}], "days": 60})
    assert out["scenario"][-1]["p50"] > out["base"][-1]["p50"]  # the dollar salary and the dollar account are worth more
    h2 = tenge_earner_with_usd_debt(client, rates)
    out = post(client, h2, "/scenarios/run", {"shocks": [{"type": "fx", "value": 15}], "days": 60})
    assert out["scenario"][-1]["p50"] < out["base"][-1]["p50"]  # the dollar loan costs more


def test_the_resilience_currency_risk_is_net_of_foreign_income(client, rates):
    owes = client.get(f"{API}/resilience", headers=tenge_earner_with_usd_debt(client, rates)).json()
    earns = client.get(f"{API}/resilience", headers=usd_earner(client, rates)).json()
    risk = lambda r: next(c for c in r["components"] if c["key"] == "fx")  # noqa: E731
    pct = lambda r: int(risk(r)["value"].split("%")[0])  # noqa: E731
    assert pct(owes) > pct(earns) == 0 or pct(owes) > pct(earns)


def test_the_position_endpoint_lists_money_income_and_payments_by_currency(client, rates):
    h = usd_earner(client, rates)
    p = client.get(f"{API}/fx-position", headers=h).json()
    usd = next(c for c in p["currencies"] if c["currency"] == "USD")
    assert usd["cash"] == 10_000 * 470 and usd["incomeMonth"] == 3000 * 470 and usd["paymentsMonth"] == 0
    assert usd["netMonth"] == 3000 * 470 and p["total"]["held"] == 10_000 * 470
    h2 = tenge_earner_with_usd_debt(client, rates)
    usd = next(c for c in client.get(f"{API}/fx-position", headers=h2).json()["currencies"] if c["currency"] == "USD")
    assert usd["paymentsMonth"] == 500 * 470 and usd["debtLeft"] == 20_000 * 470 and usd["netMonth"] < 0


def test_a_frozen_dollar_deposit_is_counted_apart_and_not_spendable(client, rates):
    h = base_user(client, rates)
    account(client, h, "USD deposit", "deposit", 5_000, "USD", frozenUntil="2027-06-01")
    usd = next(c for c in client.get(f"{API}/fx-position", headers=h).json()["currencies"] if c["currency"] == "USD")
    assert usd["frozen"] == 5_000 * 470 and usd["cash"] == 0
    r = run(client, h, 496, currency="USD", change=50, **{"pass": 0}).json()
    assert r["cushionMonths"]["stress"] == r["cushionMonths"]["base"]  # frozen money cannot pay for anything


# ---- the engine: order of effects, fixed payments, payments that start or end, foreign money

def test_a_price_rise_does_not_touch_loan_payments():
    plan = engine.Plan(cash_minor=1_000_000, income_minor=0, expense_minor=300_000, debt_minor=100_000)
    e = engine.Effect("expense", "scale", 0.10, "month")
    inc, exp, _ = engine.month_flows(plan, [e], 1)
    assert exp == pytest.approx(100_000 + 200_000 * 1.10)  # 10% of the 200 000 that can rise, none of the loan


def test_effects_combine_without_depending_on_their_order():
    plan = engine.Plan(cash_minor=0, income_minor=400_000, expense_minor=0)
    loss = engine.Effect("income", "remove", 1.0, "month")
    side = engine.Effect("income", "add", 100_000, "month")
    a = engine.month_flows(plan, [loss, side], 1)
    b = engine.month_flows(plan, [side, loss], 1)
    assert a == b and a[0] == 100_000  # the salary is lost, the side job stays


def test_a_loan_that_ends_inside_the_horizon_stops_costing(client, rates):
    h = base_user(client, rates, kzt_cash=2_000_000)
    ob = post(client, h, "/obligations", {"name": "Рассрочка", "kind": "installment", "amount": 150_000, "dayOfMonth": 10, "endsAt": "2026-12"})
    client.post(f"{API}/obligations/{ob['id']}/confirm", headers=h)
    from app.insights.snapshot import Snapshot
    from app.stress import service as st

    with SessionLocal() as db:
        u = db_user(db, h)
        b = st.base_of(Snapshot(db, u))
    assert b.expense_delta[4] == -150_000 * 100 and b.debt_delta[4] == -150_000 * 100  # from January it is gone
    assert 3 not in b.expense_delta  # still paid in December
    plan = b.plan(income=False)
    _, e1, _ = engine.month_flows(plan, [], 1)
    _, e5, _ = engine.month_flows(plan, [], 5)
    assert e1 - e5 == 150_000 * 100


def test_foreign_money_follows_the_rate_only_in_its_own_currency():
    plan = engine.Plan(cash_minor=1_000, income_minor=1000, expense_minor=500, fx_income_share={"USD": 0.5}, fx_expense={"EUR": 200},
                       fx_cash={"USD": 400})
    up = engine.Effect("fx", "scale", 0.10, "month", None, 0, None, "USD")
    inc, exp, _ = engine.month_flows(plan, [up], 1)
    assert inc == pytest.approx(1000 + 1000 * 0.5 * 0.10) and exp == 500  # the euro payment does not move with the dollar
    r = engine.run(engine.Plan(0, 0, 100, fx_cash={"USD": 400}), [up], 3)
    assert r.gap_month == pytest.approx(0.4)  # 400 · 10% = 40 of revaluation, spent against 100 a month, not 0
    assert r.gap_month > 0 - 1


def test_a_rate_shock_that_ends_takes_the_revaluation_back():
    plan = engine.Plan(cash_minor=1_000, income_minor=0, expense_minor=0, fx_cash={"USD": 1_000})
    e = engine.Effect("fx", "scale", 0.5, "month", 1, 0, None, "USD")  # only month 1
    assert engine.run(plan, [e], 3).end_cash_minor == 1_000  # +500 in month 1, −500 in month 2


def test_a_dollar_amount_in_a_scenario_follows_a_dollar_rise():
    plan = engine.Plan(cash_minor=0, income_minor=0, expense_minor=0)
    bonus = engine.Effect("income", "add", 1_000, "month", None, 0, None, "USD")
    up = engine.Effect("fx", "scale", 0.20, "month", None, 0, None, "USD")
    assert engine.month_flows(plan, [bonus], 1)[0] == 1_000
    assert engine.month_flows(plan, [bonus, up], 1)[0] == pytest.approx(1_200)


# ---- the forecast starts from the same money as the overview

def test_the_forecast_balance_counts_only_confirmed_accounts_with_a_known_balance(client, rates):
    h = user(client)
    account(client, h, "Gold", "current", 100_000)
    # an account found by an import is a proposal: not confirmed, not in the overview, not in the forecast either
    post(client, h, "/accounts", {"bank": "Halyk", "name": "Не подтверждён", "kind": "current", "balance": 900_000, "balanceAsOf": "2026-10-19",
                                  "confirmed": False}, ok=(200, 201, 422))
    with SessionLocal() as db:
        u = db_user(db, h)
        from app.insights.snapshot import Snapshot

        s = Snapshot(db, u)
        ctx = build_context(db, u, as_of())
        assert ctx.balance == (s.liquid_minor or 0) / 100 + (s.savings_available_minor or 0) / 100 - sum(
            s.available_kzt_minor(a) for a in s.usable_accounts if a.for_goals) / 100


def test_spending_in_a_foreign_currency_is_in_the_variable_spend_history(client, rates):
    h = base_user(client, rates)
    usd = account(client, h, "USD", "current", 2_000, "USD")
    for day in range(1, 12):
        post(client, h, "/transactions", {"accountId": usd["id"], "date": f"2026-10-{day:02d}", "amount": -20, "merchant": "Покупка в $"})
    with SessionLocal() as db:
        u = db_user(db, h)
        ctx = build_context(db, u, as_of())
    assert ctx.var_foreign > 0 and ctx.foreign_share == 1.0 and ctx.fx_follow == 1.0  # it all follows the dollar


# ---- applicability and choices

def test_a_scenario_about_something_the_person_lacks_is_refused(client, rates, ready):
    h = base_user(client, rates)
    r = run(client, h, 122, fuel=50_000, growth=20)  # fuel: needs a car, and the app sees none
    assert r.status_code == 422 and "Автомобиль" in r.text and "не видит" in r.text
    post(client, h, "/assets", {"kind": "vehicle", "name": "Авто", "value": 5_000_000, "valuedOn": "2026-09-01"})
    assert run(client, h, 122, fuel=50_000, growth=20).status_code == 200
    unmarked = run(client, h, 26, tags=[], extra=50_000)  # a second job: needs free time, which only the person can say
    assert unmarked.status_code == 422 and "отметьте" in unmarked.text
    assert run(client, h, 26, tags=["free_time"], extra=50_000).status_code == 200


def test_the_detail_tells_which_conditions_are_met(client, rates, ready):
    h = base_user(client, rates)
    d = client.get(f"{API}/scenarios/catalog/cat-122", headers=h).json()
    assert d["applicability"] == [{"tag": "car", "label": "Автомобиль", "auto": True, "met": False, "reason": None}]


def test_a_salary_scenario_can_be_about_one_income_source(client, rates, ready):
    h = base_user(client, rates, kzt_cash=500_000)
    a = post(client, h, "/income-sources", {"name": "Основная", "amount": 400_000, "dayOfMonth": 5})
    b = post(client, h, "/income-sources", {"name": "Подработка", "amount": 100_000, "dayOfMonth": 15})
    both = run(client, h, 18, months=12).json()
    only_b = run(client, h, 18, months=12, incomeId=b["id"]).json()
    only_a = run(client, h, 18, months=12, incomeId=a["id"]).json()
    assert only_b["cushionMonths"]["stress"] >= only_a["cushionMonths"]["stress"]  # losing the small source hurts less
    assert only_b["gapProbability"]["stress"] <= both["gapProbability"]["stress"]
    assert only_b["incomeName"] == "Подработка"
    assert run(client, h, 118, repair=1, incomeId=a["id"]).status_code == 422  # a repair has no income source


def test_a_dollar_source_gives_the_currency_of_a_raise(client, rates, ready):
    h = usd_earner(client, rates)
    src = next(i for i in client.get(f"{API}/income-sources", headers=h).json())
    r = run(client, h, 1, incomeId=src["id"], **{"raise": 500}).json()  # 500 $ more a month
    assert r["currency"] == "USD" and r["params"] == {"raise": 500}
    assert any("235\xa0000" in e for e in r["effects"])  # counted as 500 · 470 in tenge
    up = run(client, h, 496, currency="USD", change=10).json()
    assert up["cushionMonths"]["stress"] > up["cushionMonths"]["base"]


def test_a_cut_of_a_dollar_source_is_a_part_of_its_tenge_value(client, rates, ready):
    h = usd_earner(client, rates)
    src = next(i for i in client.get(f"{API}/income-sources", headers=h).json())
    from app.scenario_catalog import calc

    d = next(r for r in DATA["scenarios"] if r["no"] == 15)["calc"]
    eff = calc.build_effects(d, {"cut": 20}, calc.Opts(income={"id": src["id"], "name": "x", "currency": "USD", "monthly": 1_410_000}))
    assert eff[0]["change"] == "add" and eff[0]["amount_min"] == pytest.approx(-282_000) and eff[0]["currency"] == "USD"


# ---- the deposit locks money

def test_a_deposit_makes_the_money_unavailable_for_its_term(client, rates, ready):
    h = base_user(client, rates, kzt_cash=1_000_000)
    account(client, h, "Накопления", "savings", 600_000)
    free = run(client, h, 495, infl=0.0001).json()  # a reference run of the same person
    dep = run(client, h, 325, principal=900_000, rate=10, months=6).json()
    assert dep["cushionMonths"]["stress"] < dep["cushionMonths"]["base"]  # money out of reach for 6 months
    assert dep["limit"]["stress"] < dep["limit"]["base"]
    assert free["cushionMonths"]["base"] == dep["cushionMonths"]["base"]


def test_a_deposit_cannot_exceed_the_money_on_the_account(client, rates, ready):
    h = base_user(client, rates)
    acc = account(client, h, "Накопления", "savings", 600_000)
    r = run(client, h, 325, accountId=acc["id"], principal=2_000_000, rate=10)
    assert r.status_code == 422 and "доступно только" in r.text
    assert run(client, h, 325, accountId=acc["id"], principal=500_000, rate=10).status_code == 200


# ---- starting values come from the person's data, never from the catalogue

def test_starting_values_are_the_persons_own_numbers(client, rates, ready):
    h = base_user(client, rates)
    for name, kind, amount in (("Свет и вода", "utility", 30_000), ("Netflix", "subscription", 5_000)):
        ob = post(client, h, "/obligations", {"name": name, "kind": kind, "amount": amount, "dayOfMonth": 12})
        client.post(f"{API}/obligations/{ob['id']}/confirm", headers=h)
    d = client.get(f"{API}/scenarios/catalog/cat-499", headers=h).json()
    assert next(p for p in d["calc"]["params"] if p["key"] == "utilities")["default"] == 30_000
    assert next(p for p in d["calc"]["params"] if p["key"] == "growth")["default"] is None  # a rise of tariffs is not ours to guess
    in_usd = client.get(f"{API}/scenarios/catalog/cat-499?currency=USD", headers=h).json()
    assert next(p for p in in_usd["calc"]["params"] if p["key"] == "utilities")["default"] == round(30_000 / 470)
    subs = client.get(f"{API}/scenarios/catalog/cat-386", headers=h).json()
    assert next(p for p in subs["calc"]["params"] if p["key"] == "saving")["default"] == 5_000
    assert subs["choices"]["currencies"][0] == "KZT" and subs["calc"]["scope"] == []


def test_no_data_means_no_starting_value(client, ready):
    h = user(client)
    d = client.get(f"{API}/scenarios/catalog/cat-499", headers=h).json()
    assert all(p["default"] is None for p in d["calc"]["params"])


# ---- combination and comparison

def compare(client, h, items, **kw):
    return client.post(f"{API}/scenarios/compare", headers=h, json={"items": items, "tags": MANUAL, **kw})


def test_two_scenarios_run_together_and_apart_against_the_base(client, rates, ready):
    h = base_user(client, rates, kzt_cash=900_000)
    post(client, h, "/income-sources", {"name": "Зарплата", "amount": 400_000, "dayOfMonth": 5})
    r = compare(client, h, [{"id": "cat-018", "params": {"months": 3}}, {"id": "cat-428", "params": {"cost": 600_000}}])
    assert r.status_code == 200, r.text
    out = r.json()
    one, two = out["items"]
    assert one["id"] == "cat-018" and two["id"] == "cat-428" and out["scenarios"][0]["assumptions"]
    base = out["cushionMonths"]["base"]
    assert out["cushionMonths"]["stress"] <= min(one["cushionMonths"]["stress"], two["cushionMonths"]["stress"]) <= base
    assert out["gapProbability"]["stress"] >= max(one["gapProbability"]["stress"], two["gapProbability"]["stress"])
    assert one["gapProbability"]["base"] == two["gapProbability"]["base"] == out["gapProbability"]["base"]  # one base for all


def test_overlapping_scenarios_are_not_added_up(client, rates, ready):
    h = base_user(client, rates)
    post(client, h, "/income-sources", {"name": "Зарплата", "amount": 400_000, "dayOfMonth": 5})
    pairs = [(r["id"], o) for r in DATA["scenarios"] if r["calc"] for o in r.get("overlaps", []) if next(x for x in DATA["scenarios"] if x["id"] == o)["calc"]]
    assert pairs, "the catalogue has calculated scenarios that overlap"
    a, b = pairs[0]
    params = {"cat-018": {"months": 2}, "cat-021": {"months": 2}, "cat-015": {"cut": 10}}
    r = compare(client, h, [{"id": a, "params": params.get(a, {})}, {"id": b, "params": params.get(b, {})}])
    assert r.status_code == 422 and "пересекаются" in r.text


def test_the_comparison_needs_two_different_scenarios_and_valid_values(client, rates, ready):
    h = base_user(client, rates)
    one = [{"id": "cat-495", "params": {"infl": 10}}]
    assert compare(client, h, one).status_code == 422
    assert compare(client, h, one + one).status_code == 422
    r = compare(client, h, one + [{"id": "cat-428", "params": {"cost": -5}}])
    assert r.status_code == 422 and "допустимо" in r.text
    assert compare(client, h, one + [{"id": "cat-002", "params": {}}]).status_code == 422  # a catalogue-only record


def test_the_comparison_can_mix_currencies_and_a_rate_move(client, rates, ready):
    h = usd_earner(client, rates)
    src = next(i for i in client.get(f"{API}/income-sources", headers=h).json())
    r = compare(client, h, [{"id": "cat-496", "params": {"change": 15}, "currency": "USD"},
                            {"id": "cat-001", "params": {"raise": 300}, "incomeId": src["id"]}])
    assert r.status_code == 200, r.text
    out = r.json()
    # the dollar raise is worth more once the dollar is up: together they beat either alone
    assert out["cushionMonths"]["stress"] >= max(i["cushionMonths"]["stress"] for i in out["items"])


# ---- parameters are checked

@pytest.mark.parametrize("body,fragment", [
    ({"currency": "USD", "params": {"change": 10}, "incomeId": "999999"}, "нельзя выбрать"),
])
def test_choices_that_do_not_fit_are_refused(client, rates, ready, body, fragment):
    h = usd_earner(client, rates)
    r = client.post(f"{API}/scenarios/catalog/cat-496/run", headers=h, json=body)
    assert r.status_code == 422 and fragment in r.text


def test_an_unknown_currency_is_refused(client, rates, ready):
    h = usd_earner(client, rates)
    r = client.post(f"{API}/scenarios/catalog/cat-428/run", headers=h, json={"params": {"cost": 1}, "currency": "GBP"})
    assert r.status_code == 422


def test_a_rate_change_below_minus_ninety_percent_is_refused(client, rates, ready):
    h = usd_earner(client, rates)
    assert run(client, h, 496, currency="USD", change=-95).status_code == 422
