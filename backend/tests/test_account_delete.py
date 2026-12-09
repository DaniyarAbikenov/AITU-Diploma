"""Deleting an account: the three ways to treat its operations, and what stays consistent afterwards."""
import pytest
from sqlalchemy import create_engine, text

from tests.conftest import API

pytestmark = pytest.mark.usefixtures("client")


def _acc(client, h, name, balance=100_000, currency="KZT", kind="current"):
    r = client.post(f"{API}/accounts", headers=h, json={"bank": "Kaspi", "name": name, "currency": currency, "kind": kind,
                                                       "balance": balance, "balanceAsOf": "2026-10-19"})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _tx(client, h, acc, amount, merchant="Магазин", date="2026-10-10", kind=None):
    body = {"accountId": acc, "date": date, "amount": amount, "merchant": merchant}
    if kind:
        body["kind"] = kind
    r = client.post(f"{API}/transactions", headers=h, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _ops(client, h, **q):
    r = client.get(f"{API}/transactions", headers=h, params=q)
    assert r.status_code == 200
    return r.json()


def _accounts(client, h):
    return {a["id"]: a for a in client.get(f"{API}/accounts", headers=h).json()}


def test_empty_account_deletes_without_a_choice(client, new_user):
    a = _acc(client, new_user, "Пустой")
    usage = client.get(f"{API}/accounts/{a}/usage", headers=new_user).json()
    assert usage["operations"] == 0 and usage["checkpoints"] == 1
    r = client.delete(f"{API}/accounts/{a}", headers=new_user)
    assert r.status_code == 200 and r.json()["mode"] == "none"
    assert a not in _accounts(client, new_user)


def test_operations_need_a_choice(client, new_user):
    a = _acc(client, new_user, "С операциями")
    _tx(client, new_user, a, -1000)
    r = client.delete(f"{API}/accounts/{a}", headers=new_user)
    assert r.status_code == 422
    assert a in _accounts(client, new_user)


def test_detach_keeps_history_without_account_and_balances_untouched(client, new_user):
    a, b = _acc(client, new_user, "Старый"), _acc(client, new_user, "Живой", balance=50_000)
    t = _tx(client, new_user, a, -2500, "Кофейня")
    before = _accounts(client, new_user)[b]
    r = client.delete(f"{API}/accounts/{a}", headers=new_user, params={"operations": "detach"})
    assert r.status_code == 200 and r.json()["operations"] == 1
    rows = _ops(client, new_user, unassigned=True)
    assert [x["id"] for x in rows] == [t["id"]] and rows[0]["accountId"] is None
    assert _accounts(client, new_user)[b]["currentBalance"] == before["currentBalance"]
    # the history endpoints and the numbers still work with an operation without an account
    for path in ("/transactions", "/resilience", "/forecast", "/safe-to-spend", "/insights"):
        assert client.get(f"{API}{path}", headers=new_user).status_code in (200, 404), path


def test_attach_later_and_currency_guard(client, new_user):
    a, usd = _acc(client, new_user, "Тенге"), _acc(client, new_user, "Доллары", currency="USD")
    t = _tx(client, new_user, a, -700)
    client.delete(f"{API}/accounts/{a}", headers=new_user, params={"operations": "detach"})
    bad = client.post(f"{API}/transactions/attach", headers=new_user, json={"accountId": usd})
    assert bad.status_code == 422
    c = _acc(client, new_user, "Новый тенге")
    ok = client.post(f"{API}/transactions/attach", headers=new_user, json={"accountId": c, "ids": [t["id"]]})
    assert ok.status_code == 200 and ok.json()["attached"] == 1
    assert _ops(client, new_user, unassigned=True) == []
    assert _ops(client, new_user, account=c)[0]["accountId"] == c


def test_move_to_another_account_same_currency_only(client, new_user):
    a, b = _acc(client, new_user, "Из"), _acc(client, new_user, "В")
    usd = _acc(client, new_user, "USD", currency="USD")
    _tx(client, new_user, a, -300)
    assert client.delete(f"{API}/accounts/{a}", headers=new_user, params={"operations": "move", "moveTo": usd}).status_code == 422
    assert client.delete(f"{API}/accounts/{a}", headers=new_user, params={"operations": "move"}).status_code == 422
    r = client.delete(f"{API}/accounts/{a}", headers=new_user, params={"operations": "move", "moveTo": b})
    assert r.status_code == 200
    assert len(_ops(client, new_user, account=b)) == 1


def test_delete_with_operations_requires_exact_count(client, new_user):
    a = _acc(client, new_user, "Удаляемый")
    _tx(client, new_user, a, -100)
    _tx(client, new_user, a, 500, "Подарок")
    p = {"operations": "delete"}
    assert client.delete(f"{API}/accounts/{a}", headers=new_user, params=p).status_code == 409
    assert client.delete(f"{API}/accounts/{a}", headers=new_user, params={**p, "confirmCount": 1}).status_code == 409
    assert a in _accounts(client, new_user)
    r = client.delete(f"{API}/accounts/{a}", headers=new_user, params={**p, "confirmCount": 2})
    assert r.status_code == 200 and r.json()["operations"] == 2
    assert _ops(client, new_user) == []


def test_transfer_between_accounts(client, new_user):
    a, b = _acc(client, new_user, "Откуда"), _acc(client, new_user, "Куда")
    r = client.post(f"{API}/transfers", headers=new_user, json={"requestId": "req-del-1", "fromAccountId": a,
                                                              "toAccountId": b, "amount": 1000, "date": "2026-10-10"})
    assert r.status_code == 201, r.text
    usage = client.get(f"{API}/accounts/{a}/usage", headers=new_user).json()
    assert usage["transferLegs"] == 1
    # detach: the pair stays visible, the other side keeps its group
    client.delete(f"{API}/accounts/{a}", headers=new_user, params={"operations": "detach"})
    rows = {x["accountId"]: x for x in _ops(client, new_user)}
    assert set(rows) == {None, b} and rows[None]["transferGroup"] == rows[b]["transferGroup"]


def test_merging_a_transfer_pair_into_one_account_dissolves_it(client, new_user):
    a, b = _acc(client, new_user, "Откуда"), _acc(client, new_user, "Куда")
    client.post(f"{API}/transfers", headers=new_user, json={"requestId": "req-del-2", "fromAccountId": a,
                                                          "toAccountId": b, "amount": 1000, "date": "2026-10-10"})
    r = client.delete(f"{API}/accounts/{a}", headers=new_user, params={"operations": "move", "moveTo": b})
    assert r.status_code == 200 and r.json()["dissolvedTransfers"] == 1
    assert all(x["transferGroup"] is None and x["accountId"] == b for x in _ops(client, new_user))


def test_delete_removes_the_pair_and_keeps_other_side_as_history(client, new_user):
    a, b = _acc(client, new_user, "Откуда"), _acc(client, new_user, "Куда")
    client.post(f"{API}/transfers", headers=new_user, json={"requestId": "req-del-3", "fromAccountId": a,
                                                          "toAccountId": b, "amount": 1000, "date": "2026-10-10"})
    client.delete(f"{API}/accounts/{a}", headers=new_user, params={"operations": "delete", "confirmCount": 1})
    rows = _ops(client, new_user)
    assert len(rows) == 1 and rows[0]["accountId"] == b and rows[0]["transferGroup"] is None


def test_planned_payment_does_not_block_deletion(client, new_user):
    a = _acc(client, new_user, "Платёжный")
    r = client.post(f"{API}/planned-payments", headers=new_user, json={"name": "Страховка", "amount": 5000,
                                                                       "dueOn": "2026-11-10", "accountId": a})
    assert r.status_code == 201, r.text
    assert client.get(f"{API}/accounts/{a}/usage", headers=new_user).json()["plannedPayments"] == 1
    assert client.delete(f"{API}/accounts/{a}", headers=new_user).status_code == 200
    planned = client.get(f"{API}/planned-payments", headers=new_user).json()
    assert planned and planned[0]["accountId"] is None


def test_other_user_cannot_delete_or_see(client, new_user):
    import uuid
    a = _acc(client, new_user, "Мой")
    other = client.post(f"{API}/auth/register", json={"email": f"o-{uuid.uuid4().hex[:6]}@example.com",
                                                      "password": "secret-test-12", "name": "Чужой"})
    h2 = {"Authorization": f"Bearer {other.cookies['session']}"}
    assert client.delete(f"{API}/accounts/{a}", headers=h2).status_code == 404
    assert client.get(f"{API}/accounts/{a}/usage", headers=h2).status_code == 404


def test_old_database_with_not_null_account_gets_relaxed(tmp_path):
    from sqlalchemy import inspect

    import app.models  # noqa: F401
    from app.core.db import Base
    from app.core.migrate import add_missing_columns

    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    Base.metadata.create_all(engine)
    with engine.begin() as c:  # make it look like a database from before the change
        ddl = c.execute(text("SELECT sql FROM sqlite_master WHERE name='transactions'")).scalar()
        c.execute(text("DROP TABLE transactions"))
        assert "account_id INTEGER," in ddl
        c.execute(text(ddl.replace("account_id INTEGER,", "account_id INTEGER NOT NULL,", 1)))
    col = lambda: next(x for x in inspect(engine).get_columns("transactions") if x["name"] == "account_id")  # noqa: E731
    assert col()["nullable"] is False
    add_missing_columns(engine)
    assert col()["nullable"] is True
    add_missing_columns(engine)  # a second run changes nothing
    assert col()["nullable"] is True
