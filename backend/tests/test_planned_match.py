"""A statement operation that is a planned one-off item is linked to it on import (services/planned_match.py), so a
planned income that has arrived is not counted twice. Today is 2026-10-20 (APP_AS_OF in conftest); synthetic people."""
import uuid
from datetime import date

from app.core.config import as_of
from app.core.db import SessionLocal
from app.models import PlannedSettlement, User
from app.parsers.base import ParsedRow, ParsedStatement
from app.services import fx, imports
from tests.conftest import API


def _user(client):
    email = f"pm-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": "secret-test-12", "name": "Тест"})
    h = {"Authorization": f"Bearer {r.cookies['session']}"}
    with SessionLocal() as db:
        fx.store(db, as_of(), {"USD": 470.0})
        db.commit()
    return h, email


def _planned(client, h, **kw):
    body = {"name": "Премия", "direction": "income", "amount": 870, "currency": "USD", "minimum": 870,
            "dueOn": "2026-10-15", "dueTo": "2026-10-21", **kw}
    r = client.post(f"{API}/planned-payments", headers=h, json=body)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _statement(email, rows, mask="*5555", currency="USD"):
    st = ParsedStatement(bank="Kaspi Bank", account_name=f"Kaspi {mask}", account_mask=mask, currency=currency,
                         closing_balance_minor=100_000_00, rows=rows, period_from=date(2026, 10, 1),
                         period_to=date(2026, 10, 20))
    with SessionLocal() as db:
        u = db.query(User).filter(User.email == email).one()
        return imports.import_statement(db, u, st, "pdf").id


def _row(day, amount, ref, merchant="Поступление на счет: ИВАНОВ", currency="USD"):
    return ParsedRow(date(2026, 10, day), round(amount * 100), merchant, ref=ref, currency=currency)


def _item(client, h, pid):
    return next(p for p in client.get(f"{API}/planned-payments", headers=h).json() if p["id"] == pid)


def test_the_operation_inside_the_window_confirms_the_income(client):
    h, email = _user(client)
    pid = _planned(client, h)
    _statement(email, [_row(18, 871.68, "d1")])
    p = _item(client, h, pid)
    assert p["status"] == "paid" and p["left"] == 0 and len(p["settlements"]) == 1  # the item takes 870, not 871,68


def test_outside_the_window_or_off_amount_or_two_candidates_nothing(client):
    h, email = _user(client)
    pid = _planned(client, h)
    _statement(email, [_row(2, 870, "early"), _row(18, 700, "less")])
    assert _item(client, h, pid)["status"] == "planned"
    _statement(email, [_row(17, 869, "a"), _row(19, 872, "b")], mask="*6666")  # two fit: the person decides
    assert _item(client, h, pid)["status"] == "planned"


def test_a_regular_payout_is_not_taken_for_a_planned_income(client):
    h, email = _user(client)
    pid = _planned(client, h)
    r = client.post(f"{API}/income-sources", headers=h, json={"name": "Зарплата", "kind": "salary", "amount": 870,
                                                              "dayOfMonth": 18, "currency": "USD"})
    assert r.status_code in (200, 201), r.text
    for i in client.get(f"{API}/income-sources", headers=h).json():
        client.patch(f"{API}/income-sources/{i['id']}", headers=h, json={"confirmed": True})
    _statement(email, [_row(18, 870, "pay", merchant="Зарплата")])
    assert _item(client, h, pid)["status"] == "planned"


def test_a_wrong_link_can_be_taken_back_and_is_not_made_again(client):
    h, email = _user(client)
    pid = _planned(client, h)
    batch = _statement(email, [_row(18, 870, "d1")])
    s = _item(client, h, pid)["settlements"][0]
    r = client.delete(f"{API}/planned-payments/{pid}/settlements/{s['transactionId']}", headers=h)
    assert r.status_code == 200 and r.json()["status"] == "planned" and r.json()["settlements"] == []
    _statement(email, [_row(18, 870, "d1")])  # the same statement again: nothing new, so no link
    assert _item(client, h, pid)["status"] == "planned"
    assert client.delete(f"{API}/planned-payments/{pid}/settlements/{s['transactionId']}", headers=h).status_code == 404
    with SessionLocal() as db:
        assert db.query(PlannedSettlement).filter(PlannedSettlement.planned_id == int(pid)).count() == 0
    assert batch
