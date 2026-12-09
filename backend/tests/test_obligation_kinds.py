"""Tax is a kind of mandatory payment, a rate belongs only to a credit, a debt balance to a credit or an installment,
and a utility payment may be the sum of its parts (as of 2026-12-06)."""
import uuid

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session

from app.core.db import Base
from app.core.migrate import add_missing_columns
from app.models import User
from tests.conftest import API


@pytest.fixture()
def h(client):
    r = client.post(f"{API}/auth/register", json={"email": f"k-{uuid.uuid4().hex[:8]}@example.com", "password": "secret-test-12", "name": "Т"})
    return {"Authorization": f"Bearer {r.cookies['session']}"}


def add(client, h, **kw):
    body = {"name": "Платёж", "kind": "tax", "amount": 10_000, "dayOfMonth": 10} | kw
    return client.post(f"{API}/obligations", headers=h, json=body)


def test_tax_is_a_kind_and_counts_in_the_regular_payments(client, h):
    r = add(client, h, name="Налог на имущество")
    assert r.status_code == 201 and r.json()["kind"] == "tax"
    months = client.get(f"{API}/obligations/calendar?months=1", headers=h).json()["months"]
    assert months[0]["regular"] == 10_000 and months[0]["credit"] == 0


def test_a_rate_is_kept_only_for_a_credit_and_a_debt_for_a_credit_or_installment(client, h):
    kw = {"debtLeft": 500_000, "interestRate": 18}
    credit = add(client, h, kind="credit", **kw).json()
    assert (credit["debtLeft"], credit["interestRate"]) == (500_000, 18)
    inst = add(client, h, kind="installment", **kw).json()
    assert (inst["debtLeft"], inst["interestRate"]) == (500_000, None)
    rent = add(client, h, kind="rent", **kw).json()
    assert (rent["debtLeft"], rent["interestRate"]) == (None, None)
    # a credit turned into rent loses both, an edit that does not touch them keeps them
    kept = client.patch(f"{API}/obligations/{credit['id']}", headers=h, json={"name": "Кредит Kaspi"}).json()
    assert (kept["debtLeft"], kept["interestRate"]) == (500_000, 18)
    turned = client.patch(f"{API}/obligations/{credit['id']}", headers=h, json={"kind": "rent"}).json()
    assert (turned["debtLeft"], turned["interestRate"]) == (None, None)


def test_a_utility_is_the_sum_of_its_parts(client, h):
    parts = [{"name": "Интернет", "amount": 5_000}, {"name": "Свет", "amount": 7_500}, {"name": "Вода", "amount": 2_500}]
    o = add(client, h, kind="utility", amount=1, subItems=parts).json()
    assert o["amount"] == 15_000 and o["baseAmount"] == 15_000
    assert [(i["name"], i["amount"]) for i in o["subItems"]] == [("Интернет", 5_000), ("Свет", 7_500), ("Вода", 2_500)]
    # editing the parts moves the total, removing the last part leaves the amount as it was
    o = client.patch(f"{API}/obligations/{o['id']}", headers=h, json={"subItems": parts[:2]}).json()
    assert o["amount"] == 12_500 and len(o["subItems"]) == 2
    o = client.patch(f"{API}/obligations/{o['id']}", headers=h, json={"subItems": []}).json()
    assert o["amount"] == 12_500 and o["subItems"] is None
    assert [x["subItems"] for x in client.get(f"{API}/obligations", headers=h).json() if x["id"] == o["id"]] == [None]


def test_only_a_utility_has_parts(client, h):
    parts = [{"name": "Налог", "amount": 1_000}]
    assert add(client, h, kind="tax", subItems=parts).status_code == 422
    o = add(client, h, kind="utility", subItems=parts).json()
    turned = client.patch(f"{API}/obligations/{o['id']}", headers=h, json={"kind": "rent"}).json()
    assert turned["subItems"] is None and turned["amount"] == 1_000


def test_a_payment_without_parts_stays_as_it_was(client, h):
    o = add(client, h, kind="utility", amount=20_000).json()
    assert o["subItems"] is None and o["amount"] == 20_000
    o = client.patch(f"{API}/obligations/{o['id']}", headers=h, json={"name": "ЖКУ"}).json()
    assert o["subItems"] is None and o["amount"] == 20_000


def test_the_column_is_added_to_an_old_database_without_touching_rows(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path}/old.db")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(User(id=1, email="a@example.com", password_hash="x", name="A"))
        db.commit()
    with engine.begin() as c:
        c.execute(text("ALTER TABLE obligations DROP COLUMN sub_items"))
        c.execute(text("INSERT INTO obligations (id, user_id, name, kind, amount_minor, day_of_month, confirmed, detected, rejected)"
                       " VALUES (1, 1, 'ЖКУ', 'utility', 2000000, 25, 1, 0, 0)"))
    assert "sub_items" not in {c["name"] for c in inspect(engine).get_columns("obligations")}
    assert "obligations.sub_items" in add_missing_columns(engine)
    with engine.connect() as c:
        row = c.execute(text("SELECT name, amount_minor, sub_items FROM obligations")).one()
    assert tuple(row) == ("ЖКУ", 2000000, None)
