"""Essential payments grow and shrink: a new one, a new amount from a month, a closed one — the past stays true
(as of 2026-10-20)."""
import uuid

import pytest

from tests.conftest import API


@pytest.fixture()
def h(client):
    r = client.post(f"{API}/auth/register", json={"email": f"o-{uuid.uuid4().hex[:8]}@example.com", "password": "secret-test-12", "name": "Т"})
    return {"Authorization": f"Bearer {r.cookies['session']}"}


def add(client, h, **kw):
    body = {"name": "Коммуналка", "kind": "utility", "amount": 20_000, "dayOfMonth": 25} | kw
    r = client.post(f"{API}/obligations", headers=h, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def history(client, h):
    rows = client.get(f"{API}/obligations/payment-history?months=4", headers=h).json()
    return {m["month"]: {i["name"]: i["amount"] for i in m["items"]} for m in rows}


def put(client, h, o, month, amount):
    r = client.put(f"{API}/obligations/{o['id']}/amounts/{month}", headers=h, json={"amount": amount})
    assert r.status_code == 200, r.text
    return r.json()


def test_a_new_amount_applies_from_its_month_only(client, h):
    o = add(client, h)
    o = put(client, h, o, "2026-10", 30_000)
    o = put(client, h, o, "2026-12", 27_000)
    assert (o["amount"], o["baseAmount"]) == (30_000, 20_000)
    assert o["amountHistory"] == [{"from": "2026-10", "amount": 30_000}, {"from": "2026-12", "amount": 27_000}]
    past = history(client, h)
    assert (past["2026-09"]["Коммуналка"], past["2026-10"]["Коммуналка"]) == (20_000, 30_000)
    ahead = client.get(f"{API}/obligations/calendar?months=3", headers=h).json()["months"]
    assert [m["regular"] for m in ahead] == [30_000, 27_000, 27_000]  # Nov, Dec, Jan
    assert client.get(f"{API}/profile/basis?month=2026-09", headers=h).json()["essential"]["items"][0]["amount"] == 20_000
    o = put(client, h, o, "2026-10", 25_000)  # the same month again replaces the change
    assert o["amount"] == 25_000 and len(o["amountHistory"]) == 2
    o = client.delete(f"{API}/obligations/{o['id']}/amounts/2026-10", headers=h).json()
    assert o["amount"] == 20_000
    assert client.delete(f"{API}/obligations/{o['id']}/amounts/2026-10", headers=h).status_code == 404


def test_the_limit_uses_the_new_amount(client, h):
    client.post(f"{API}/accounts", headers=h, json={"bank": "K", "name": "Gold", "kind": "current", "balance": 100_000})
    o = add(client, h)

    def committed():
        return client.get(f"{API}/money-plan", headers=h).json()["plan"]["committed"]

    assert committed() == 20_000
    put(client, h, o, "2026-11", 50_000)
    assert committed() == 20_000  # the horizon ends in October
    put(client, h, o, "2026-10", 45_000)
    assert committed() == 45_000


def test_a_resent_amount_is_not_a_correction_but_a_different_one_is(client, h):
    o = put(client, h, add(client, h), "2026-10", 30_000)
    url = f"{API}/obligations/{o['id']}"
    same = client.patch(url, headers=h, json={"amount": 30_000, "name": "ЖКУ"}).json()
    assert len(same["amountHistory"]) == 1
    fixed = client.patch(url, headers=h, json={"amount": 31_000}).json()
    assert (fixed["amount"], fixed["baseAmount"], fixed["amountHistory"]) == (31_000, 31_000, [])


def test_a_new_payment_owes_nothing_before_it_started(client, h):
    add(client, h, name="Новый кредит", kind="credit", startsAt="2026-11", dayOfMonth=22)
    client.post(f"{API}/accounts", headers=h, json={"bank": "K", "name": "Gold", "kind": "current", "balance": 100_000})
    past = history(client, h)
    assert all("Новый кредит" not in m for m in past.values())
    assert client.get(f"{API}/money-plan", headers=h).json()["plan"]["committed"] == 0
    assert client.get(f"{API}/profile/basis?month=2026-10", headers=h).json()["essential"]["items"] == []
    ahead = client.get(f"{API}/obligations/calendar?months=1", headers=h).json()["months"]
    assert ahead[0]["credit"] == 20_000


def test_a_closed_payment_keeps_its_past(client, h):
    o = add(client, h)
    closed = client.patch(f"{API}/obligations/{o['id']}", headers=h, json={"endsAt": "2026-09"})
    assert closed.status_code == 200
    past = history(client, h)
    assert "Коммуналка" in past["2026-09"] and "Коммуналка" not in past["2026-10"]
    ahead = client.get(f"{API}/obligations/calendar?months=2", headers=h).json()["months"]
    assert [m["regular"] for m in ahead] == [0, 0]
    again = client.patch(f"{API}/obligations/{o['id']}", headers=h, json={"endsAt": None}).json()
    assert again["endsAt"] is None


def test_months_must_be_in_order_and_the_payment_own(client, h, new_user):
    bad = {"name": "x", "kind": "rent", "amount": 1, "dayOfMonth": 1, "startsAt": "2026-10", "endsAt": "2026-09"}
    assert client.post(f"{API}/obligations", headers=h, json=bad).status_code == 422
    o = add(client, h)
    r = client.put(f"{API}/obligations/{o['id']}/amounts/2026-10", headers=new_user, json={"amount": 5})
    assert r.status_code == 404
    assert client.delete(f"{API}/obligations/{o['id']}", headers=h).status_code == 200
    put_gone = client.put(f"{API}/obligations/{o['id']}/amounts/2026-10", headers=h, json={"amount": 5})
    assert put_gone.status_code == 404


def test_forecast_follows_the_changes(client, h):
    client.post(f"{API}/accounts", headers=h, json={"bank": "K", "name": "Gold", "kind": "current", "balance": 500_000})
    put(client, h, add(client, h), "2026-11", 70_000)
    add(client, h, name="Позже", startsAt="2026-12", dayOfMonth=5, amount=11_000)
    r = client.get(f"{API}/forecast/balance?days=60", headers=h)
    assert r.status_code == 200, r.text
    pays = {(p["date"], p["name"]): p["amount"] for p in r.json()["payments"]}
    assert pays[("2026-10-25", "Коммуналка")] == 20_000
    assert pays[("2026-11-25", "Коммуналка")] == 70_000
    assert pays[("2026-12-05", "Позже")] == 11_000 and ("2026-11-05", "Позже") not in pays
