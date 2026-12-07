"""Rate of the day for events and own transfers, the profile's time zone, tenge to one decimal."""
from datetime import date, datetime, timezone

from app.core.config import today_in
from app.core.db import SessionLocal
from app.explain.traces import num
from app.insights.signals import tenge
from app.models import FxRateHistory
from app.services import fx, nbk
from tests.conftest import API
from tests.test_fx import _user, rates  # noqa: F401 (fixture: 450 on 2026-10-01, 470 today)


def _accounts(client, h):
    kzt = client.post(f"{API}/accounts", headers=h, json={"bank": "Kaspi Bank", "name": "Gold", "kind": "current",
                                                         "balance": 1_000_000, "balanceAsOf": "2026-09-01"}).json()
    usd = client.post(f"{API}/accounts", headers=h, json={"bank": "Freedom Bank", "name": "USD", "kind": "savings",
                                                         "currency": "USD", "balance": 100, "balanceAsOf": "2026-09-01"}).json()
    return kzt, usd


def test_an_own_transfer_between_currencies_uses_the_rate_of_its_date(client, rates):  # noqa: F811
    h, _ = _user(client)
    kzt, usd = _accounts(client, h)
    legs = client.post(f"{API}/transfers", headers=h, json={"fromAccountId": kzt["id"], "toAccountId": usd["id"],
                                                          "amount": 45000, "date": "2026-10-02", "requestId": "rate-on-date-1"})
    assert legs.status_code == 201, legs.text
    assert sorted(x["amount"] for x in legs.json()) == [-45000, 100]  # 450 of 2 October, not today's 470


def test_the_amount_the_bank_credited_wins_over_the_rate(client, rates):  # noqa: F811
    h, _ = _user(client)
    kzt, usd = _accounts(client, h)
    legs = client.post(f"{API}/transfers", headers=h, json={"fromAccountId": kzt["id"], "toAccountId": usd["id"], "amount": 45000,
                                                          "toAmount": 98.5, "date": "2026-10-02", "requestId": "rate-on-date-2"}).json()
    assert sorted(x["amount"] for x in legs) == [-45000, 98.5]


def test_the_other_side_of_an_operation_is_converted_at_its_date(client, rates):  # noqa: F811
    h, _ = _user(client)
    kzt, usd = _accounts(client, h)
    tx = client.post(f"{API}/transactions", headers=h, json={"accountId": kzt["id"], "date": "2026-10-02", "amount": -9000,
                                                           "merchant": "Обмен"}).json()
    legs = client.post(f"{API}/transfers/pair", headers=h,
                       json={"transactionId": tx["id"], "accountId": usd["id"], "createMissing": True})
    assert legs.status_code == 200, legs.text
    assert sorted(x["amount"] for x in legs.json()) == [-9000, 20]


def test_history_is_backfilled_for_the_days_of_foreign_operations(client, rates):  # noqa: F811
    h, _ = _user(client)
    _, usd = _accounts(client, h)
    client.post(f"{API}/transactions", headers=h, json={"accountId": usd["id"], "date": "2026-09-15", "amount": -1, "merchant": "x"})
    asked = []

    def feed(url):
        asked.append(url)
        return "<rates><date>15.09.2026</date><item><title>USD</title><description>440</description></item></rates>"

    with SessionLocal() as db:
        nbk.backfill(db, feed)
        assert any("15.09.2026" in u for u in asked)
        assert fx.rate_on(db, "USD", date(2026, 9, 15)) == 440
        assert fx.latest(db, "USD").rate == 470  # the archive never replaces today's rate
        db.query(FxRateHistory).filter(FxRateHistory.rate == 440).delete()
        db.commit()


def test_today_follows_the_profile_time_zone():
    now = datetime(2026, 11, 30, 20, 30, tzinfo=timezone.utc)
    assert today_in("Asia/Almaty", now) == date(2026, 12, 1)
    assert today_in("Europe/London", now) == date(2026, 11, 30)


def test_tenge_keep_one_decimal_from_input_to_text(client):
    h, _ = _user(client)
    acc = client.post(f"{API}/accounts", headers=h, json={"bank": "Kaspi Bank", "name": "Gold", "kind": "current", "balance": 100.1}).json()
    assert acc["balance"] == 100.1
    tx = client.post(f"{API}/transactions", headers=h, json={"accountId": acc["id"], "date": "2026-10-02", "amount": -0.3, "merchant": "x"}).json()
    assert tx["amount"] == -0.3
    assert num(10010) == "100,1" and num(10000) == "100"
    assert tenge(123450) == "1 234,5 ₸"
