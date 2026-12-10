"""Regular payments found in statements are proposed, not added (DP-44): confirm -> an obligation of the plan,
"not mine" -> never proposed again, a payment the plan already has (another name, a mask) -> not proposed."""
import uuid
from datetime import date

import pytest

from app.core.db import SessionLocal
from app.models import User
from app.parsers.base import ParsedRow, ParsedStatement
from app.services.imports import import_statement
from tests.conftest import API


@pytest.fixture()
def person(client):
    email = f"rec-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": "secret-test-12", "name": "Т"})
    return {"Authorization": f"Bearer {r.cookies['session']}"}, email


def months(*payments, first=5, n=4):
    """Each payment (name, tenge, day) once a month in the n months from May 2026."""
    rows = [ParsedRow(date(2026, first + i, day), -amount * 100, name) for i in range(n) for name, amount, day in payments]
    return ParsedStatement(bank="Kaspi Bank", account_name="Gold", rows=rows, account_mask="*7001")


def load(email, st):
    with SessionLocal() as db:
        import_statement(db, db.query(User).filter_by(email=email).one(), st)


def obligations(client, h):
    return {o["name"]: o for o in client.get(f"{API}/obligations", headers=h).json()}


def test_found_payments_wait_for_a_decision(client, person):
    h, email = person
    load(email, months(("Аренда ИП Иванов", 150_000, 5), ("Spotify", 1_990, 17)))
    found = obligations(client, h)
    assert {n: (o["detected"], o["confirmed"], o["kind"]) for n, o in found.items()} == {
        "Аренда ИП Иванов": (True, False, "rent"), "Spotify": (True, False, "subscription")}
    assert found["Аренда ИП Иванов"]["amount"] == 150_000 and found["Аренда ИП Иванов"]["dayOfMonth"] == 5
    ok = client.patch(f"{API}/obligations/{found['Аренда ИП Иванов']['id']}", headers=h, json={"confirmed": True})
    assert ok.status_code == 200 and ok.json()["confirmed"] is True
    no = client.patch(f"{API}/obligations/{found['Spotify']['id']}", headers=h, json={"rejected": True})
    assert no.json()["rejected"] is True
    # the next statements bring the same payments: nothing new is proposed, the decisions stay
    load(email, months(("Аренда ИП Иванов", 150_000, 5), ("Spotify", 1_990, 17), first=9, n=2))
    again = obligations(client, h)
    assert len(client.get(f"{API}/obligations", headers=h).json()) == 2
    assert (again["Аренда ИП Иванов"]["confirmed"], again["Spotify"]["rejected"]) == (True, True)


def test_a_payment_the_plan_has_under_another_name_is_not_proposed(client, person):
    h, email = person
    client.post(f"{API}/obligations", headers=h, json={"name": "Квартира", "kind": "rent", "amount": 150_000,
                                                       "dayOfMonth": 6})
    load(email, months(("Аренда ИП Петров", 151_000, 5)))
    assert list(obligations(client, h)) == ["Квартира"]


def test_operations_tied_to_a_payment_by_a_mask_are_not_proposed(client, person):
    h, email = person
    ob = client.post(f"{API}/obligations", headers=h, json={"name": "Кредит", "kind": "credit", "amount": 50_000,
                                                            "dayOfMonth": 20}).json()
    client.post(f"{API}/obligations/{ob['id']}/match-rules", headers=h, json={"pattern": "halyk*кредит"})
    load(email, months(("Halyk Кредит наличными", 87_500, 15)))  # another amount and day, but the mask ties it
    assert list(obligations(client, h)) == ["Кредит"]
