"""Putting money towards goals: by a transfer between own accounts or by the user's word (as of 2026-10-20)."""
import uuid

import pytest

from tests.conftest import API


@pytest.fixture()
def h(client):
    r = client.post(f"{API}/auth/register", json={"email": f"g-{uuid.uuid4().hex[:8]}@example.com", "password": "secret-test-12", "name": "Т"})
    return {"Authorization": f"Bearer {r.cookies['session']}"}


def account(client, h, kind="current", balance=500_000, currency="KZT"):
    return client.post(f"{API}/accounts", headers=h, json={"bank": "K", "name": kind, "kind": kind, "balance": balance, "currency": currency}).json()


def goal(client, h, name="Отпуск", saved=10_000):
    client.post(f"{API}/goals", headers=h, json={"name": name, "target": 300_000, "saved": saved, "monthly": 30_000, "deadline": "2027-06"})
    return client.get(f"{API}/goals", headers=h).json()[-1]


def goals(client, h):
    return {g["name"]: g for g in client.get(f"{API}/goals", headers=h).json()}


def transfer(client, h, a, b, amount=40_000, **kw):
    r = client.post(f"{API}/transfers", headers=h, json={"fromAccountId": a["id"], "toAccountId": b["id"], "amount": amount,
                                                         "date": "2026-10-19", "requestId": uuid.uuid4().hex, **kw})
    return r


def test_a_transfer_with_a_goal_adds_to_it_once_and_leaves_with_it(client, h):
    a, b, g = account(client, h), account(client, h, "savings", 0), goal(client, h)
    body = {"fromAccountId": a["id"], "toAccountId": b["id"], "amount": 40_000, "date": "2026-10-19", "goalId": g["id"], "requestId": uuid.uuid4().hex}
    legs = client.post(f"{API}/transfers", headers=h, json=body).json()
    client.post(f"{API}/transfers", headers=h, json=body)  # a repeated submit
    now = goals(client, h)["Отпуск"]
    assert (now["saved"], now["savedThisMonth"], len(now["contributions"])) == (50_000, 40_000, 1)
    c = now["contributions"][0]
    assert (c["fromAccountId"], c["toAccountId"]) == (a["id"], b["id"])
    assert {x["goalName"] for x in client.get(f"{API}/transactions", headers=h).json()} == {"Отпуск"}
    out_leg = next(x for x in legs if x["amount"] < 0)
    assert client.delete(f"{API}/transactions/{out_leg['id']}", headers=h).status_code == 200
    now = goals(client, h)["Отпуск"]
    assert (now["saved"], now["contributions"]) == (10_000, [])


def test_money_already_set_aside_and_taken_back(client, h):
    g = goal(client, h)
    url = f"{API}/goals/{g['id']}/contributions"
    assert client.post(url, headers=h, json={"amount": 5_000, "date": "2026-10-21"}).status_code == 422
    r = client.post(url, headers=h, json={"amount": 5_000, "date": "2026-09-30", "note": "наличные"}).json()
    assert (r["saved"], r["savedThisMonth"]) == (15_000, 0)
    back = client.delete(f"{url}/{r['contributions'][0]['id']}", headers=h).json()
    assert (back["saved"], back["contributions"]) == (10_000, [])


def test_an_existing_transfer_moves_between_goals(client, h):
    a, b = account(client, h), account(client, h, "savings", 0)
    one, two = goal(client, h, "Отпуск", 0), goal(client, h, "Машина", 0)
    legs = transfer(client, h, a, b).json()
    for leg in legs:  # either side names the same transfer: counted once
        r = client.put(f"{API}/transactions/{leg['id']}/goal", headers=h, json={"goalId": one["id"]})
        assert r.status_code == 200 and r.json()["goalName"] == "Отпуск", r.text
    assert goals(client, h)["Отпуск"]["saved"] == 40_000
    client.put(f"{API}/transactions/{legs[0]['id']}/goal", headers=h, json={"goalId": two["id"]})
    assert (goals(client, h)["Отпуск"]["saved"], goals(client, h)["Машина"]["saved"]) == (0, 40_000)
    client.put(f"{API}/transactions/{legs[1]['id']}/goal", headers=h, json={"goalId": None})
    assert goals(client, h)["Машина"]["saved"] == 0


def test_edits_of_the_transfer_follow_into_the_goal(client, h):
    a, b, g = account(client, h), account(client, h, "savings", 0), goal(client, h, saved=0)
    legs = transfer(client, h, a, b, goalId=g["id"]).json()
    incoming = next(x for x in legs if x["amount"] > 0)
    client.patch(f"{API}/transactions/{incoming['id']}/kind", headers=h, json={"kind": "income"})
    assert goals(client, h)["Отпуск"]["saved"] == 0  # no longer money moved aside
    client.patch(f"{API}/transactions/{incoming['id']}/kind", headers=h, json={"kind": "transfer_own"})
    assert goals(client, h)["Отпуск"]["saved"] == 40_000


def test_only_own_moves_and_own_goals(client, h, new_user):
    a, g = account(client, h), goal(client, h)
    spend = client.post(f"{API}/transactions", headers=h, json={"accountId": a["id"], "date": "2026-10-19", "amount": -100, "merchant": "Magnum", "kind": "expense"}).json()
    assert client.put(f"{API}/transactions/{spend['id']}/goal", headers=h, json={"goalId": g["id"]}).status_code == 422
    other = goal(client, new_user, "Чужая")
    b = account(client, h, "savings", 0)
    assert transfer(client, h, a, b, goalId=other["id"]).status_code == 404
    assert client.get(f"{API}/transactions", headers=h).json()[0]["merchant"] == "Magnum"  # nothing was booked
    assert client.delete(f"{API}/goals/{g['id']}", headers=h).status_code == 200
