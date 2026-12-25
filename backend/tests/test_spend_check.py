"""«Могу ли я потратить»: the verdict comes from the limit's own arithmetic (services/spend_check), on 2026-10-20."""
import uuid

import pytest

from tests.conftest import API
from tests.test_money_plan import acc, income, need, plan


@pytest.fixture()
def h(client):
    r = client.post(f"{API}/auth/register", json={"email": f"sc-{uuid.uuid4().hex[:8]}@example.com",
                                                 "password": "secret-test-12", "name": "Тест"})
    return {"Authorization": f"Bearer {r.cookies['session']}"}


def check(client, h, amount):
    r = client.get(f"{API}/money-plan/spend-check", headers=h, params={"amount": amount})
    assert r.status_code == 200, r.text
    return r.json()


def test_a_small_purchase_is_fine_and_lowers_the_limit_by_its_share(client, h, no_estimated_needs):
    acc(client, h, balance=240_000)
    income(client, h, 1, 400_000)  # 12 days to the payout: 20 000 a day
    assert plan(client, h)["plan"]["limitDaily"] == 20_000
    c = check(client, h, 12_000)
    assert (c["verdict"], c["limitBefore"], c["limitAfter"], c["deficitAfter"], c["deficitDate"]) == ("yes", 20_000, 19_000, 0, None)
    assert c["maxToday"] == 240_000 and c["days"] == 12


def test_a_purchase_over_the_money_makes_a_shortage_and_names_the_day(client, h, no_estimated_needs):
    acc(client, h, balance=30_000)
    income(client, h, 1, 400_000)
    c = check(client, h, 50_000)
    assert c["verdict"] == "no" and c["deficitBefore"] == 0 and c["deficitAfter"] == 20_000
    assert c["deficitDate"] == "2026-10-20" and c["maxToday"] == 30_000


def test_when_the_money_is_short_already_any_purchase_is_no_and_nothing_is_left_to_spend(client, h):
    acc(client, h, balance=30_000)
    income(client, h, 1, 400_000)
    need(client, h)
    assert plan(client, h)["plan"]["deficit"] == 30_000
    c = check(client, h, 100)
    assert (c["verdict"], c["deficitAfter"] - c["deficitBefore"], c["maxToday"]) == ("no", 100, 0)


def test_the_most_to_spend_keeps_the_money_to_the_payout(client, h):
    acc(client, h, balance=100_000)
    income(client, h, 1, 400_000)
    need(client, h, 5000)  # 12 days: 60 000 of needs
    top = check(client, h, 1)["maxToday"]
    assert top == 40_000
    assert check(client, h, top)["verdict"] == "yes"
    assert check(client, h, top + 100)["verdict"] == "no"


def test_the_check_changes_nothing_and_rejects_bad_amounts(client, h):
    acc(client, h, balance=240_000)
    income(client, h, 1, 400_000)
    before = plan(client, h)
    check(client, h, 5_000)
    assert plan(client, h) == before
    for bad in (0, -5, 10 ** 10):
        assert client.get(f"{API}/money-plan/spend-check", headers=h, params={"amount": bad}).status_code == 422


def test_without_a_current_account_there_is_no_answer(client, h):
    assert client.get(f"{API}/money-plan/spend-check", headers=h, params={"amount": 100}).status_code == 409


def test_another_person_gets_their_own_numbers(client, h):
    acc(client, h, balance=240_000)
    income(client, h, 1, 400_000)
    r = client.post(f"{API}/auth/register", json={"email": f"sc-{uuid.uuid4().hex[:8]}@example.com",
                                                 "password": "secret-test-12", "name": "Другой"})
    other = {"Authorization": f"Bearer {r.cookies['session']}"}
    assert client.get(f"{API}/money-plan/spend-check", headers=other, params={"amount": 100}).status_code == 409
