"""Money set aside for a named payment is not also the calm reserve (services/earmark.py). Synthetic data only."""
from datetime import date

from app.insights.snapshot import Snapshot
from app.models import PlannedPayment
from app.services import earmark
from app.stress import service as stress
from tests.test_signals import K, T, we  # noqa: F401

JAN = date(2027, 1, 20)


def _snap(w):
    w.db.commit()
    return Snapshot(w.db, w.u, T)


def _world(we):
    we.account(name="Текущий", balance=200_000)
    dep = we.account(name="Депозит ИПН", kind="deposit", balance=600_000)
    we.planned(JAN, 120_000, name="ИПН")
    p = we.db.query(PlannedPayment).filter_by(user_id=we.u.id).one()
    return dep, p


def test_set_aside_money_leaves_the_reserve_and_the_cushion(we):
    dep, p = _world(we)
    before = _snap(we)
    days, cash = before.reserve_days(), stress.base_of(before).cash_minor
    assert before.earmarks == [] and days is not None

    p.reserved_account_id = dep.id  # the whole payment is set aside
    after = _snap(we)
    assert [(e.name, e.amount_minor) for e in after.earmarks] == [("ИПН", 120_000 * K)]
    assert after.reserve_days() < days
    assert after.savings_available_minor == before.savings_available_minor  # the balance itself is unchanged
    assert stress.base_of(after).cash_minor == cash - 120_000 * K


def test_typed_part_and_balance_cap(we):
    dep, p = _world(we)
    p.reserved_account_id, p.reserved_minor = dep.id, 50_000 * K
    assert _snap(we).earmarks[0].amount_minor == 50_000 * K
    p.reserved_minor = 900_000 * K  # more than the payment: only what is left of it counts
    assert _snap(we).earmarks[0].amount_minor == 120_000 * K
    we.planned(JAN, 700_000, name="Второй")  # two payments on one account never exceed the balance
    q = we.db.query(PlannedPayment).filter_by(name="Второй").one()
    q.reserved_account_id = dep.id
    assert sum(e.amount_minor for e in _snap(we).earmarks) == 600_000 * K


def test_a_cancelled_payment_is_not_counted(we):
    dep, p = _world(we)
    p.reserved_account_id = dep.id
    p.cancelled = True
    assert _snap(we).earmarks == []


def test_a011_asks_once_money_is_not_tied(we):
    dep, p = _world(we)
    s = we.sig("A011")
    assert s.triggered and "ИПН" in s.summary and s.evidence_ids == [f"planned:{p.id}", f"account:{dep.id}"]
    p.reserved_account_id = dep.id
    assert we.sig("A011").ready is False  # nothing left to ask about


def test_a011_stays_quiet_when_the_deposit_cannot_cover_the_payment(we):
    we.account(name="Депозит", kind="deposit", balance=50_000)
    we.planned(JAN, 120_000, name="ИПН")
    assert we.sig("A011").triggered is False


def test_api_round_trip(client, new_user):
    acc = client.post("/api/v1/accounts", headers=new_user,
                      json={"bank": "Test", "name": "Депозит", "kind": "deposit", "currency": "KZT", "balance": 500000})
    assert acc.status_code in (200, 201), acc.text
    aid = acc.json()["id"]
    r = client.post("/api/v1/planned-payments", headers=new_user,
                    json={"name": "ИПН", "amount": 100000, "dueOn": "2027-01-20", "reservedAccountId": aid, "reserved": 80000})
    assert r.status_code == 201, r.text
    assert r.json()["reservedAccountId"] == aid and r.json()["reserved"] == 80000
    pid = r.json()["id"]
    r = client.patch(f"/api/v1/planned-payments/{pid}", headers=new_user, json={"reservedAccountId": None})
    assert r.json()["reservedAccountId"] is None and r.json()["reserved"] is None
    r = client.patch(f"/api/v1/planned-payments/{pid}", headers=new_user, json={"reservedAccountId": "999999"})
    assert r.status_code == 404
