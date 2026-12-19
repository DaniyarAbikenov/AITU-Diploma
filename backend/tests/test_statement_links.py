"""A statement the person assigned to an account by hand keeps going there (services/statement_links.py)."""
import uuid
from datetime import date

from app.core.db import SessionLocal
from app.models import Account, StatementLink, User
from app.parsers.base import ParsedRow, ParsedStatement
from app.services import imports, statement_links
from tests.conftest import API


def _user(client):
    email = f"link-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": "secret-test-12", "name": "Тест"})
    return {"Authorization": f"Bearer {r.cookies['session']}"}, email


def _card(mask="*1111", month=9):
    rows = [ParsedRow(date(2026, month, d), -1000_00 * d, f"Магазин {month}-{d}", ref=f"doc-{month}-{d}") for d in (3, 5)]
    return ParsedStatement(bank="Halyk Bank", account_name=f"Halyk карта {mask}", account_mask=mask,
                           closing_balance_minor=50_000_00, rows=rows,
                           period_from=date(2026, month, 1), period_to=date(2026, month, 28))


def _load(email, st, target="auto"):
    with SessionLocal() as db:
        u = db.query(User).filter(User.email == email).one()
        b = imports.import_statement(db, u, st, "pdf", target=target)
        db.commit()
        return b.id, b.account_id


def _acc(client, h, name, bank="Halyk Bank", mask=None):
    body = {"bank": bank, "name": name, "kind": "current", "balance": 1000}
    return client.post(f"{API}/accounts", headers=h, json=body).json()["id"]


def _links(client, h):
    return client.get(f"{API}/imports/links", headers=h).json()


def test_manual_choice_is_remembered_even_when_the_account_has_another_key(client):
    h, email = _user(client)
    wrong = _acc(client, h, "Не та карта")
    with SessionLocal() as db:  # the account was added with a wrong link of its own
        a = db.get(Account, int(wrong))
        a.statement_key, a.number_mask = "Halyk Bank|*9999", "*9999"
        db.commit()
    _, acc1 = _load(email, _card(month=9), target=wrong)
    assert acc1 == int(wrong)
    _, acc2 = _load(email, _card(month=10))  # auto: no choice made now
    assert acc2 == int(wrong)
    assert len(_links(client, h)) == 1


def test_no_link_when_automatic_match_already_agrees(client):
    h, email = _user(client)
    _, first = _load(email, _card(month=9))  # creates the account by number
    _load(email, _card(month=10), target=str(first))
    assert _links(client, h) == []


def test_preview_does_not_ask_again_for_a_remembered_statement(client):
    h, email = _user(client)
    own = _acc(client, h, "Моя карта")
    _load(email, _card(month=9), target=own)
    with SessionLocal() as db:
        u = db.query(User).filter(User.email == email).one()
        acc, how = imports.match_account(db, u, _card(month=11))
    assert acc.id == int(own) and how == "saved"


def test_change_and_reset(client):
    h, email = _user(client)
    a, b = _acc(client, h, "A"), _acc(client, h, "B")
    _load(email, _card(month=9), target=a)
    link = _links(client, h)[0]
    assert link["accountId"] == a and link["label"] == "*1111" and link["bank"] == "Halyk Bank"
    r = client.patch(f"{API}/imports/links/{link['id']}", headers=h, json={"accountId": b})
    assert r.status_code == 200 and r.json()["accountId"] == b
    assert _load(email, _card(month=10))[1] == int(b)
    assert client.delete(f"{API}/imports/links/{link['id']}", headers=h).status_code == 200
    assert _links(client, h) == []
    with SessionLocal() as db:  # without the answer, A is found as before: it took the card's number from the statement
        u = db.query(User).filter(User.email == email).one()
        found, how = imports.match_account(db, u, _card(month=11))
    assert found.id == int(a) and how == "number"


def test_choosing_another_account_replaces_the_answer_and_new_forgets_it(client):
    h, email = _user(client)
    a, b = _acc(client, h, "A"), _acc(client, h, "B")
    _load(email, _card(month=9), target=a)
    _load(email, _card(month=10), target=b)
    assert [x["accountId"] for x in _links(client, h)] == [b]
    _, fresh = _load(email, _card(month=11), target="new")
    assert _links(client, h) == []
    assert fresh not in (int(a), int(b))


def test_links_are_per_user(client):
    h1, e1 = _user(client)
    h2, e2 = _user(client)
    own = _acc(client, h1, "A")
    _load(e1, _card(month=9), target=own)
    link = _links(client, h1)[0]
    assert _links(client, h2) == []
    assert client.delete(f"{API}/imports/links/{link['id']}", headers=h2).status_code == 404
    assert client.patch(f"{API}/imports/links/{link['id']}", headers=h2, json={"accountId": own}).status_code == 404
    with SessionLocal() as db:
        u2 = db.query(User).filter(User.email == e2).one()
        _, how = imports.match_account(db, u2, _card(month=10))
    assert how is None


def test_undo_of_the_import_takes_the_answer_back_and_deleting_the_account_drops_it(client):
    h, email = _user(client)
    a, b = _acc(client, h, "A"), _acc(client, h, "B")
    batch, _ = _load(email, _card(month=9), target=a)
    n = client.get(f"{API}/imports/{batch}/undo", headers=h).json()["operations"]
    assert client.delete(f"{API}/imports/{batch}?confirmCount={n}", headers=h).status_code == 200
    assert _links(client, h) == []
    _load(email, _card(month=10), target=b)
    assert len(_links(client, h)) == 1
    assert client.delete(f"{API}/accounts/{b}?operations=detach", headers=h).status_code == 200
    with SessionLocal() as db:
        assert db.query(StatementLink).filter(StatementLink.account_id == int(b)).count() == 0
    assert _links(client, h) == []


def test_currency_is_part_of_the_key(client):
    h, email = _user(client)
    own = _acc(client, h, "A")
    _load(email, _card(month=9), target=own)
    with SessionLocal() as db:
        u = db.query(User).filter(User.email == email).one()
        key = imports.fit(_card().statement_key, Account.statement_key)
        assert statement_links.account_for(db, u, key, None).id == int(own)
        assert statement_links.account_for(db, u, key, "USD") is None
