"""Candidates for regular payments: an expense that repeats a week or a month later for the same amount."""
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
    email = f"cand-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": "secret-test-12", "name": "Т"})
    return {"Authorization": f"Bearer {r.cookies['session']}"}, email


def load(email, rows):
    st = ParsedStatement(bank="Kaspi Bank", account_name="Gold", account_mask="*7002",
                         rows=[ParsedRow(d, -a * 100, m) for d, a, m in rows])
    with SessionLocal() as db:
        import_statement(db, db.query(User).filter_by(email=email).one(), st)


def found(client, h):
    return {c["merchant"]: c for c in client.get(f"{API}/obligations/candidates", headers=h).json()}


def test_weekly_and_monthly_repeats_are_candidates(client, person):
    h, email = person
    load(email, [
        (date(2026, 11, 14), 2_990, "Gym Club"), (date(2026, 12, 15), 2_990, "Gym Club"),
        (date(2026, 12, 8), 1_000, "Weekly Box"), (date(2026, 12, 15), 1_000, "Weekly Box"),
        (date(2026, 11, 3), 5_000, "Once Shop"), (date(2026, 12, 20), 5_000, "Once Shop"),
        (date(2026, 12, 21), 900, "Anchor"),
    ])
    c = found(client, h)
    assert set(c) == {"Gym Club", "Weekly Box"}
    assert (c["Gym Club"]["cadence"], c["Gym Club"]["monthlyAmount"]) == ("monthly", 2_990)
    assert (c["Weekly Box"]["cadence"], c["Weekly Box"]["monthlyAmount"]) == ("weekly", 4_333.33)


def test_old_ones_the_plan_has_and_dismissed_ones_are_not_proposed(client, person):
    h, email = person
    load(email, [
        (date(2026, 9, 14), 2_990, "Old Club"), (date(2026, 10, 14), 2_990, "Old Club"),
        (date(2026, 11, 14), 1_500, "Music"), (date(2026, 12, 14), 1_500, "Music"),
        (date(2026, 11, 5), 7_000, "Gas"), (date(2026, 12, 5), 7_000, "Gas"),
    ])
    assert set(found(client, h)) == {"Music", "Gas"}  # Old Club stopped long before the newest operation
    client.post(f"{API}/obligations", headers=h, json={"name": "Gas", "kind": "utility", "amount": 7000, "dayOfMonth": 5})
    r = client.post(f"{API}/obligations/candidates/dismiss", headers=h, json={"merchant": "Music"})
    assert r.status_code == 200
    assert found(client, h) == {}
