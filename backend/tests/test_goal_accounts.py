"""What a deposit is for: the type «накопительный» and a goal linked to the account (the flag «для целей» is gone).

A deposit that is neither «накопительный» nor linked to a goal is spendable money: its open part is in the daily limit.
A «накопительный» account or a deposit linked to a goal stays in capital, out of the daily limit, and money put into a
goal's deposit is never spending."""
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
    body = {"bank": "Kaspi Bank", "name": "Gold", "kind": "current", "balance": 200000, "balanceAsOf": as_of().isoformat(), **kw}
    r = client.post(f"{API}/accounts", headers=h, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _goal(client, h, account=None, name="Отпуск"):
    body = {"name": name, "target": 3_000_000, "saved": 0, "monthly": 30000, "deadline": "2027-06"}
    if account is not None:
        body["accountId"] = account["id"]
    assert client.post(f"{API}/goals", headers=h, json=body).status_code == 201
    return next(g for g in client.get(f"{API}/goals", headers=h).json() if g["name"] == name)


def _expense(client, h):
    return client.get(f"{API}/dashboard/summary?month={as_of().isoformat()[:7]}", headers=h).json()["expense"]


def _put(client, h, src, dst, amount, **kw):
    r = client.post(f"{API}/transfers", headers=h, json={"fromAccountId": src["id"], "toAccountId": dst["id"], "amount": amount,
                    "date": as_of().isoformat(), "requestId": uuid.uuid4().hex, **kw})
    assert r.status_code == 201, r.text
    return r.json()


def test_the_flag_for_goals_is_gone_from_the_api(client):
    h, _ = _user(client)
    a = _acc(client, h, forGoals=True)  # an old client may still send it: ignored
    assert "forGoals" not in a
    patched = client.patch(f"{API}/accounts/{a['id']}", headers=h, json={"forGoals": True}).json()
    assert "forGoals" not in patched and patched["kind"] == "current"


def test_a_free_deposit_is_in_the_daily_limit_a_savings_one_and_a_goals_one_are_not(client):
    h, email = _user(client)
    _acc(client, h)  # 200 000 on the card
    free = _acc(client, h, name="Депозит", kind="deposit", balance=100000)
    _acc(client, h, name="Копилка", kind="savings", balance=70000)  # «накопительный»
    flat = _acc(client, h, name="На квартиру", kind="deposit", balance=300000)
    _goal(client, h, flat, "Квартира")
    _acc(client, h, name="Срочный", kind="deposit", balance=50000, frozenUntil="2099-01-01", frozenAmount=40000)
    plan = client.get(f"{API}/money-plan", headers=h).json()
    # card + free deposit + the open part of the frozen one; the savings account and the goal's deposit are out
    assert plan["liquid"] == 200000 + 100000 + 10000
    assert plan["accounts"]["onGoalAccounts"] == 300000
    accs = client.get(f"{API}/accounts", headers=h).json()
    assert sum(a["balance"] for a in accs) == 720000  # capital keeps all of it
    trace = client.get(f"{API}/explain/safe_daily", headers=h).json()
    assert "Депозит" in str(trace) and "На квартиру" not in str(trace) and "Копилка" not in str(trace)
    with SessionLocal() as db:
        user = db.query(User).filter(User.email == email).one()
        # the money of a gap: everything open except the goal's deposit
        assert build_context(db, user, as_of()).balance == 200000 + 100000 + 70000 + 10000

    # the goal lets the deposit go: it is free money again; linking a goal takes it out once more
    flat_goal = next(g for g in client.get(f"{API}/goals", headers=h).json() if g["name"] == "Квартира")
    client.patch(f"{API}/goals/{flat_goal['id']}", headers=h, json={"accountId": None})
    assert client.get(f"{API}/money-plan", headers=h).json()["liquid"] == 610000
    client.patch(f"{API}/goals/{flat_goal['id']}", headers=h, json={"accountId": free["id"]})
    assert client.get(f"{API}/money-plan", headers=h).json()["liquid"] == 510000


def test_putting_money_into_a_goals_deposit_is_not_spending_whatever_count_topups_says(client):
    h, _ = _user(client)
    cur = _acc(client, h)
    box = _acc(client, h, name="Накопления", kind="deposit", balance=0, countTopups=True)
    plain = _acc(client, h, name="Другой депозит", kind="savings", balance=0)
    goal = _goal(client, h, box)
    before = _expense(client, h)
    _put(client, h, cur, box, 40000)
    _put(client, h, cur, box, 5000)
    assert _expense(client, h) == before

    # the rule of an ordinary savings account is unchanged
    client.patch(f"{API}/accounts/{plain['id']}", headers=h, json={"countTopups": True})
    _put(client, h, cur, plain, 7000)
    assert _expense(client, h) == before + 7000

    # unlinking hands the account back to its own rule; linking again turns the spending off
    client.patch(f"{API}/goals/{goal['id']}", headers=h, json={"accountId": None})
    assert _expense(client, h) == before + 7000 + 45000
    client.patch(f"{API}/goals/{goal['id']}", headers=h, json={"accountId": box["id"]})
    assert _expense(client, h) == before + 7000
    # deleting the goal frees the account too
    assert client.delete(f"{API}/goals/{goal['id']}", headers=h).status_code == 200
    assert _expense(client, h) == before + 7000 + 45000


def test_a_mask_does_not_turn_a_move_into_a_goals_deposit_into_spending(client):
    h, _ = _user(client)
    cur = _acc(client, h)
    box = _acc(client, h, name="Накопления", kind="deposit", balance=0)
    _goal(client, h, box)
    before = _expense(client, h)
    client.post(f"{API}/savings-masks", headers=h, json={"pattern": "перевод на накопления"})
    _put(client, h, cur, box, 9000)
    assert _expense(client, h) == before


def test_an_old_database_keeps_the_meaning_of_the_old_marks():
    """The old marks become the type or stay with the goal link: no account marked «для целей» becomes spendable."""
    from sqlalchemy import create_engine, text
    from sqlalchemy.pool import StaticPool

    from app.core.db import Base
    from app.core.migrate import add_missing_columns, retire_for_goals

    engine = create_engine("sqlite://", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with engine.begin() as c:  # the table as it was while the flag existed
        c.execute(text("ALTER TABLE accounts ADD COLUMN for_goals BOOLEAN DEFAULT 0 NOT NULL"))
        rows = [(1, "deposit", 1, 1), (2, "deposit", 1, 1), (3, "current", 1, 0), (4, "savings", 1, 1),
                (5, "deposit", 0, 1), (6, None, 1, 0)]
        for i, kind, fg, ct in rows:
            c.execute(text("INSERT INTO accounts (id, user_id, bank, name, currency, balance_minor, kind, for_goals, "
                           "count_topups) VALUES (:i, 1, 'K', 'A', 'KZT', 0, :k, :fg, :ct)"),
                      {"i": i, "k": kind, "fg": fg, "ct": ct})
        c.execute(text("INSERT INTO goals (id, user_id, name, target_minor, saved_minor, monthly_minor, deadline, "
                       "account_id) VALUES (1, 1, 'Квартира', 100, 0, 0, '2027-01', 1)"))
    assert add_missing_columns(engine) == []  # runs the retirement on start
    with engine.connect() as c:
        got = {r[0]: (r[1], bool(r[2]), bool(r[3])) for r in
               c.execute(text("SELECT id, kind, count_topups, for_goals FROM accounts ORDER BY id"))}
    assert got == {
        1: ("deposit", True, False),   # linked to a goal: the link keeps it out of the limit
        2: ("savings", False, False),  # marked, no goal: «накопительный», top-ups stay own money as before
        3: ("savings", False, False),  # a current account marked for goals
        4: ("savings", False, False),
        5: ("deposit", True, False),   # never marked: untouched
        6: ("savings", False, False),  # no type yet
    }
    assert retire_for_goals(engine) == 0  # a second run changes nothing
