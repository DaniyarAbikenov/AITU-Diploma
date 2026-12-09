"""Average everyday spending per day: only covered days, no payments, foreign money in tenge (as of 2026-10-20)."""
import uuid
from datetime import date

import pytest

from app.core.db import SessionLocal
from app.insights.snapshot import Snapshot
from app.models import FxRate, FxRateHistory, ImportBatch, User
from app.services import fx
from app.services.money_plan import everyday_fact
from tests.conftest import API


@pytest.fixture()
def h(client):
    r = client.post(f"{API}/auth/register", json={"email": f"e-{uuid.uuid4().hex[:8]}@example.com", "password": "secret-test-12", "name": "Т"})
    return {"Authorization": f"Bearer {r.cookies['session']}"}


@pytest.fixture()
def acc(client, h):
    return client.post(f"{API}/accounts", headers=h, json={"bank": "K", "name": "Gold", "kind": "current", "balance": 100_000}).json()


def tx(client, h, a, day, amount, merchant="Magnum", **kw):
    r = client.post(f"{API}/transactions", headers=h, json={"accountId": a["id"], "date": f"2026-10-{day:02d}", "amount": amount,
                                                           "merchant": merchant, **({"kind": "expense"} | kw)})
    assert r.status_code == 201, r.text
    return r.json()


def statement(client, h, first, last, status="done"):
    uid = int(client.get(f"{API}/me", headers=h).json()["id"])
    with SessionLocal() as db:
        db.add(ImportBatch(user_id=uid, bank="K", status=status, period_from=first, period_to=last))
        db.commit()


def fact(client, h):
    return client.get(f"{API}/money-plan", headers=h).json()["everyday"]


def test_no_data_is_not_zero(client, h):
    assert fact(client, h) is None
    statement(client, h, date(2026, 10, 1), date(2026, 10, 20), status="failed")
    assert fact(client, h) is None


def test_days_without_a_statement_do_not_dilute(client, h, acc):
    statement(client, h, date(2026, 9, 10), date(2026, 10, 10))
    tx(client, h, acc, 3, -20_000)
    tx(client, h, acc, 8, -30_000)
    f = fact(client, h)
    assert (f["perDay"], f["total"], f["days"], f["calendarDays"], f["lastOperation"]) == (5_000, 50_000, 10, 20, "2026-10-08")
    tx(client, h, acc, 18, -5_000)  # an operation outside the statement adds its own day only
    assert (fact(client, h)["days"], fact(client, h)["perDay"]) == (11, 5_000)


def test_a_covered_day_without_spending_counts(client, h, acc):
    statement(client, h, date(2026, 10, 1), date(2026, 10, 25))  # the period runs past today: capped at the 20th
    tx(client, h, acc, 20, -40_000)
    assert (fact(client, h)["days"], fact(client, h)["perDay"]) == (20, 2_000)


def test_rent_loans_payments_and_own_moves_are_left_out(client, h, acc):
    statement(client, h, date(2026, 10, 1), date(2026, 10, 10))
    tx(client, h, acc, 2, -10_000)
    tx(client, h, acc, 1, -220_000, "Аренда", category="housing")
    tx(client, h, acc, 5, -50_000, "Kaspi Кредит", category="credit")
    tx(client, h, acc, 6, -100_000, "На депозит", kind="transfer_own")
    tx(client, h, acc, 7, 400_000, "Зарплата", kind="income_salary")
    gone = tx(client, h, acc, 8, -9_000)
    client.delete(f"{API}/transactions/{gone['id']}", headers=h)
    assert fact(client, h)["total"] == 10_000
    gym = tx(client, h, acc, 4, -25_000, "Фитнес клуб абонемент")
    assert fact(client, h)["total"] == 35_000
    ob = client.post(f"{API}/obligations", headers=h, json={"name": "Фитнес клуб", "kind": "subscription", "amount": 25_000, "dayOfMonth": 4}).json()
    assert fact(client, h)["total"] == 10_000  # a confirmed payment
    client.patch(f"{API}/obligations/{ob['id']}", headers=h, json={"rejected": True})
    assert fact(client, h)["total"] == 35_000
    p = client.post(f"{API}/planned-payments", headers=h, json={"name": "Абонемент", "amount": 25_000, "dueOn": "2026-10-04"}).json()
    assert client.post(f"{API}/planned-payments/{p['id']}/settle", headers=h, json={"transactionId": gym["id"]}).status_code == 200
    assert fact(client, h)["total"] == 10_000  # a paid planned item


def test_everyday_payment_stays_everyday(client, h, acc):
    tx(client, h, acc, 2, -10_000, "Питание")
    food = client.post(f"{API}/obligations", headers=h, json={"name": "Питание", "kind": "utility", "amount": 1, "dayOfMonth": 5}).json()
    client.put(f"{API}/rules/obligation/{food['id']}", headers=h, json={"kind": "per_day", "params": {"perDay": 5000}})
    assert fact(client, h)["total"] == 10_000


def test_foreign_spending_by_the_rate_of_the_day(client, h):
    eur = client.post(f"{API}/accounts", headers=h, json={"bank": "K", "name": "EUR", "kind": "current", "currency": "EUR", "balance": 100}).json()
    tx(client, h, eur, 10, -10, "Steam")
    assert fact(client, h)["total"] == 0 and fact(client, h)["unconverted"] == 1  # no rate: named, not guessed
    uid = int(client.get(f"{API}/me", headers=h).json()["id"])
    with SessionLocal() as db:
        try:
            fx.store(db, date(2026, 10, 15), {"EUR": 480.0})
            s = Snapshot(db, db.get(User, uid))
            assert everyday_fact(s)["totalMinor"] == 4_800_00  # no rate that day yet: the current one
            fx.store(db, date(2026, 10, 9), {"EUR": 470.0})
            f = everyday_fact(Snapshot(db, db.get(User, uid)))
            assert f["totalMinor"] == f["foreignMinor"] == 4_700_00 and f["unconverted"] == 0
        finally:
            db.query(FxRateHistory).delete()
            db.query(FxRate).delete()
            db.commit()
