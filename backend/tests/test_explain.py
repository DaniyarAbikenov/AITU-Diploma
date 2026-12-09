"""«Откуда это число»: a trace must agree with the figure on the screen (fresh user, as of 2026-10-20)."""
import uuid

import pytest

from app.services.safe_to_spend import safe_daily, tightest_day
from tests.conftest import API


def register(client):
    r = client.post(f"{API}/auth/register", json={"email": f"ex-{uuid.uuid4().hex[:8]}@example.com",
                                                 "password": "secret-test-12", "name": "Тест"})
    return {"Authorization": f"Bearer {r.cookies['session']}"}


@pytest.fixture()
def h(client):
    return register(client)


def post(client, h, path, body):
    r = client.post(f"{API}{path}", headers=h, json=body)
    assert r.status_code in (200, 201), r.text
    return r.json()


def account(client, h, name="Gold", kind="current", balance=300_000):
    return post(client, h, "/accounts", {"bank": "Kaspi Bank", "name": name, "kind": kind, "balance": balance,
                                         "balanceAsOf": "2026-10-19"})


def explain(client, h, number, ref=None):
    r = client.get(f"{API}/explain/{number}", headers=h, params={"ref": ref} if ref else {})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture()
def full(client, h):
    cur, sav = account(client, h), account(client, h, "Накопления", "savings", 600_000)
    post(client, h, "/income-sources", {"name": "Зарплата", "amount": 400_000, "dayOfMonth": 5})
    ob = post(client, h, "/obligations", {"name": "Аренда", "kind": "rent", "amount": 120_000, "dayOfMonth": 25})
    client.post(f"{API}/obligations/{ob['id']}/confirm", headers=h)
    post(client, h, "/daily-needs", {"name": "Еда", "amount": 3000, "period": "day"})
    return cur, sav, ob


def test_registry_lists_every_number_without_user_data(client, h):
    r = client.get(f"{API}/explain", headers=h).json()
    ids = {n["id"] for n in r["numbers"]}
    assert {"safe_daily", "account_balance", "reserve_days", "goal_saved"} <= ids
    assert all(n["formula"] and n["sources"] for n in r["numbers"]) and r["calcVersion"]


def test_unknown_number_and_missing_ref(client, h):
    assert client.get(f"{API}/explain/nothing", headers=h).status_code == 404
    assert client.get(f"{API}/explain/account_balance", headers=h).status_code == 422
    assert client.get(f"{API}/explain/safe_daily").status_code == 401


def test_safe_daily_trace_equals_the_limit_on_the_screen(client, h, full):
    t = explain(client, h, "safe_daily")
    assert t["value"] == client.get(f"{API}/money-plan", headers=h).json()["plan"]["safeDaily"] > 0
    by = {x["key"]: x for x in t["inputs"]}
    assert by["liquid"]["amount"] == 300_000 and by["liquid"]["items"][0]["ref"]["type"] == "account"
    assert by["payments"]["items"][0]["label"] == "Аренда" and by["payments"]["items"][0]["ref"]["type"] == "obligation"
    assert by["needs"]["amount"] > 0
    assert t["steps"][0]["amount"] == by["liquid"]["amount"] - by["held"]["amount"]


def test_tightest_day_and_safe_daily_agree():
    due = [0, 90_000_00, 0, 0]  # the 10 000 left after day 2 must last to day 4: the later day is the tighter one
    assert tightest_day(100_000_00, due) == (3, 10_000_00)
    assert safe_daily(100_000_00, due)[0] == 2_500_00
    ten = [0, 90_000_00] + [0] * 8  # the spec's control example: 100 000, 90 000 on day 2, ten days → 1 000
    assert tightest_day(100_000_00, ten) == (9, 10_000_00) and safe_daily(100_000_00, ten)[0] == 1_000_00
    assert tightest_day(0, []) is None


def test_safe_daily_without_accounts_says_what_is_missing(client, h):
    t = explain(client, h, "safe_daily")
    assert t["value"] is None and t["missing"] == ["accounts"] and t["how"]


def test_account_balance_adds_manual_operations_after_the_known_balance(client, h, full):
    cur = full[0]
    post(client, h, "/transactions", {"accountId": cur["id"], "amount": -1000, "date": "2026-10-20", "merchant": "Кофе",
                                      "kind": "expense"})
    t = explain(client, h, "account_balance", cur["id"])
    now = next(a for a in client.get(f"{API}/accounts", headers=h).json() if a["id"] == cur["id"])["currentBalance"]
    assert t["value"] == now == 299_000 and t["subject"].endswith("Gold")
    manual = next(x for x in t["inputs"] if x["key"] == "manual")
    assert manual["items"][0]["label"] == "Кофе" and manual["items"][0]["ref"]["type"] == "transaction"


def test_account_of_another_user_is_not_found(client, h, full):
    r = client.get(f"{API}/explain/account_balance", headers=register(client), params={"ref": full[0]["id"]})
    assert r.status_code == 404


def test_reserve_days_matches_the_formula_and_the_profile_base(client, h, full):
    t = explain(client, h, "reserve_days")
    essential = client.get(f"{API}/me", headers=h).json()["essentialExpenses"]
    assert essential and t["value"] == int(600_000 * 30 // essential)
    assert {x["key"] for x in t["inputs"]} == {"savings", "essential"}


def test_reserve_days_missing_inputs(client, h):
    account(client, h)
    assert explain(client, h, "reserve_days")["missing"] == ["savings", "needs"]


def test_goal_trace_lists_the_start_and_each_contribution(client, h, full):
    cur, sav, _ = full
    post(client, h, "/goals", {"name": "Отпуск", "target": 300_000, "saved": 10_000, "monthly": 30_000, "deadline": "2027-06"})
    g = client.get(f"{API}/goals", headers=h).json()[-1]
    post(client, h, "/transfers", {"fromAccountId": cur["id"], "toAccountId": sav["id"], "amount": 40_000,
                                   "date": "2026-10-19", "goalId": g["id"], "requestId": uuid.uuid4().hex})
    t = explain(client, h, "goal_saved", g["id"])
    assert t["value"] == 50_000 == client.get(f"{API}/goals", headers=h).json()[-1]["saved"]
    by = {x["key"]: x for x in t["inputs"]}
    assert by["initial"]["amount"] == 10_000 and by["contributions"]["items"][0]["amount"] == 40_000
    assert by["contributions"]["items"][0]["ref"]["type"] == "transaction"
