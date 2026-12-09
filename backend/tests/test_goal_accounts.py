"""An account for goals: in capital, not spendable, and money put into it for a goal is never spending."""
import uuid

from app.core.config import as_of
from app.core.db import SessionLocal
from app.models import User
from app.services.ledger import build_context
from tests.conftest import API


def _user(client):
    email = f"fg-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": "secret-test-12", "name": "Тест"})
    return {"Authorization": f"Bearer {r.cookies['session']}"}, email


def _acc(client, h, **kw):
    body = {"bank": "Kaspi Bank", "name": "Gold", "kind": "current", "balance": 200000, "balanceAsOf": "2026-10-01", **kw}
    r = client.post(f"{API}/accounts", headers=h, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _expense(client, h):
    return client.get(f"{API}/dashboard/summary?month={as_of().isoformat()[:7]}", headers=h).json()["expense"]


def _put(client, h, src, dst, amount, **kw):
    r = client.post(f"{API}/transfers", headers=h, json={"fromAccountId": src["id"], "toAccountId": dst["id"], "amount": amount,
                    "date": as_of().isoformat(), "requestId": uuid.uuid4().hex, **kw})
    assert r.status_code == 201, r.text
    return r.json()


def test_the_flag_is_off_by_default_and_can_be_switched(client):
    h, _ = _user(client)
    a = _acc(client, h)
    assert a["forGoals"] is False
    assert _acc(client, h, name="Копилка", kind="savings", forGoals=True)["forGoals"] is True
    on = client.patch(f"{API}/accounts/{a['id']}", headers=h, json={"forGoals": True}).json()
    assert on["forGoals"] is True and on["countTopups"] is False
    assert client.patch(f"{API}/accounts/{a['id']}", headers=h, json={"forGoals": False}).json()["forGoals"] is False


def test_money_for_goals_stays_in_capital_but_out_of_the_spendable_pool(client):
    h, email = _user(client)
    cur = _acc(client, h)
    _acc(client, h, name="Накопления", kind="deposit", balance=300000, forGoals=True)
    _acc(client, h, name="Копилка", kind="current", balance=50000, forGoals=True)  # a current account marked for goals
    plan = client.get(f"{API}/money-plan", headers=h).json()
    assert plan["liquid"] == 200000  # only the unmarked current account
    accs = client.get(f"{API}/accounts", headers=h).json()
    assert sum(a["balance"] for a in accs) == 550000 and cur["balance"] == 200000  # capital keeps all of it
    with SessionLocal() as db:
        user = db.query(User).filter(User.email == email).one()
        assert build_context(db, user, as_of()).balance == 200000  # the forecast starts from spendable money


def test_putting_money_in_for_a_goal_is_not_spending_whatever_count_topups_says(client):
    h, _ = _user(client)
    cur = _acc(client, h)
    box = _acc(client, h, name="Накопления", kind="savings", balance=0, countTopups=True, forGoals=True)
    plain = _acc(client, h, name="Другой депозит", kind="savings", balance=0)
    client.post(f"{API}/goals", headers=h, json={"name": "Отпуск", "target": 300000, "saved": 0, "monthly": 30000, "deadline": "2027-06"})
    goal = client.get(f"{API}/goals", headers=h).json()[-1]
    before = _expense(client, h)
    _put(client, h, cur, box, 40000, goalId=goal["id"])
    _put(client, h, cur, box, 5000)  # without a goal: still money for goals, still not spending
    assert _expense(client, h) == before
    assert client.get(f"{API}/goals", headers=h).json()[-1]["saved"] == 40000

    # the rule of an ordinary savings account is unchanged
    client.patch(f"{API}/accounts/{plain['id']}", headers=h, json={"countTopups": True})
    _put(client, h, cur, plain, 7000)
    assert _expense(client, h) == before + 7000

    # taking the mark off hands the account back to its own rule; marking again turns the spending off
    client.patch(f"{API}/accounts/{box['id']}", headers=h, json={"forGoals": False})
    assert _expense(client, h) == before + 7000 + 45000
    client.patch(f"{API}/accounts/{box['id']}", headers=h, json={"forGoals": True})
    assert _expense(client, h) == before + 7000


def test_a_mask_does_not_turn_a_move_into_the_goals_account_into_spending(client):
    h, _ = _user(client)
    cur = _acc(client, h)
    box = _acc(client, h, name="Накопления", kind="savings", balance=0, forGoals=True)
    before = _expense(client, h)
    client.post(f"{API}/savings-masks", headers=h, json={"pattern": "перевод на накопления"})
    _put(client, h, cur, box, 9000)
    assert _expense(client, h) == before


def test_an_old_database_gets_the_column_switched_off():
    from sqlalchemy import create_engine, text
    from sqlalchemy.pool import StaticPool

    from app.core.db import Base
    from app.core.migrate import add_missing_columns

    engine = create_engine("sqlite://", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with engine.begin() as c:  # the table as it was before the column
        c.execute(text("INSERT INTO accounts (id, user_id, bank, name, currency, balance_minor) VALUES (1, 1, 'K', 'Gold', 'KZT', 0)"))
        c.execute(text("ALTER TABLE accounts DROP COLUMN for_goals"))
    assert add_missing_columns(engine) == ["accounts.for_goals"]
    with engine.connect() as c:
        assert not c.execute(text("SELECT for_goals FROM accounts")).scalar()
