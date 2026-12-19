"""A payment entered in another currency stays in it and counts in tenge; stated everyday spending feeds the forecast."""
from datetime import timedelta

from app.core.config import as_of
from app.core.db import SessionLocal
from app.services import fx

API = "/api/v1"


def _rates():
    with SessionLocal() as db:
        fx.store(db, as_of(), {"USD": 470.0, "EUR": 520.0})
        db.commit()


def _account(client, h, currency="KZT"):
    r = client.post(f"{API}/accounts", headers=h, json={"bank": "cash", "name": currency, "kind": "cash",
                                                        "currency": currency, "balance": 1_000_000})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_planned_item_in_dollars(client, new_user):
    _rates()
    h = new_user
    acc = _account(client, h)
    due = (as_of() + timedelta(days=3)).isoformat()
    p = client.post(f"{API}/planned-payments", headers=h,
                    json={"name": "Курс", "amount": 100, "currency": "USD", "dueOn": due}).json()
    assert (p["amount"], p["currency"], p["rate"], p["left"]) == (100, "USD", 470.0, 100)
    plan = client.get(f"{API}/money-plan", headers=h).json()
    assert plan["plan"]["committed"] == 48_410  # 3 % over the rate (fx.buffer)

    r = client.post(f"{API}/planned-payments/{p['id']}/settle", headers=h, json={"amount": 40, "accountId": acc})
    assert r.status_code == 200, r.text
    assert (r.json()["paid"], r.json()["left"]) == (40, 60)
    ops = client.get(f"{API}/transactions", headers=h).json()
    assert [(t["amount"], t["currency"]) for t in ops] == [(-18_800, "KZT")]
    # paid amounts are in the item's currency, so it cannot change any more
    assert client.patch(f"{API}/planned-payments/{p['id']}", headers=h, json={"currency": "EUR"}).status_code == 409


def test_month_override_of_a_dollar_payment_is_in_dollars(client, new_user):
    _rates()
    h = new_user
    _account(client, h)
    o = client.post(f"{API}/obligations", headers=h, json={"name": "Хостинг", "kind": "subscription", "amount": 10,
                                                           "currency": "USD", "dayOfMonth": 28}).json()
    month = as_of().isoformat()[:7]
    assert client.put(f"{API}/overrides/obligation/{o['id']}/{month}", headers=h, json={"amount": 20}).status_code == 200
    row = client.get(f"{API}/obligations", headers=h).json()[0]
    assert row["rate"] == 470.0 and row["rule"]["amountThisMonth"] == 9_400


def test_stated_everyday_spending_is_in_the_forecast(client, new_user):
    h = new_user
    _account(client, h)
    flat = client.get(f"{API}/forecast/balance?days=30", headers=h).json()["days"][-1]["p50"]
    assert client.post(f"{API}/daily-needs", headers=h, json={"name": "Еда", "amount": 5_000, "period": "day"}).status_code == 201
    after = client.get(f"{API}/forecast/balance?days=30", headers=h).json()["days"][-1]["p50"]
    assert flat - after == 150_000


def test_stated_spending_leads_and_history_is_shown_next_to_it(client, new_user):
    h = new_user
    acc = _account(client, h)
    for i in range(1, 21):
        r = client.post(f"{API}/transactions", headers=h, json={
            "kind": "expense", "amount": -10_000, "date": (as_of() - timedelta(days=i)).isoformat(),
            "accountId": str(acc), "category": "food", "merchant": "Обед"})
        assert r.status_code == 201, r.text
    before = client.get(f"{API}/forecast/balance?days=30", headers=h).json()
    assert before["spendBasis"] == "history" and before["history"] is None
    client.post(f"{API}/daily-needs", headers=h, json={"name": "Еда", "amount": 1_000, "period": "day"})
    after = client.get(f"{API}/forecast/balance?days=30", headers=h).json()
    assert after["spendBasis"] == "stated" and after["dailySpend"] == 1_000
    assert after["historyDaily"] == 10_000 and after["history"] == before["days"]
