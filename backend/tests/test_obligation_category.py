"""A payment linked to an obligation takes the obligation's category (services/matching.inherit_categories); the
user's own category of the operation wins. Synthetic data only."""
import uuid
from datetime import date

import pytest
from sqlalchemy import select

from app.core.db import SessionLocal
from app.models import Obligation, Transaction, User
from app.parsers.base import ParsedRow, ParsedStatement
from app.services import imports, matching
from tests.conftest import API

FEE = "Оплата: Пенсионные взносы за себя ИИН 000000000000"


def ok(r, code=200):
    assert r.status_code == code, r.text
    return r.json()


@pytest.fixture()
def h(client):
    email = f"obcat-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": "secret-test-12", "name": "Т"})
    return {"Authorization": f"Bearer {r.cookies['session']}", "x-email": email}


def _import(h, rows):
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == h["x-email"]))
        imports.import_statement(db, u, ParsedStatement(bank="kaspi", account_name="Gold", rows=rows))
        return {t.merchant: t.id for t in db.scalars(select(Transaction).where(Transaction.user_id == u.id))}


def _tx(tx_id):
    with SessionLocal() as db:
        t = db.get(Transaction, tx_id)
        return t.category_id, t.category_source, t.needs_review


def _tax(client, h, category=None):
    body = {"name": "Взносы", "kind": "tax", "amount": 21000, "dayOfMonth": 20}
    if category:
        body["category"] = category
    ob = ok(client.post(f"{API}/obligations", headers=h, json=body), 201)["id"]
    ok(client.post(f"{API}/obligations/{ob}/match-rules", headers=h, json={"pattern": "пенсионные взносы"}), 201)
    return ob


def test_linked_payment_takes_the_category_of_its_obligation(client, h):
    ids = _import(h, [ParsedRow(date(2026, 10, 20), -2100000, FEE)])
    assert _tx(ids[FEE])[:2] == ("taxes", "model")  # the word list knows pension contributions
    ob = _tax(client, h)
    assert _tx(ids[FEE]) == ("taxes", matching.INHERITED, False)
    # the obligation without a category got the one of its kind
    with SessionLocal() as db:
        assert db.get(Obligation, ob).category_id == "taxes"
    summary = ok(client.get(f"{API}/dashboard/summary", headers=h, params={"month": "2026-10"}))
    assert {c["categoryId"]: c["amount"] for c in summary["topCategories"]}.get("taxes") == 21000


def test_the_users_own_category_is_never_overwritten(client, h):
    ids = _import(h, [ParsedRow(date(2026, 10, 20), -2100000, FEE)])
    ok(client.patch(f"{API}/transactions/{ids[FEE]}", headers=h, json={"category": "health"}))
    _tax(client, h)
    assert _tx(ids[FEE])[:2] == ("health", "user")
    # and a change by hand after the link wins too
    ids2 = _import(h, [ParsedRow(date(2026, 11, 20), -2100000, FEE + " ноябрь")])
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == h["x-email"]))
        matching.sync(db, u)
        db.commit()
    assert _tx(ids2[FEE + " ноябрь"])[0] == "taxes"
    ok(client.patch(f"{API}/transactions/{ids2[FEE + ' ноябрь']}", headers=h, json={"category": "education"}))
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == h["x-email"]))
        matching.sync(db, u)
        db.commit()
    assert _tx(ids2[FEE + " ноябрь"])[:2] == ("education", "user")


def test_obligation_category_set_by_the_user_wins_over_its_kind(client, h):
    ids = _import(h, [ParsedRow(date(2026, 10, 20), -2100000, FEE)])
    ob = _tax(client, h, category="health")
    assert _tx(ids[FEE])[0] == "health"
    ok(client.patch(f"{API}/obligations/{ob}", headers=h, json={"category": "education"}))
    assert _tx(ids[FEE])[0] == "education"


def test_unlinked_payment_goes_back_to_the_dictionary(client, h):
    ids = _import(h, [ParsedRow(date(2026, 10, 20), -2100000, FEE)])
    ob = _tax(client, h)
    assert _tx(ids[FEE])[0] == "taxes"
    ok(client.post(f"{API}/obligations/{ob}/payments/{ids[FEE]}/reject", headers=h))
    assert _tx(ids[FEE])[:2] == ("taxes", "model")  # back to the word list


@pytest.mark.parametrize("kind,category", [("credit", "credit"), ("installment", "credit"), ("utility", "housing"),
                                           ("rent", "housing"), ("subscription", "subscriptions"), ("tax", "taxes"),
                                           ("education", "education")])
def test_obligation_without_category_gets_the_one_of_its_kind(client, h, kind, category):
    ob = ok(client.post(f"{API}/obligations", headers=h, json={"name": "П", "kind": kind, "amount": 1000,
                                                                "dayOfMonth": 5}), 201)["id"]
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == h["x-email"]))
        matching.sync(db, u)
        db.commit()
        assert db.get(Obligation, ob).category_id == category


def test_backfill_is_idempotent(client, h):
    ids = _import(h, [ParsedRow(date(2026, 10, 20), -2100000, FEE)])
    _tax(client, h)
    with SessionLocal() as db:
        t = db.get(Transaction, ids[FEE])
        t.category_id, t.category_source = "other", "model"  # as it was before the rule existed
        db.commit()
        assert matching.backfill_inherited_categories(db) >= 1
        assert matching.backfill_inherited_categories(db) == 0
    assert _tx(ids[FEE])[0] == "taxes"


def test_loan_payments_stay_loans_even_when_the_obligation_is_filed_under_purchases(client, h):
    """Repaying an instalment (early repayments too) is a loan payment, not a purchase: the engines read "credit" as a
    fixed payment, and the month-end card names it."""
    pay = "Оплата Kaspi Кредита"
    ids = _import(h, [ParsedRow(date(2026, 10, 25), -2856200, pay), ParsedRow(date(2026, 10, 28), -9000000, pay + " досрочно")])
    ob = ok(client.post(f"{API}/obligations", headers=h, json={"name": "Рассрочка", "kind": "installment", "amount": 28562,
                                                                "dayOfMonth": 25, "category": "shopping"}), 201)["id"]
    ok(client.post(f"{API}/obligations/{ob}/match-rules", headers=h, json={"pattern": "kaspi кредит"}), 201)
    assert _tx(ids[pay])[0] == "credit" and _tx(ids[pay + " досрочно"])[0] == "credit"
    with SessionLocal() as db:
        assert db.get(Obligation, ob).category_id == "shopping"  # the user's choice for the obligation is kept
