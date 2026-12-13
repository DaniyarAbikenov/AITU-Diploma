"""Undoing one statement import (services/import_undo.py, SoT-017): the person is where they were before the upload,
and the same statement can then be uploaded to the right account with every row and no copies."""
import uuid
from datetime import date

from app.core.db import SessionLocal
from app.models import Account, AccountCheckpoint, ImportBatch, MerchantRule, ObligationLink, Transaction, User
from app.parsers.base import ParsedRow, ParsedStatement
from app.services import imports
from tests.conftest import API


def _user(client):
    email = f"undo-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": "secret-test-12", "name": "Тест"})
    return {"Authorization": f"Bearer {r.cookies['session']}"}, email


def _card(day_from=1, mask="*1111", balance=50_000, rows=None):
    rows = rows or [ParsedRow(date(2026, 9, d), -1000_00 * d, f"Магазин {d}", ref=f"doc-{d}") for d in (3, 5, 7)]
    return ParsedStatement(bank="Halyk Bank", account_name=f"Halyk карта {mask}", account_mask=mask,
                           closing_balance_minor=balance * 100, rows=rows,
                           period_from=date(2026, 9, day_from), period_to=date(2026, 9, 30))


def _load(email, st, target="auto"):
    with SessionLocal() as db:
        u = db.query(User).filter(User.email == email).one()
        b = imports.import_statement(db, u, st, "pdf", target=target)
        return b.id, b.account_id, b.parsed, b.duplicates


def _state(client, h):
    accs = {a["id"]: (a["name"], a["balance"], a["numberMask"]) for a in client.get(f"{API}/accounts", headers=h).json()}
    txs = sorted((t["date"], t["amount"], t["merchant"], t["accountId"])
                 for t in client.get(f"{API}/transactions", headers=h).json())
    cov = client.get(f"{API}/coverage", headers=h).json()["accounts"]
    return accs, txs, cov


def _undo(client, h, batch_id, count=None):
    if count is None:
        count = client.get(f"{API}/imports/{batch_id}/undo", headers=h).json()["operations"]
    return client.delete(f"{API}/imports/{batch_id}?confirmCount={count}", headers=h)


def test_undo_from_a_wrong_existing_account_then_upload_to_the_right_one(client):
    h, email = _user(client)
    own = client.post(f"{API}/accounts", headers=h, json={"bank": "Kaspi Bank", "name": "Мой Kaspi", "kind": "current",
                                                          "balance": 100_000}).json()
    client.post(f"{API}/transactions", headers=h, json={"accountId": own["id"], "date": "2026-10-02", "amount": -500,
                                                        "merchant": "Кофе", "category": "cafe"})
    before = _state(client, h)
    batch_id, acc_id, added, _ = _load(email, _card(), target=own["id"])  # the wrong account
    assert acc_id == int(own["id"]) and added == 3
    with SessionLocal() as db:
        acc = db.get(Account, acc_id)
        assert acc.number_mask == "*1111"  # the statement took the account
        assert db.query(AccountCheckpoint).filter(AccountCheckpoint.batch_id == batch_id).count() == 1

    items = client.get(f"{API}/imports", headers=h).json()
    assert [(i["id"], i["accountId"], i["parsed"]) for i in items] == [(str(batch_id), own["id"], 3)]
    preview = client.get(f"{API}/imports/{batch_id}/undo", headers=h).json()
    assert preview == {"operations": 3, "edited": 0, "linked": 0, "transfers": 0, "checkpoint": True,
                       "removesAccount": False, "legacy": False}
    assert _undo(client, h, batch_id, count=2).status_code == 409  # the number must be confirmed
    r = _undo(client, h, batch_id)
    assert r.status_code == 200, r.text

    assert _state(client, h) == before  # balance, link, operations and coverage as before the upload
    assert client.get(f"{API}/imports", headers=h).json() == []
    # the next upload of this card is no longer glued to the wrong account: a new one, every row, no copies
    _, right, added, dup = _load(email, _card())
    assert right != acc_id and (added, dup) == (3, 0)
    _, again, added, dup = _load(email, _card())
    assert again == right and (added, dup) == (0, 3)


def test_an_account_the_import_created_goes_with_it(client):
    h, email = _user(client)
    batch_id, acc_id, _, _ = _load(email, _card(), target="new")
    assert client.get(f"{API}/imports/{batch_id}/undo", headers=h).json()["removesAccount"] is True
    assert _undo(client, h, batch_id).status_code == 200
    assert client.get(f"{API}/accounts", headers=h).json() == []
    assert client.get(f"{API}/transactions", headers=h).json() == []


def test_a_later_statement_of_the_same_account_keeps_the_account_its_link_and_balance(client):
    h, email = _user(client)
    first, acc_id, _, _ = _load(email, _card(balance=50_000))
    oct_rows = [ParsedRow(date(2026, 10, 4), -700_00, "Аптека", ref="doc-o4")]
    st = _card(balance=40_000, rows=oct_rows)
    st.period_from, st.period_to = date(2026, 10, 1), date(2026, 10, 15)
    _, same, _, _ = _load(email, st)
    assert same == acc_id
    assert _undo(client, h, first).status_code == 200
    accs = client.get(f"{API}/accounts", headers=h).json()
    assert [(a["id"], a["balance"], a["numberMask"]) for a in accs] == [(str(acc_id), 40_000, "*1111")]
    assert [t["merchant"] for t in client.get(f"{API}/transactions", headers=h).json()] == ["Аптека"]


def test_the_balance_falls_back_to_the_previous_known_one(client):
    h, email = _user(client)
    first, acc_id, _, _ = _load(email, _card(balance=50_000))
    st = _card(balance=40_000, rows=[ParsedRow(date(2026, 10, 4), -700_00, "Аптека")])
    st.period_from, st.period_to = date(2026, 10, 1), date(2026, 10, 15)
    second, _, _, _ = _load(email, st)
    assert client.get(f"{API}/accounts", headers=h).json()[0]["balance"] == 40_000
    assert _undo(client, h, second).status_code == 200
    assert client.get(f"{API}/accounts", headers=h).json()[0]["balance"] == 50_000


def test_links_and_transfer_pairs_go_the_persons_rules_stay(client):
    h, email = _user(client)
    card_rows = [ParsedRow(date(2026, 9, 10), -30_000_00, "Рассрочка iPhone"),
                 ParsedRow(date(2026, 9, 12), -50_000_00, "Перевод на депозит", category="transfers")]
    _, card, _, _ = _load(email, _card(rows=card_rows))
    dep = ParsedStatement(bank="Kaspi Bank", account_name="Kaspi Депозит", account_mask="*9999",
                          closing_balance_minor=50_000_00, period_from=date(2026, 9, 1), period_to=date(2026, 9, 30),
                          rows=[ParsedRow(date(2026, 9, 12), 50_000_00, "Пополнение с карты", category="transfers")])
    dep_batch, dep_acc, _, _ = _load(email, dep)
    ob = client.post(f"{API}/obligations", headers=h, json={"name": "Рассрочка iPhone", "kind": "installment",
                                                            "amount": 30_000, "dayOfMonth": 10}).json()
    assert client.post(f"{API}/obligations/{ob['id']}/match-rules", headers=h,
                       json={"pattern": "рассрочка*iphone"}).status_code == 201
    with SessionLocal() as db:
        u = db.query(User).filter(User.email == email).one()
        db.add(MerchantRule(user_id=u.id, merchant="Магазин 3", category_id="food"))
        db.commit()
        pair = db.query(Transaction).filter(Transaction.account_id == card, Transaction.amount_minor == -50_000_00).one()
        assert pair.transfer_group is not None
        card_batch = pair.batch_id
    assert client.get(f"{API}/imports/{dep_batch}/undo", headers=h).json()["transfers"] == 1
    assert _undo(client, h, dep_batch).status_code == 200
    with SessionLocal() as db:
        pair = db.query(Transaction).filter(Transaction.account_id == card, Transaction.amount_minor == -50_000_00).one()
        assert pair.transfer_group is None  # the card side stays, without a pair
        assert db.get(Account, dep_acc) is None
    assert client.get(f"{API}/imports/{card_batch}/undo", headers=h).json()["linked"] == 1
    assert _undo(client, h, card_batch).status_code == 200
    with SessionLocal() as db:
        u = db.query(User).filter(User.email == email).one()
        assert db.query(ObligationLink).filter(ObligationLink.obligation_id == int(ob["id"])).count() == 0
        assert db.query(MerchantRule).filter(MerchantRule.user_id == u.id).count() == 1  # a decision of the person
    obs = client.get(f"{API}/obligations", headers=h).json()
    assert [o["name"] for o in obs if o["id"] == ob["id"]] == ["Рассрочка iPhone"]  # the plan stays


def _as_old(*batch_ids):
    """As imports made before 2026-12-10: nothing recorded on their checkpoints or batches, and the account an import
    created left unconfirmed (imports confirm their accounts at once only since 2026-12-12)."""
    with SessionLocal() as db:
        for batch_id in batch_ids:
            db.query(AccountCheckpoint).filter(AccountCheckpoint.batch_id == batch_id).update({"batch_id": None})
            b = db.get(ImportBatch, batch_id)
            if (b.account_before or {}).get("created"):
                db.get(Account, b.account_id).confirmed = False
            b.account_before = None
        db.commit()


def test_an_old_import_in_a_wrong_account_gives_back_balance_and_link(client):
    h, email = _user(client)
    own = client.post(f"{API}/accounts", headers=h, json={"bank": "Halyk Bank", "name": "Карта", "kind": "current",
                                                          "balance": 10_000}).json()
    before = _state(client, h)
    batch_id, _, _, _ = _load(email, _card(), target=own["id"])
    _as_old(batch_id)
    preview = client.get(f"{API}/imports/{batch_id}/undo", headers=h).json()
    assert preview["checkpoint"] is True and preview["legacy"] is True and preview["removesAccount"] is False
    assert _undo(client, h, batch_id).status_code == 200
    assert _state(client, h) == before  # balance 10 000 and no number link: the next statement asks again


def test_an_old_repeated_upload_does_not_take_the_balance_of_the_first(client):
    h, email = _user(client)
    first, acc_id, _, _ = _load(email, _card())
    repeat, _, added, _ = _load(email, _card())
    assert added == 0
    _as_old(first, repeat)
    assert client.get(f"{API}/imports/{repeat}/undo", headers=h).json()["checkpoint"] is False
    assert client.get(f"{API}/imports/{first}/undo", headers=h).json()["checkpoint"] is True
    assert _undo(client, h, repeat).status_code == 200
    accs = client.get(f"{API}/accounts", headers=h).json()
    assert [(a["balance"], a["numberMask"]) for a in accs] == [(50_000, "*1111")]  # the first upload is whole


def test_an_old_import_that_created_the_account_takes_it_away(client):
    h, email = _user(client)
    batch_id, _, _, _ = _load(email, _card())
    _as_old(batch_id)
    assert client.get(f"{API}/imports/{batch_id}/undo", headers=h).json()["removesAccount"] is True
    assert _undo(client, h, batch_id).status_code == 200
    assert client.get(f"{API}/accounts", headers=h).json() == []


def test_old_imports_of_one_card_keep_the_link_while_one_of_them_stays(client):
    h, email = _user(client)
    first, acc_id, _, _ = _load(email, _card())
    st = _card(balance=40_000, rows=[ParsedRow(date(2026, 10, 4), -700_00, "Аптека")])
    st.period_from, st.period_to = date(2026, 10, 1), date(2026, 10, 15)
    second, _, _, _ = _load(email, st)
    _as_old(first, second)
    assert _undo(client, h, second).status_code == 200
    accs = client.get(f"{API}/accounts", headers=h).json()
    assert [(a["id"], a["balance"], a["numberMask"]) for a in accs] == [(str(acc_id), 50_000, "*1111")]
    _, again, _, _ = _load(email, st)
    assert again == acc_id  # the card still finds its account


def test_someone_elses_import_is_not_found(client):
    h, email = _user(client)
    other, _ = _user(client)
    batch_id, _, _, _ = _load(email, _card())
    assert client.get(f"{API}/imports/{batch_id}/undo", headers=other).status_code == 404
    assert client.delete(f"{API}/imports/{batch_id}?confirmCount=3", headers=other).status_code == 404
    assert client.get(f"{API}/imports", headers=other).json() == []
    assert len(client.get(f"{API}/transactions", headers=h).json()) == 3


def test_operations_move_only_to_an_account_of_the_same_currency(client):
    h, _ = _user(client)
    kzt = client.post(f"{API}/accounts", headers=h, json={"bank": "K", "name": "Тенге", "kind": "current"}).json()
    usd = client.post(f"{API}/accounts", headers=h, json={"bank": "K", "name": "Доллары", "kind": "current",
                                                          "currency": "USD"}).json()
    r = client.post(f"{API}/accounts/{kzt['id']}/move-operations", headers=h, json={"targetAccountId": usd["id"]})
    assert r.status_code == 422


def test_confirming_old_imported_accounts_keeps_undo_taking_the_account_away(client):
    h, email = _user(client)
    own = client.post(f"{API}/accounts", headers=h, json={"bank": "Halyk Bank", "name": "Карта", "kind": "current",
                                                          "balance": 10_000}).json()
    into_own, _, _, _ = _load(email, _card(mask="*2222"), target=own["id"])
    created, acc_id, _, _ = _load(email, _card())
    _as_old(into_own, created)
    with SessionLocal() as db:
        assert db.get(Account, acc_id).confirmed is False
        imports.confirm_imported_accounts(db)
        assert imports.confirm_imported_accounts(db) == 0  # idempotent
        assert db.get(Account, acc_id).confirmed is True
        assert db.get(ImportBatch, into_own).account_before is None  # its account was the person's own
    assert all(a["confirmed"] for a in client.get(f"{API}/accounts", headers=h).json())
    preview = client.get(f"{API}/imports/{created}/undo", headers=h).json()
    assert preview["legacy"] is True and preview["removesAccount"] is True
    assert _undo(client, h, created).status_code == 200
    assert [a["id"] for a in client.get(f"{API}/accounts", headers=h).json()] == [own["id"]]
    assert client.get(f"{API}/imports/{into_own}/undo", headers=h).json()["removesAccount"] is False
