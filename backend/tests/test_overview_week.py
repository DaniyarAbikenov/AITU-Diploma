"""The overview's little chart: seven days of everyday spending, ending with the latest operation."""
from datetime import timedelta

from app.core.config import as_of

API = "/api/v1"


def test_the_week_ends_with_the_latest_operation_and_skips_loans(client, new_user):
    h = new_user
    assert client.get(f"{API}/money-plan", headers=h).json()["week"] is None
    acc = client.post(f"{API}/accounts", headers=h, json={"bank": "cash", "name": "KZT", "kind": "cash",
                                                          "currency": "KZT", "balance": 100_000}).json()["id"]
    last = as_of() - timedelta(days=2)
    for days, amount, category in ((0, 3_000, "food"), (1, 2_000, "food"), (1, 50_000, "credit"), (9, 7_000, "food")):
        r = client.post(f"{API}/transactions", headers=h, json={
            "accountId": acc, "date": (last - timedelta(days=days)).isoformat(), "amount": -amount,
            "merchant": "Magnum", "category": category})
        assert r.status_code == 201, r.text
    week = client.get(f"{API}/money-plan", headers=h).json()["week"]
    assert [x["date"] for x in week] == [(last - timedelta(days=n)).isoformat() for n in range(6, -1, -1)]
    assert [x["amount"] for x in week] == [0, 0, 0, 0, 0, 2_000, 3_000]
