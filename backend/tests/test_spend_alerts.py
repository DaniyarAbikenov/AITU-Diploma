"""Notices about spending: a monthly limit near or over, and an unusual recent expense. Today is 2026-10-20."""
from tests.conftest import API
from tests.test_path import h  # noqa: F401 (fixture)


def account(client, h):
    r = client.post(f"{API}/accounts", headers=h, json={"bank": "Kaspi", "name": "Карта", "kind": "current",
                                                        "balance": 900_000, "balanceAsOf": "2026-10-19"})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def op(client, h, a, day, amount, merchant, category):
    r = client.post(f"{API}/transactions", headers=h, json={"accountId": a, "date": day, "amount": -amount,
                                                            "merchant": merchant, "category": category})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def own(client, h, kind):
    r = client.get(f"{API}/notifications", headers=h)
    assert r.status_code == 200, r.text
    return [i for i in r.json()["items"] if i["kind"] == kind]


def test_category_limit_is_named_near_and_over(client, h):
    a = account(client, h)
    for month in ("07", "08", "09"):
        op(client, h, a, f"2026-{month}-05", 20_000, "Magnum", "food")
    assert client.put(f"{API}/savings-start/target", headers=h,
                      json={"kind": "category", "ref": "food", "limit": 50_000}).status_code == 200
    assert own(client, h, "budget") == []  # nothing spent this month yet
    op(client, h, a, "2026-10-02", 42_000, "Magnum", "food")  # 84 %
    (near,) = own(client, h, "budget")
    assert near["level"] == "info" and near["target"] == "savings"
    assert near["facts"] | {"name": None} == {"name": None, "limit": 50_000, "spent": 42_000, "over": False,
                                              "targetKind": "category"}
    assert near["id"].endswith(":2026-10:near")
    op(client, h, a, "2026-10-10", 10_000, "Magnum", "food")  # 104 %
    (over,) = own(client, h, "budget")
    assert over["level"] == "warn" and over["facts"]["over"] is True and over["id"].endswith(":2026-10:over")
    assert over["id"] != near["id"]  # passing the limit is a new notice, unread again


def test_limit_far_from_reached_is_silent(client, h):
    a = account(client, h)
    for month in ("07", "08", "09"):
        op(client, h, a, f"2026-{month}-05", 20_000, "Magnum", "food")
    client.put(f"{API}/savings-start/target", headers=h, json={"kind": "category", "ref": "food", "limit": 100_000})
    op(client, h, a, "2026-10-02", 30_000, "Magnum", "food")
    assert own(client, h, "budget") == []


def history(client, h, a):
    for i, day in enumerate(("2026-08-03", "2026-08-12", "2026-08-25", "2026-09-04", "2026-09-14", "2026-09-27")):
        op(client, h, a, day, 10_000 + i * 500, "Dodo Pizza", "cafe")


def test_expense_far_above_the_habit_is_named(client, h):
    a = account(client, h)
    history(client, h, a)
    tx = op(client, h, a, "2026-10-19", 60_000, "Ресторан Нобу", "cafe")
    (n,) = own(client, h, "unusual")
    assert n["id"] == f"unusual:tx{tx}" and n["date"] == "2026-10-19" and n["level"] == "info"
    assert n["facts"]["amount"] == 60_000 and n["facts"]["merchant"] == "Ресторан Нобу"
    assert 10_000 <= n["facts"]["typical"] <= 13_000


def test_ordinary_small_old_and_expected_expenses_are_not_named(client, h):
    a = account(client, h)
    history(client, h, a)
    op(client, h, a, "2026-10-19", 13_000, "Dodo Pizza", "cafe")  # a little above the habit only
    op(client, h, a, "2026-10-01", 80_000, "Ресторан Нобу", "cafe")  # too old to name
    assert own(client, h, "unusual") == []
    big = op(client, h, a, "2026-10-20", 90_000, "Свадьба", "cafe")
    assert [i["id"] for i in own(client, h, "unusual")] == [f"unusual:tx{big}"]
    assert client.patch(f"{API}/transactions/{big}", headers=h, json={"unplanned": True}).status_code == 200
    assert own(client, h, "unusual") == []  # the person called it a one-off


def test_no_history_no_alarm(client, h):
    a = account(client, h)
    op(client, h, a, "2026-10-19", 500_000, "Ювелирный", "shopping")
    assert own(client, h, "unusual") == []
