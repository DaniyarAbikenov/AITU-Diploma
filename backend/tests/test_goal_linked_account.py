"""A goal linked to an account (usually a deposit): saved = the account balance (as of 2026-10-20, synthetic data)."""
import uuid
from datetime import date

import pytest

from app.core.config import as_of
from app.core.db import SessionLocal
from app.models import FxRate
from app.services import fx
from tests.conftest import API


def user(client):
    r = client.post(f"{API}/auth/register", json={"email": f"gl-{uuid.uuid4().hex[:8]}@example.com", "password": "secret-test-12", "name": "Т"})
    return {"Authorization": f"Bearer {r.cookies['session']}"}


@pytest.fixture()
def h(client):
    return user(client)


@pytest.fixture()
def usd():
    with SessionLocal() as db:
        fx.store(db, as_of(), {"USD": 500.0})
        db.commit()
    yield
    with SessionLocal() as db:
        if (row := db.get(FxRate, "USD")) is not None:
            db.delete(row)
        db.commit()


def account(client, h, kind="deposit", balance=400_000, currency="KZT", name=None):
    body = {"bank": "K", "name": name or f"{kind}-{uuid.uuid4().hex[:4]}", "kind": kind, "currency": currency}
    if balance is not None:
        body["balance"] = balance
    return client.post(f"{API}/accounts", headers=h, json=body).json()


def new_goal(client, h, name="Квартира", **kw):
    r = client.post(f"{API}/goals", headers=h, json={"name": name, "target": 1_000_000, "saved": 10_000, "monthly": 50_000,
                                                     "deadline": "2027-12", **kw})
    return r


def get(client, h, name="Квартира"):
    return next(g for g in client.get(f"{API}/goals", headers=h).json() if g["name"] == name)


def test_a_linked_goal_shows_the_account_balance_and_its_inflow_this_month(client, h):
    dep = account(client, h, name="Депозит Kaspi")
    assert new_goal(client, h, accountId=dep["id"]).status_code == 201
    g = get(client, h)
    assert (g["linked"], g["accountId"], g["accountName"], g["accountKind"]) == (True, dep["id"], "Депозит Kaspi", "deposit")
    assert (g["saved"], g["accountBalanceAsOf"]) == (400_000, "2026-10-20")  # the balance, not the typed 10 000
    for amount, merchant, day in ((50_000, "Пополнение с карты", "2026-10-05"), (1_200, "Капитализация вознаграждения", "2026-10-10"),
                                  (-5_000, "Снятие", "2026-10-12"), (70_000, "Пополнение", "2026-09-28")):
        assert client.post(f"{API}/transactions", headers=h, json={"accountId": dep["id"], "date": day, "amount": amount,
                                                                   "merchant": merchant}).status_code == 201
    g = get(client, h)
    assert g["savedThisMonth"] == 45_000  # +50 000 − 5 000; interest and September are not in it
    assert g["projection"]["etaMonth"] == "2027-10"  # (1 000 000 − 400 000) / 50 000 = 12 months from October


def test_balance_in_another_currency_is_counted_in_tenge(client, h, usd):
    dep = account(client, h, balance=1_000, currency="USD")
    new_goal(client, h, accountId=dep["id"])
    g = get(client, h)
    assert (g["saved"], g["accountCurrency"]) == (500_000, "USD")
    ex = client.get(f"{API}/explain/goal_saved", headers=h, params={"ref": g["id"]}).json()
    assert ex["value"] == 500_000 and ex["inputs"][0]["ref"] == {"type": "account", "id": dep["id"], "date": "2026-10-20"}
    assert "Остаток счёта" in ex["inputs"][0]["label"] and "USD" in ex["inputs"][0]["note"]


def test_contributions_and_operations_are_refused_for_a_linked_goal(client, h):
    card, dep = account(client, h, "current"), account(client, h)
    new_goal(client, h, accountId=dep["id"])
    g = get(client, h)
    r = client.post(f"{API}/goals/{g['id']}/contributions", headers=h, json={"amount": 5_000, "date": "2026-10-19"})
    assert r.status_code == 409 and "остатку счёта" in r.json()["detail"]
    r = client.post(f"{API}/transfers", headers=h, json={"fromAccountId": card["id"], "toAccountId": dep["id"], "amount": 1_000,
                                                         "date": "2026-10-19", "goalId": g["id"], "requestId": uuid.uuid4().hex})
    assert r.status_code == 409
    legs = client.post(f"{API}/transfers", headers=h, json={"fromAccountId": card["id"], "toAccountId": dep["id"], "amount": 1_000,
                                                            "date": "2026-10-19", "requestId": uuid.uuid4().hex}).json()
    assert client.put(f"{API}/transactions/{legs[0]['id']}/goal", headers=h, json={"goalId": g["id"]}).status_code == 409


def test_one_account_one_goal(client, h):
    dep = account(client, h)
    assert new_goal(client, h, accountId=dep["id"]).status_code == 201
    r = new_goal(client, h, name="Машина", accountId=dep["id"])
    assert r.status_code == 409 and "уже связан" in r.json()["detail"]
    assert all(g["name"] != "Машина" for g in client.get(f"{API}/goals", headers=h).json())  # nothing half-made
    new_goal(client, h, name="Машина")
    other = get(client, h, "Машина")
    assert client.patch(f"{API}/goals/{other['id']}", headers=h, json={"accountId": dep["id"]}).status_code == 409
    first = get(client, h)
    assert client.patch(f"{API}/goals/{first['id']}", headers=h, json={"accountId": dep["id"]}).status_code == 200  # same link


def test_another_persons_account_is_not_found(client, h):
    theirs = account(client, user(client))
    assert new_goal(client, h, accountId=theirs["id"]).status_code == 404
    assert new_goal(client, h, accountId="abc").status_code == 404
    new_goal(client, h)
    g = get(client, h)
    assert client.patch(f"{API}/goals/{g['id']}", headers=h, json={"accountId": theirs["id"]}).status_code == 404
    assert get(client, h)["linked"] is False


def test_unlinking_keeps_the_last_balance_and_contributions_work_again(client, h):
    dep = account(client, h, balance=250_000)
    new_goal(client, h)
    g = get(client, h)
    client.post(f"{API}/goals/{g['id']}/contributions", json={"amount": 5_000, "date": "2026-10-01"}, headers=h)
    linked = client.patch(f"{API}/goals/{g['id']}", headers=h, json={"accountId": dep["id"]}).json()
    assert (linked["saved"], len(linked["contributions"])) == (250_000, 1)  # contributions stay but are not added
    out = client.patch(f"{API}/goals/{g['id']}", headers=h, json={"accountId": None}).json()
    assert (out["linked"], out["saved"], out["accountId"]) == (False, 250_000, None)
    r = client.post(f"{API}/goals/{g['id']}/contributions", json={"amount": 5_000, "date": "2026-10-19"}, headers=h)
    assert r.status_code == 201 and r.json()["saved"] == 255_000
    assert client.patch(f"{API}/goals/{g['id']}", headers=h, json={"name": "Своя квартира"}).json()["saved"] == 255_000


def test_deleting_the_account_leaves_an_ordinary_goal_with_the_last_balance(client, h):
    dep = account(client, h, balance=320_000)
    client.post(f"{API}/transactions", headers=h, json={"accountId": dep["id"], "date": "2026-10-19", "amount": 1_000, "merchant": "Пополнение"})
    new_goal(client, h, accountId=dep["id"])
    assert client.delete(f"{API}/accounts/{dep['id']}", headers=h, params={"operations": "delete", "confirmCount": 1}).status_code == 200
    g = get(client, h)
    assert (g["linked"], g["saved"], g["accountId"]) == (False, 320_000, None)
    assert client.post(f"{API}/goals/{g['id']}/contributions", json={"amount": 1, "date": "2026-10-19"}, headers=h).status_code == 201


def test_unknown_balance_falls_back_and_explains_what_is_missing(client, h):
    dep = account(client, h, balance=None)
    new_goal(client, h, accountId=dep["id"])
    g = get(client, h)
    assert (g["linked"], g["saved"], g["accountBalanceAsOf"]) == (True, 10_000, None)
    ex = client.get(f"{API}/explain/goal_saved", headers=h, params={"ref": g["id"]}).json()
    assert ex["value"] is None and ex["missing"] == ["balance"] and ex["how"]


def test_linked_goals_are_backed_in_the_insight_check(client, h):
    from app.insights.evaluators.transactions import r018
    from app.insights.snapshot import Snapshot
    from app.models import User

    dep = account(client, h, balance=300_000)
    new_goal(client, h, accountId=dep["id"])
    new_goal(client, h, name="Отпуск")  # 10 000 recorded, backed by nothing else than the same deposit
    me = client.get(f"{API}/me", headers=h).json()
    with SessionLocal() as db:
        s = Snapshot(db, db.get(User, int(me["id"])), date(2026, 10, 20))
        assert {g.name: g.saved_minor for g in s.goals} == {"Квартира": 300_000_00, "Отпуск": 10_000_00}
        sig = r018(s)
        assert sig.triggered and sig.values["overallocated"]["value_minor"] == 10_000_00  # the deposit already belongs to «Квартира»
