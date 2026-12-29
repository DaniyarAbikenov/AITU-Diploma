"""The account balance follows the newest known balance, whether it came from a statement or was typed in."""
from datetime import date, timedelta

from app.core.config import as_of
from app.core.db import SessionLocal
from app.models import Account, AccountCheckpoint, Transaction
from app.parsers.base import ParsedRow, ParsedStatement
from app.services import imports
from tests.conftest import API
from tests.test_statement_binding import _db_user, _user


def _month(month: int, closing: int, row_day: int = 5) -> ParsedStatement:
    return ParsedStatement(bank="Kaspi Bank", account_name="Kaspi Gold", closing_balance_minor=closing * 100,
                           rows=[ParsedRow(date(2026, month, row_day), -100000, f"Магазин {month}")],
                           period_from=date(2026, month, 1), period_to=date(2026, month, 30))


def _manual_account(client, h, balance: int, on: str) -> str:
    body = {"bank": "Kaspi Bank", "name": "Kaspi Gold", "kind": "current", "balance": balance, "balanceAsOf": on}
    return client.post(f"{API}/accounts", headers=h, json=body).json()["id"]


def _import(email: str, st: ParsedStatement, target: str = "auto") -> None:
    with SessionLocal() as db:
        imports.import_statement(db, _db_user(db, email), st, target=target)


def _account(client, h) -> tuple:
    (a,) = client.get(f"{API}/accounts", headers=h).json()
    return a["balance"], a["balanceAsOf"], a["balanceSource"]


def test_older_statement_does_not_replace_a_newer_manual_balance(client):
    h, email = _user(client)
    acc = _manual_account(client, h, 500000, "2026-10-19")
    _import(email, _month(9, 100000), acc)
    assert _account(client, h) == (500000, "2026-10-19", "manual")
    history = client.get(f"{API}/accounts/{acc}/checkpoints", headers=h).json()
    assert [(c["balance"], c["asOf"]) for c in history] == [(500000, "2026-10-19"), (100000, "2026-09-30")]


def test_newer_statement_replaces_an_older_manual_balance(client):
    h, email = _user(client)
    acc = _manual_account(client, h, 500000, "2026-08-15")
    _import(email, _month(9, 100000), acc)
    assert _account(client, h) == (100000, "2026-09-30", "statement")


def test_importing_a_statement_again_keeps_a_balance_typed_in_later(client):
    h, email = _user(client)
    _import(email, _month(9, 100000))
    (a,) = client.get(f"{API}/accounts", headers=h).json()
    client.post(f"{API}/accounts/{a['id']}/checkpoints", headers=h,
                json={"balance": 70000, "asOf": "2026-10-10", "source": "manual"})
    _import(email, _month(9, 100000))
    assert _account(client, h) == (70000, "2026-10-10", "manual")


def test_a_later_manual_operation_does_not_hide_the_statement_balance(client):
    h, email = _user(client)
    acc = _manual_account(client, h, 500000, "2026-08-15")
    client.post(f"{API}/transactions", headers=h,
                json={"accountId": acc, "date": "2026-10-05", "amount": -3000, "merchant": "Обед", "category": "food",
                      "kind": "expense"})
    _import(email, _month(9, 100000), acc)
    (a,) = client.get(f"{API}/accounts", headers=h).json()
    assert (a["balance"], a["balanceAsOf"], a["currentBalance"]) == (100000, "2026-09-30", 97000)


def test_older_statement_keeps_a_balance_stored_before_balance_history_existed(client):
    h, email = _user(client)
    _import(email, _month(9, 100000))
    with SessionLocal() as db:
        u = _db_user(db, email)
        db.query(AccountCheckpoint).filter(AccountCheckpoint.user_id == u.id).delete()
        db.commit()
    _import(email, _month(7, 40000))
    assert _account(client, h) == (100000, "2026-09-30", "statement")
    with SessionLocal() as db:
        u = _db_user(db, email)
        assert db.query(Account).filter(Account.user_id == u.id).one().balance_minor == 10000000
        assert db.query(Transaction).filter(Transaction.user_id == u.id).count() == 2


def _statement_ending_today() -> ParsedStatement:
    today = as_of()
    return ParsedStatement(bank="Kaspi Bank", account_name="Kaspi Gold", closing_balance_minor=500000 * 100,
                           rows=[ParsedRow(today - timedelta(days=3), -100000, "Магазин")],
                           period_from=today - timedelta(days=30), period_to=today)


def test_an_operation_added_today_moves_a_statement_balance_ending_today(client):
    # the statement ends today: an operation the user adds afterwards for today is not in it
    h, email = _user(client)
    _import(email, _statement_ending_today())
    (a,) = client.get(f"{API}/accounts", headers=h).json()
    client.post(f"{API}/transactions", headers=h,
                json={"accountId": a["id"], "date": as_of().isoformat(), "amount": 87000, "merchant": "Премия",
                      "category": "income", "kind": "income_other"})
    (a,) = client.get(f"{API}/accounts", headers=h).json()
    assert (a["balance"], a["currentBalance"]) == (500000, 587000)


def test_an_operation_for_the_day_of_a_balance_typed_in_is_already_in_it(client):
    # the user enters «now» and then settles today's payment: it is part of the entered balance (forecast tests rely on it)
    h, _ = _user(client)
    acc = _manual_account(client, h, 500000, as_of().isoformat())
    client.post(f"{API}/transactions", headers=h,
                json={"accountId": acc, "date": as_of().isoformat(), "amount": -87000, "merchant": "Курс",
                      "category": "education", "kind": "expense"})
    (a,) = client.get(f"{API}/accounts", headers=h).json()
    assert a["currentBalance"] == 500000
