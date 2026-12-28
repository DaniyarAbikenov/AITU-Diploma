"""GET /transactions filters: needs_review, voided, kind, ids."""
import uuid

import pytest

from tests.conftest import API


@pytest.fixture()
def ops(client):
    email = f"flt-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": "secret-test-12", "name": "Тест"})
    h = {"Authorization": f"Bearer {r.cookies['session']}"}
    acc = client.post(f"{API}/accounts", headers=h, json={"bank": "Kaspi Bank", "name": "Kaspi Gold", "kind": "current",
                                                        "balance": 100000, "balanceAsOf": "2026-10-01"}).json()
    made = {}
    for key, amount, kind in (("a", -1000, "expense"), ("b", -2000, "expense"), ("c", 5000, "income")):
        made[key] = client.post(f"{API}/transactions", headers=h, json={
            "accountId": acc["id"], "date": "2026-10-10", "amount": amount, "merchant": f"М{key}", "kind": kind}).json()["id"]
    client.post(f"{API}/transactions/{made['b']}/void", headers=h)
    return h, made


def _ids(client, h, query):
    r = client.get(f"{API}/transactions?{query}", headers=h)
    assert r.status_code == 200, r.text
    return {x["id"] for x in r.json()}


def test_voided_filter(client, ops):
    h, m = ops
    assert _ids(client, h, "") == set(m.values())
    assert _ids(client, h, "voided=true") == {m["b"]}
    assert _ids(client, h, "voided=false") == {m["a"], m["c"]}


def test_kind_filter(client, ops):
    h, m = ops
    assert _ids(client, h, "kind=income") == {m["c"]}
    assert _ids(client, h, "kind=expense&voided=false") == {m["a"]}
    assert _ids(client, h, "kind=transfer_own") == set()


def test_ids_filter(client, ops):
    h, m = ops
    assert _ids(client, h, f"ids={m['a']},{m['c']}") == {m["a"], m["c"]}
    assert _ids(client, h, "ids=999999999") == set()
    assert client.get(f"{API}/transactions?ids=x", headers=h).status_code == 422
    assert client.get(f"{API}/transactions?ids=" + ",".join(["1"] * 201), headers=h).status_code == 422


def test_needs_review_filter(client, ops):
    h, m = ops
    assert _ids(client, h, "needs_review=true") == set()  # manual operations are never queued
    assert _ids(client, h, "needs_review=false") == set(m.values())


def test_ids_of_another_person_are_not_returned(client, ops):
    h, m = ops
    email = f"flt-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": "secret-test-12", "name": "Другой"})
    other = {"Authorization": f"Bearer {r.cookies['session']}"}
    assert _ids(client, other, f"ids={m['a']}") == set()
