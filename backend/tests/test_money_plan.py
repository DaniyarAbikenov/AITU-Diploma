"""Everyday needs, the set-aside suggestion and payout rules (synthetic data, tests run on 2026-10-20)."""
import uuid

import pytest

from app.core.db import SessionLocal
from app.models import Account, AllocationRule, AmountRule, DailyNeed, IncomeAllocation, InsightState, User
from tests.conftest import API


@pytest.fixture()
def h(client):
    r = client.post(f"{API}/auth/register", json={"email": f"mp-{uuid.uuid4().hex[:8]}@example.com",
                                                 "password": "secret-test-12", "name": "Тест"})
    return {"Authorization": f"Bearer {r.cookies['session']}"}


def acc(client, h, name="Gold", balance=100_000, **kw):
    r = client.post(f"{API}/accounts", headers=h, json={"bank": "Kaspi Bank", "name": name, "kind": "current",
                                                       "balance": balance, "balanceAsOf": "2026-10-19", **kw})
    assert r.status_code == 201, r.text
    return r.json()


def income(client, h, day, amount, low=None):
    client.post(f"{API}/income-sources", headers=h, json={"name": "Зарплата", "amount": amount, "amountMin": low, "dayOfMonth": day})


def need(client, h, amount=5000, **kw):
    assert client.post(f"{API}/daily-needs", headers=h, json={"name": "Еда", "amount": amount, **kw}).status_code == 201


def plan(client, h):
    return client.get(f"{API}/money-plan", headers=h).json()


def test_account_named_as_a_sole_proprietor_is_an_ordinary_personal_account(client, h):
    """The product is for individuals: nothing is excluded by the account name."""
    acc(client, h)
    ip = acc(client, h, "ИП Тест", 900_000)
    assert "perimeter" not in ip and plan(client, h)["liquid"] == 1_000_000
    client.patch(f"{API}/accounts/{ip['id']}", headers=h, json={"perimeter": "business"})  # unknown field: ignored
    assert plan(client, h)["liquid"] == 1_000_000
    legs = client.post(f"{API}/transfers", headers=h, json={"fromAccountId": ip["id"], "toAccountId": acc(client, h, "Мой", 0)["id"],
                       "amount": 50_000, "date": "2026-10-20", "requestId": "own-000001"}).json()
    assert {t["kind"] for t in legs} == {"transfer_own"}


def test_need_per_day_and_per_month_convert_by_the_days_of_the_month(client, h):
    need(client, h, 5000)
    need(client, h, 62_000, period="month")
    assert [(n["perDay"], n["perMonth"]) for n in plan(client, h)["needs"]] == [(5000, 155_000), (2000, 62_000)]  # 31 days


def test_database_with_the_former_perimeter_column_still_works():
    """The column was shipped once and is left in place: inserting without it must not fail."""
    from sqlalchemy import create_engine, text

    from app.core.db import Base
    from app.core.migrate import add_missing_columns
    e = create_engine("sqlite://")
    Base.metadata.create_all(e)
    with e.begin() as c:
        c.execute(text("ALTER TABLE accounts ADD COLUMN perimeter VARCHAR(10) DEFAULT 'personal' NOT NULL"))
    assert add_missing_columns(e) == []
    with e.begin() as c:
        c.execute(Account.__table__.insert().values(user_id=1, bank="Kaspi", name="ИП", currency="KZT"))
        assert c.execute(text("SELECT count(*) FROM accounts")).scalar() == 1


def test_needs_reduce_the_limit_and_are_not_deducted_twice(client, h):
    acc(client, h, balance=240_000)
    income(client, h, 1, 400_000)  # horizon 20–31 October: 12 days
    assert plan(client, h)["plan"]["limitDaily"] == 20_000 and plan(client, h)["needToday"] is None
    need(client, h)
    p = plan(client, h)["plan"]
    assert p["needs"] == 60_000 and p["safeDaily"] == 15_000
    need(client, h, 31_000, period="month")  # 1 000 a day in October
    assert plan(client, h)["plan"]["needs"] == 72_000
    ob = client.post(f"{API}/obligations", headers=h, json={"name": "Питание", "kind": "utility", "amount": 100_000, "dayOfMonth": 25}).json()
    n = plan(client, h)["needs"][0]
    client.put(f"{API}/daily-needs/{n['id']}", headers=h, json={"name": "Еда", "amount": 5000, "coveredBy": f"ob_{ob['id']}"})
    assert plan(client, h)["plan"]["needs"] == 12_000  # food is already that payment
    client.delete(f"{API}/obligations/{ob['id']}", headers=h)
    assert plan(client, h)["plan"]["needs"] == 72_000  # the payment is gone: the need counts again


def test_deficit_is_shown_and_the_limit_is_zero(client, h):
    acc(client, h, balance=30_000)
    income(client, h, 1, 400_000)
    need(client, h)
    p = plan(client, h)["plan"]
    assert p["safeDaily"] == 0 and p["deficit"] == 30_000


def test_set_aside_needs_inputs_and_never_exceeds_the_lowest_balance(client, h):
    acc(client, h, balance=500_000)
    assert plan(client, h)["setAside"]["amount"] is None
    assert plan(client, h)["setAside"]["missing"] == ["needs", "income"]
    need(client, h, 10_000)
    income(client, h, 1, 400_000, low=300_000)
    a = plan(client, h)["setAside"]  # 20 Oct–1 Nov, 13 days before the money can be used: 500 000 − 130 000
    assert a["free"] == 370_000 and a["amount"] == 0 and a["hasTargets"] is False
    client.post(f"{API}/goals", headers=h, json={"name": "Машина", "target": 300_000, "saved": 0, "monthly": 0, "deadline": "2028-01"})
    client.post(f"{API}/goals", headers=h, json={"name": "Магистратура", "target": 200_000, "saved": 50_000, "monthly": 0, "deadline": "2027-09"})
    a = plan(client, h)["setAside"]
    assert [(x["name"], x["amount"]) for x in a["items"]] == [("Магистратура", 150_000), ("Машина", 220_000)]
    assert a["amount"] == 370_000  # goals ask 450 000: not more than is free
    client.post(f"{API}/planned-payments", headers=h, json={"name": "Курс", "amount": 400_000, "dueOn": "2026-10-25"})
    assert plan(client, h)["setAside"]["amount"] == 0


def test_payout_rules_proposal_confirm_protects_done_releases(client, h):
    a = acc(client, h, balance=100_000)
    client.post(f"{API}/goals", headers=h, json={"name": "Машина", "target": 30_000, "saved": 0, "monthly": 0, "deadline": "2028-01"})
    assert client.get(f"{API}/allocation-rules", headers=h).json() == []  # no imposed defaults
    tx = client.post(f"{API}/transactions", headers=h, json={"accountId": a["id"], "date": "2026-10-20", "amount": 400_000,
                                                            "merchant": "ЗП", "kind": "income_salary"}).json()
    assert client.get(f"{API}/income-allocations", headers=h).json()["proposals"] == []
    rules = [{"name": "Налог", "kind": "tax", "mode": "percent", "value": 3}, {"name": "Цели", "kind": "goals", "mode": "fixed", "value": 50_000}]
    assert client.put(f"{API}/allocation-rules", headers=h, json=rules).json() == rules
    p = client.get(f"{API}/income-allocations", headers=h).json()["proposals"][0]
    assert [(x["name"], x["amount"]) for x in p["items"]] == [("Налог", 12_000), ("Машина", 30_000)]  # the goal needs only 30 000
    assert p["left"] == 358_000 and plan(client, h)["protected"] == 0
    url = f"{API}/income-allocations/{tx['id']}"
    assert client.post(url, headers=h, json={"action": "confirm"}).status_code == 200
    assert client.post(url, headers=h, json={"action": "confirm"}).status_code == 409
    assert plan(client, h)["protected"] == 42_000
    assert len(client.get(f"{API}/transactions", headers=h).json()) == 1  # nothing was moved
    client.post(url, headers=h, json={"action": "done"})
    assert plan(client, h)["protected"] == 0
    bad = [{"name": "x", "kind": "tax", "mode": "percent", "value": 60}] * 2
    assert client.put(f"{API}/allocation-rules", headers=h, json=bad).status_code == 422


def test_other_users_are_not_reachable(client, h):
    need(client, h)
    nid = plan(client, h)["needs"][0]["id"]
    r = client.post(f"{API}/auth/register", json={"email": f"mp-{uuid.uuid4().hex[:8]}@example.com", "password": "secret-test-12", "name": "x"})
    o = {"Authorization": f"Bearer {r.cookies['session']}"}
    assert client.delete(f"{API}/daily-needs/{nid}", headers=o).status_code == 404
    assert client.put(f"{API}/daily-needs/{nid}", headers=o, json={"name": "x", "amount": 1}).status_code == 404


def test_erasure_removes_rules_needs_and_insight_states(client, h):
    uid = int(client.get(f"{API}/me", headers=h).json()["id"])
    need(client, h)
    client.put(f"{API}/allocation-rules", headers=h, json=[{"name": "x", "kind": "tax", "mode": "percent", "value": 3}])
    ob = client.post(f"{API}/obligations", headers=h, json={"name": "Еда", "kind": "utility", "amount": 1, "dayOfMonth": 1}).json()
    client.put(f"{API}/rules/obligation/{ob['id']}", headers=h, json={"kind": "per_day", "params": {"perDay": 5000}})
    key = client.get(f"{API}/insights/smart?surface=all", headers=h).json()[0]["key"]
    client.post(f"{API}/insights/smart/hide", headers=h, json={"key": key})
    with SessionLocal() as db:
        assert db.query(AmountRule).filter(AmountRule.user_id == uid).count() == 1
    client.delete(f"{API}/me", headers=h)
    with SessionLocal() as db:
        assert db.get(User, uid) is not None
        for m in (DailyNeed, AllocationRule, AmountRule, InsightState, IncomeAllocation):
            assert db.query(m).filter(m.user_id == uid).count() == 0, m


def test_a_planned_income_is_counted_from_the_day_after_it_comes(client, h, no_estimated_needs):
    """30 000 on hand, rent 100 000 on the 25th, a confirmed payout on 1 November, a planned side job before the rent."""
    acc(client, h, balance=30_000)
    income(client, h, 1, 400_000)
    client.post(f"{API}/obligations", headers=h, json={"name": "Аренда", "kind": "rent", "amount": 100_000, "dayOfMonth": 25})
    before = plan(client, h)
    assert before["plan"]["deficit"] == 70_000 and before["expected"] == {"deficit": 70_000, "items": []}
    add = {"name": "Подработка", "direction": "income", "amount": 90_000, "minimum": 90_000}
    item = client.post(f"{API}/planned-payments", headers=h, json={**add, "dueOn": "2026-10-23"}).json()
    got = plan(client, h)
    assert (got["plan"]["until"], got["plan"]["days"]) == (before["plan"]["until"], before["plan"]["days"])
    assert got["plan"]["deficit"] == 0 and got["plan"]["limitDaily"] > 0 and got["plan"]["committed"] == 100_000
    assert got["expected"]["deficit"] == 0 and got["expected"]["items"][0]["date"] == "2026-10-23"
    client.patch(f"{API}/planned-payments/{item['id']}", headers=h, json={"dueOn": "2026-10-25"})
    assert plan(client, h)["plan"]["deficit"] == 70_000  # same day: the payment comes first
    client.patch(f"{API}/planned-payments/{item['id']}", headers=h, json={"dueOn": "2026-10-23", "amount": 50_000, "minimum": 50_000})
    assert plan(client, h)["plan"]["deficit"] == 20_000


def test_the_limit_explains_itself_with_the_planned_income_and_the_tightest_day(client, h, no_estimated_needs):
    """The overview's «Свободно сверх нужд» window adds the rows up: accounts − payments − needs + planned income is what
    is left, and the limit is the money of the tightest day ÷ its number. A planned income that has not come is listed."""
    acc(client, h, balance=30_000)
    income(client, h, 1, 400_000)
    client.post(f"{API}/obligations", headers=h, json={"name": "Аренда", "kind": "rent", "amount": 100_000, "dayOfMonth": 25})
    assert plan(client, h)["plan"]["incoming"] == []
    add = {"name": "Подработка", "direction": "income", "amount": 90_000, "minimum": 90_000, "dueOn": "2026-10-23"}
    assert client.post(f"{API}/planned-payments", headers=h, json=add).status_code == 201
    p = plan(client, h)["plan"]
    assert p["incoming"] == [{"date": "2026-10-23", "amount": 90_000}]
    assert p["tightDay"] >= 1 and p["freeDaily"] == max(0, p["tightLeft"] // p["tightDay"])
    # the whole horizon closes at accounts − payments − needs + income, and the tightest day is never above it
    assert p["tightLeft"] / p["tightDay"] <= (30_000 - p["committed"] - p["needs"] + 90_000) / p["days"] + 1


def test_payout_due_today_is_awaited_until_an_income_operation_arrives(client, h, no_estimated_needs):
    """Tests run on 20 October: a payout of the 20th is neither on the accounts nor inside the horizon."""
    a = acc(client, h, balance=30_000, balanceAsOf="2026-10-19")
    income(client, h, 20, 300_000, low=200_000)
    client.post(f"{API}/obligations", headers=h, json={"name": "Аренда", "kind": "rent", "amount": 100_000, "dayOfMonth": 25})
    before = plan(client, h)
    assert before["plan"]["deficit"] == 70_000 and before["plan"]["until"] == "2026-11-19"
    assert before["expected"]["deficit"] == 0
    assert [(x["type"], x["date"], x["amount"]) for x in before["expected"]["items"]] == [("due", "2026-10-20", 200_000)]

    def op(amount, name):
        r = client.post(f"{API}/transactions", headers=h, json={"accountId": a["id"], "date": "2026-10-20", "amount": amount,
                                                              "merchant": name, "kind": "income_salary"})
        assert r.status_code == 201, r.text

    op(5_000, "Кэшбэк")  # too small and another name: not this payout
    assert plan(client, h)["expected"]["items"]
    op(90_000, "Зарплата")  # less than expected, confirmed by name
    after = plan(client, h)
    assert after["expected"]["items"] == [] and after["plan"]["deficit"] == 0 and after["liquid"] == 125_000


def test_a_picked_income_operation_settles_the_awaited_payout_and_is_listed_on_it(client, h):
    """The user links the operation that is the payout: no name or amount guess is needed, and the link is kept."""
    a = acc(client, h, balance=30_000, balanceAsOf="2026-10-17")
    income(client, h, 20, 300_000, low=200_000)
    src = client.get(f"{API}/income-sources", headers=h).json()[0]
    assert src["receipts"] == []
    r = client.post(f"{API}/transactions", headers=h, json={"accountId": a["id"], "date": "2026-10-18", "amount": 50_000,
                                                          "merchant": "ТОО Ромашка", "kind": "income"})
    tx = r.json()["id"]
    assert plan(client, h)["expected"]["items"][0]["type"] == "due"  # another name and less than half: not guessed

    found = client.get(f"{API}/income-sources/{src['id']}/receipt-candidates?q=ромаш", headers=h).json()
    assert found["total"] == 1 and found["items"][0]["transactionId"] == tx and not found["items"][0]["linked"]
    r = client.post(f"{API}/income-sources/{src['id']}/receipts", headers=h, json={"transactionId": tx})
    assert r.status_code == 201, r.text
    assert [(x["transactionId"], x["period"], x["amount"]) for x in r.json()["receipts"]] == [(tx, "2026-10-20", 50_000)]
    assert plan(client, h)["expected"]["items"] == []
    assert client.get(f"{API}/income-sources/{src['id']}/receipt-candidates", headers=h).json()["items"][0]["linked"]

    # an expense or a cancelled operation is not a payout
    spent = client.post(f"{API}/transactions", headers=h, json={"accountId": a["id"], "date": "2026-10-18", "amount": -1_000,
                                                              "merchant": "Магазин"}).json()["id"]
    assert client.post(f"{API}/income-sources/{src['id']}/receipts", headers=h, json={"transactionId": spent}).status_code == 422
    assert client.post(f"{API}/income-sources/{src['id']}/receipts", headers=h,
                       json={"transactionId": tx, "period": "2026-06-20"}).status_code == 422

    # unlinking brings the question back; a cancelled operation stops counting at once
    r = client.delete(f"{API}/income-sources/{src['id']}/receipts/{tx}", headers=h)
    assert r.status_code == 200 and r.json()["receipts"] == []
    assert plan(client, h)["expected"]["items"]
    client.post(f"{API}/income-sources/{src['id']}/receipts", headers=h, json={"transactionId": tx, "period": "2026-10-20"})
    client.post(f"{API}/transactions/{tx}/void", headers=h)
    assert client.get(f"{API}/income-sources", headers=h).json()[0]["receipts"] == []
    assert client.delete(f"{API}/income-sources/{src['id']}", headers=h).status_code == 200


def test_limit_counts_needs_and_free_apart(client, h):
    """25 290 on the card, no payments, needs 7 000 a day, the payout in three days (today is 2026-10-20)."""
    acc(client, h, balance=25_290)
    income(client, h, 23, 400_000)
    p = plan(client, h)["plan"]
    assert (p["days"], p["limitDaily"], p["safeDaily"], p["freeDaily"]) == (3, 8430, 6734, 6734)  # no needs stated: the minimum, 50 851 ÷ 30 a day
    need(client, h, 7000)
    p = plan(client, h)["plan"]
    assert (p["limitDaily"], p["safeDaily"], p["freeDaily"]) == (8430, 1430, 1430)
    r = client.post(f"{API}/obligations", headers=h, json={"name": "Связь", "kind": "utility", "amount": 3_000, "dayOfMonth": 21})
    assert r.status_code == 201, r.text
    assert plan(client, h)["plan"]["limitDaily"] == 7430


def test_liquid_accounts_are_the_money_of_the_limit_only(client, h):
    card = acc(client, h, "Gold", 25_000)
    acc(client, h, "Копилка", 600_000, kind="savings")
    goal_dep = acc(client, h, "Под цель", 300_000, kind="deposit")
    acc(client, h, "Замороженный", 200_000, kind="deposit", frozenUntil="2027-01-01")
    free_dep = acc(client, h, "Свободный", 40_000, kind="deposit")
    r = client.post(f"{API}/goals", headers=h, json={"name": "Отпуск", "target": 500_000, "deadline": "2027-06",
                                                     "monthly": 10_000, "accountId": goal_dep["id"]})
    assert r.status_code == 201, r.text
    r = client.post(f"{API}/assets", headers=h, json={"kind": "property", "name": "Дом", "value": 8_500_000, "valuedOn": "2026-10-01"})
    assert r.status_code == 201, r.text
    out = plan(client, h)
    assert [(a["id"], a["amountKzt"]) for a in out["liquidAccounts"]] == [(card["id"], 25_000), (free_dep["id"], 40_000)]
    assert sum(a["amountKzt"] for a in out["liquidAccounts"]) == out["liquid"]


def test_reserve_matches_the_reserve_days_and_its_explanation(client, h):
    acc(client, h, "Gold", 25_290)
    out = plan(client, h)["accounts"]["reserve"]
    assert out["days"] is None and out["savings"] is None and out["missingToTarget"] is None
    acc(client, h, "Копилка", 630_000, kind="savings")
    assert client.patch(f"{API}/me", headers=h, json={"essentialExpenses": 300_000}).status_code == 200
    a = plan(client, h)["accounts"]
    assert a["reserve"] == {"days": 63, "earmarked": None, "onGoals": None, "savings": 630_000, "essentialMonth": 300_000, "targetDays": 90, "missingToTarget": 270_000}
    assert a["reserveDays"] == 63
    assert client.get(f"{API}/explain/reserve_days", headers=h).json()["value"] == 63


def test_protected_money_is_named_and_adds_up(client, h):
    acc(client, h, "Gold", 200_000)
    need(client, h, 1000)
    assert plan(client, h)["protectedItems"] == []
    r = client.post(f"{API}/planned-payments", headers=h, json={"name": "Страховка", "amount": 120_000, "dueOn": "2027-03-10", "repeat": "yearly",
                                                       "mandatory": True})
    assert r.status_code == 201, r.text
    out = plan(client, h)
    assert out["protected"] > 0 and sum(x["amount"] for x in out["protectedItems"]) == out["protected"]
    assert "Страховка" in out["protectedItems"][0]["name"]


def test_a_payout_received_before_its_date_moves_the_limit_to_the_next_payout(client, h):
    """Salary is due on the 21st, came on the 20th (today) and the user linked it: the limit no longer runs to the 21st."""
    a = acc(client, h, balance=100_000, balanceAsOf="2026-10-19")
    income(client, h, 21, 300_000)
    src = client.get(f"{API}/income-sources", headers=h).json()[0]
    before = plan(client, h)["plan"]
    assert (before["until"], before["days"]) == ("2026-10-20", 1)
    tx = client.post(f"{API}/transactions", headers=h, json={"accountId": a["id"], "date": "2026-10-20", "amount": 300_000,
                                                           "merchant": "ТОО Ромашка", "kind": "income"}).json()["id"]
    r = client.post(f"{API}/income-sources/{src['id']}/receipts", headers=h, json={"transactionId": tx})
    assert r.status_code == 201 and r.json()["receipts"][0]["period"] == "2026-10-21"
    after = plan(client, h)["plan"]
    assert (after["until"], after["days"]) == ("2026-11-20", 32)
    # unlinking brings the old horizon back
    client.delete(f"{API}/income-sources/{src['id']}/receipts/{tx}", headers=h)
    assert plan(client, h)["plan"]["until"] == "2026-10-20"
