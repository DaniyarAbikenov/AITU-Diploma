"""Debt-to-income with income in another currency: a dollar salary typed by hand is income of the month in tenge
at the rate of its day (it was left out: only tenge operations of the income category were read)."""
import uuid
from datetime import date

import pytest

from app.core.config import as_of
from app.core.db import SessionLocal
from app.insights.snapshot import Snapshot
from app.models import FxRateHistory, User
from app.parsers.base import ParsedRow, ParsedStatement
from app.services.imports import import_statement
from tests.conftest import API
from tests.test_fx import rates  # noqa: F401 (USD 450 on 2026-10-01, 470 today)


@pytest.fixture()
def september_rate(rates):  # noqa: F811
    with SessionLocal() as db:
        db.add(FxRateHistory(currency="USD", rate_date=date(2026, 9, 1), rate=460.0))
        db.commit()
    yield
    with SessionLocal() as db:  # the history `rates` writes too: later tests expect no rate on these days
        db.query(FxRateHistory).filter(FxRateHistory.rate_date.in_([date(2026, 9, 1), date(2026, 10, 1), as_of()])).delete()
        db.commit()


@pytest.fixture()
def person(client):
    """A fresh user, deleted afterwards: dollar operations of September left behind would make the rate backfill of
    other tests ask for more days."""
    email = f"dti-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": "secret-test-12", "name": "Т"})
    h = {"Authorization": f"Bearer {r.cookies['session']}"}
    yield h, email
    assert client.post(f"{API}/me/delete-account", headers=h, json={"password": "secret-test-12"}).status_code == 200


def test_a_dollar_salary_typed_by_hand_is_income_in_tenge(client, september_rate, person):
    h, email = person
    with SessionLocal() as db:
        u = db.query(User).filter_by(email=email).one()
        import_statement(db, u, ParsedStatement(bank="Kaspi Bank", account_name="Kaspi USD", currency="USD", rows=[
            ParsedRow(date(2026, 9, 3), 480_00, "Перевод от Upwork", currency="USD"),
            ParsedRow(date(2026, 9, 19), 587_50, "Перевод от Upwork", currency="USD")]))
    for t in client.get(f"{API}/transactions", headers=h).json():
        r = client.patch(f"{API}/transactions/{t['id']}/kind", headers=h, json={"kind": "income_salary"})
        assert r.status_code == 200
    card = client.post(f"{API}/accounts", headers=h, json={"bank": "K", "name": "Карта", "kind": "current",
                                                           "balance": 0}).json()
    client.post(f"{API}/transactions", headers=h, json={"accountId": card["id"], "date": "2026-09-10",
                                                        "amount": -119_836, "merchant": "Кредит", "category": "credit"})
    sept = next(p for p in client.get(f"{API}/obligations/dti-history", headers=h).json() if p["month"] == "2026-09")
    income = (480 + 587.5) * 460  # 491 050 ₸ at the rate of September, not 1 067,5 ₸
    assert (sept["income"], sept["debt"], sept["status"]) == (income, 119_836, "ok")
    assert sept["dti"] == round(119_836 / income, 3)
    pays = client.get(f"{API}/obligations/dti-payments", headers=h, params={"month": "2026-09"}).json()
    assert [p["amount"] for p in pays] == [119_836]
    # the smart cards read the same income
    with SessionLocal() as db:
        s = Snapshot(db, db.query(User).filter_by(email=email).one())
        assert s.income_minor(date(2026, 9, 1), date(2026, 9, 30)) == round(income * 100)
