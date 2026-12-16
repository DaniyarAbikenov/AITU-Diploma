"""Both accounts of a move between own accounts: shown, and named for an operation that had none (as of 2026-10-20)."""
from tests.conftest import API
from tests.test_goal_contributions import account, h, transfer  # noqa: F401


def op(client, h, acc, amount, day="2026-10-18", **kw):  # noqa: F811
    r = client.post(f"{API}/transactions", headers=h, json={"accountId": acc["id"], "date": day, "amount": amount, "merchant": "Операция", **kw})
    assert r.status_code == 201, r.text
    return r.json()


def pair(client, h, tx, acc, **kw):  # noqa: F811
    return client.post(f"{API}/transfers/pair", headers=h, json={"transactionId": tx["id"], "accountId": acc["id"], **kw})


def ops(client, h):  # noqa: F811
    return {x["id"]: x for x in client.get(f"{API}/transactions", headers=h).json()}


def test_each_side_of_a_transfer_names_the_other_account(client, h):  # noqa: F811
    a, b = account(client, h), account(client, h, "savings", 0)
    out, into = transfer(client, h, a, b).json()
    assert (out["counterAccountId"], into["counterAccountId"]) == (b["id"], a["id"])
    seen = ops(client, h)
    assert seen[out["id"]]["counterAccountId"] == b["id"]
    r = client.patch(f"{API}/transactions/{out['id']}", headers=h, json={"accountId": b["id"]})
    assert r.status_code == 422


def test_the_other_account_links_the_operation_that_is_there(client, h):  # noqa: F811
    a, b = account(client, h), account(client, h, "savings", 0)
    spent = op(client, h, a, -7_000)
    got = op(client, h, b, 7_000, "2026-10-19")
    legs = pair(client, h, spent, b).json()
    assert [x["id"] for x in legs] == [spent["id"], got["id"]]
    # money put into a «накопительный» account is spending on the side it left, a move of own money on the other
    assert [(x["kind"], x["counterAccountId"]) for x in legs] == [("expense", b["id"]), ("transfer_own", a["id"])]
    assert len(ops(client, h)) == 2
    assert pair(client, h, spent, b).status_code == 409


def test_a_missing_side_is_recorded_only_when_asked(client, h):  # noqa: F811
    a, b = account(client, h), account(client, h, "savings", 0)
    got = op(client, h, b, 9_000, kind="income")
    r = pair(client, h, got, a)
    assert r.status_code == 422 and "записать вручную" in r.json()["detail"]
    legs = pair(client, h, got, a, createMissing=True).json()
    assert [(x["accountId"], x["amount"]) for x in legs] == [(a["id"], -9_000), (b["id"], 9_000)]
    assert legs[0]["merchant"] == "Перевод на savings"
    assert pair(client, h, op(client, h, a, -1), a).status_code == 422


def test_the_amount_in_the_other_currency_wins_over_the_rate(client, h):  # noqa: F811
    a, usd = account(client, h), account(client, h, "savings", 0, "USD")
    spent = op(client, h, a, -50_000)
    legs = pair(client, h, spent, usd, createMissing=True, amount=100).json()
    assert [(x["currency"], x["amount"]) for x in legs] == [("KZT", -50_000), ("USD", 100)]
