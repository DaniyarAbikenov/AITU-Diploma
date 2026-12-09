"""A payment or income the user entered is confirmed at once and is not a proposal; only what the statement import found
is `detected` and waits for a decision. Confirmation changes the limit and the forecast, so both are pinned (as of 2026-12-06)."""
import uuid

import pytest

from tests.conftest import API
from tests.test_api import get


@pytest.fixture()
def h(client):
    r = client.post(f"{API}/auth/register", json={"email": f"o-{uuid.uuid4().hex[:8]}@example.com", "password": "secret-test-12", "name": "Т"})
    return {"Authorization": f"Bearer {r.cookies['session']}"}


def test_entered_by_hand_is_confirmed_and_not_detected(client, h):
    o = client.post(f"{API}/obligations", headers=h, json={"name": "Рассрочка", "kind": "installment", "amount": 20_000, "dayOfMonth": 5}).json()
    i = client.post(f"{API}/income-sources", headers=h, json={"name": "Зарплата", "amount": 300_000, "dayOfMonth": 5}).json()
    assert (o["confirmed"], o["detected"], o["rejected"]) == (True, False, False)
    assert (i["confirmed"], i["detected"], i["rejected"]) == (True, False, False)


def test_found_in_a_statement_is_detected_and_waits(client, h):
    client.post(f"{API}/imports", headers=h, json={"bank": "Kaspi Bank"})
    obs, inc = get(client, h, "/obligations"), get(client, h, "/income-sources")
    assert obs and all(o["detected"] and not o["confirmed"] for o in obs)
    assert inc and all(i["detected"] and not i["confirmed"] for i in inc)
    one = obs[0]["id"]
    done = client.patch(f"{API}/obligations/{one}", headers=h, json={"confirmed": True}).json()
    assert (done["confirmed"], done["detected"]) == (True, True)  # confirming keeps the origin


def test_a_hand_entered_payment_counts_in_the_limit_without_any_decision(client, h):
    client.post(f"{API}/accounts", headers=h, json={"bank": "Нал", "name": "Наличные", "currency": "KZT", "kind": "cash", "balance": 500_000})
    client.post(f"{API}/income-sources", headers=h, json={"name": "Зарплата", "amount": 300_000, "dayOfMonth": 1})
    before = client.get(f"{API}/money-plan", headers=h).json()
    obligation = client.post(f"{API}/obligations", headers=h, json={"name": "Аренда", "kind": "rent", "amount": 100_000, "dayOfMonth": 28}).json()
    after = client.get(f"{API}/money-plan", headers=h).json()
    assert obligation["confirmed"] and not obligation["detected"]
    # the payment entered by hand is already in the limit, with no confirmation step in between
    assert after["plan"]["committed"] == before["plan"]["committed"] + 100_000
    assert after["plan"]["safeDaily"] < before["plan"]["safeDaily"]
