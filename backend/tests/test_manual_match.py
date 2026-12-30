"""A spending typed in by hand and the same one loaded from a statement are offered as one spending, never merged on
their own (services/manual_match.py). Today is 2026-10-20 (APP_AS_OF in conftest); synthetic people."""
from datetime import date

from app.core.db import SessionLocal
from app.models import User
from app.parsers.base import ParsedRow, ParsedStatement
from app.services import imports
from tests.conftest import API

BASE = f"{API}/transactions/manual-duplicates"


def _statement(email, rows, mask="*5555"):
    st = ParsedStatement(bank="Kaspi Bank", account_name=f"Kaspi {mask}", account_mask=mask, currency="KZT",
                         closing_balance_minor=500_000_00, rows=rows, period_from=date(2026, 10, 1),
                         period_to=date(2026, 10, 20))
    with SessionLocal() as db:
        u = db.query(User).filter(User.email == email).one()
        imports.import_statement(db, u, st, "pdf")


def _row(day, amount, ref, merchant="Покупка: MARWIN"):
    return ParsedRow(date(2026, 10, day), round(amount * 100), merchant, ref=ref, currency="KZT")


def _manual(client, h, acc, day, amount, **kw):
    r = client.post(f"{API}/transactions", headers=h, json={
        "accountId": acc, "date": f"2026-10-{day:02d}", "amount": amount, "merchant": "Подарок родителям",
        "category": "shopping", **kw})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _setup(new_user, client, manual_day=16, manual_amount=-18200):
    email = None
    # the e-mail is not returned by the fixture: read it back from the only user
    with SessionLocal() as db:
        email = db.query(User).order_by(User.id.desc()).first().email
    _statement(email, [_row(17, -18200, "d1")])
    acc = client.get(f"{API}/accounts", headers=new_user).json()[0]["id"]
    return acc, _manual(client, new_user, acc, manual_day, manual_amount, note="маме")


def _imported_id(client, h):
    return next(t["id"] for t in client.get(f"{API}/transactions", headers=h).json() if t["merchant"] != "Подарок родителям")


def test_same_amount_same_account_within_two_days_is_offered(client, new_user):
    _setup(new_user, client)
    found = client.get(BASE, headers=new_user).json()
    assert len(found) == 1 and found[0]["importedId"] == _imported_id(client, new_user)


def test_other_amount_or_far_date_is_not_offered(client, new_user):
    _setup(new_user, client, manual_day=14)  # three days away
    assert client.get(BASE, headers=new_user).json() == []
    h2 = new_user
    acc = client.get(f"{API}/accounts", headers=h2).json()[0]["id"]
    _manual(client, h2, acc, 17, -18000)
    assert client.get(BASE, headers=h2).json() == []


def test_confirm_cancels_the_manual_row_and_keeps_its_category(client, new_user):
    _setup(new_user, client)
    pair = client.get(BASE, headers=new_user).json()[0]
    assert client.post(f"{BASE}/confirm", headers=new_user, json=pair).status_code == 200
    ops = {t["id"]: t for t in client.get(f"{API}/transactions", headers=new_user).json()}
    assert ops[pair["manualId"]]["voided"] is True
    assert ops[pair["importedId"]]["categoryId"] == "shopping" and ops[pair["importedId"]]["note"] == "маме"
    assert client.get(BASE, headers=new_user).json() == []
    assert client.post(f"{BASE}/confirm", headers=new_user, json=pair).status_code == 409  # already done


def test_dismiss_keeps_both_and_is_not_asked_again(client, new_user):
    _setup(new_user, client)
    pair = client.get(BASE, headers=new_user).json()[0]
    assert client.post(f"{BASE}/dismiss", headers=new_user, json=pair).status_code == 200
    assert client.get(BASE, headers=new_user).json() == []
    ops = {t["id"]: t for t in client.get(f"{API}/transactions", headers=new_user).json()}
    assert not ops[pair["manualId"]]["voided"] and not ops[pair["importedId"]]["voided"]


def test_one_imported_operation_pairs_with_one_manual_row_only(client, new_user):
    acc, first = _setup(new_user, client)
    _manual(client, new_user, acc, 15, -18200)  # a second manual row, two days away: the closer one wins
    found = client.get(BASE, headers=new_user).json()
    assert [p["manualId"] for p in found] == [first]


def test_other_users_ids_are_refused(client, new_user):
    _setup(new_user, client)
    pair = client.get(BASE, headers=new_user).json()[0]
    r = client.post(f"{API}/auth/register", json={"email": "other-mm@example.com", "password": "secret-test-12", "name": "Т"})
    other = {"Authorization": f"Bearer {r.cookies['session']}"}
    assert client.post(f"{BASE}/confirm", headers=other, json=pair).status_code in (404, 409)
