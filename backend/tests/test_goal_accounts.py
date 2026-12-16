"""What a deposit is for: the type «накопительный» and a goal linked to the account (the flag «для целей» is gone).

A deposit that is neither «накопительный» nor linked to a goal is spendable money: its open part is in the daily limit.
A «накопительный» account or a deposit linked to a goal stays in capital, out of the daily limit. Money put into a
goal's deposit is never spending; money put into a «накопительный» account always is, goal or not."""
import uuid
from datetime import timedelta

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
    plain = _acc(client, h, name="Другой депозит", kind="deposit", balance=0)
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


def test_a_savings_account_counts_every_top_up_goal_or_not_and_ignores_the_mark(client):
    h, _ = _user(client)
    cur = _acc(client, h, balanceAsOf=(as_of() - timedelta(days=1)).isoformat())  # today's transfer moves the card
    box = _acc(client, h, name="Копилка", kind="savings", balance=0, countTopups=False)
    assert box["countTopups"] is True
    patched = client.patch(f"{API}/accounts/{box['id']}", headers=h, json={"countTopups": False}).json()
    assert patched["countTopups"] is True
    before = _expense(client, h)
    limit = lambda: client.get(f"{API}/money-plan", headers=h).json()["plan"]["limitDaily"]  # noqa: E731
    start = client.get(f"{API}/money-plan", headers=h).json()["liquid"]
    _put(client, h, cur, box, 50000)
    assert _expense(client, h) == before + 50000
    # the limit drops once: the money left the card, the mark takes nothing on top
    assert client.get(f"{API}/money-plan", headers=h).json()["liquid"] == start - 50000
    once = limit()
    goal = _goal(client, h, box, "Квартира")
    assert _expense(client, h) == before + 50000 and limit() == once
    client.patch(f"{API}/goals/{goal['id']}", headers=h, json={"accountId": None})
    assert _expense(client, h) == before + 50000


def test_changing_the_type_marks_past_operations_again_both_ways(client):
    h, _ = _user(client)
    cur = _acc(client, h)
    other = _acc(client, h, name="Вторая карта", balance=0)
    before = _expense(client, h)
    _put(client, h, cur, other, 12000)
    assert _expense(client, h) == before
    client.patch(f"{API}/accounts/{other['id']}", headers=h, json={"kind": "savings"})
    assert _expense(client, h) == before + 12000
    client.patch(f"{API}/accounts/{other['id']}", headers=h, json={"kind": "current"})
    assert _expense(client, h) == before


def test_old_top_ups_are_rebuilt_once(client):
    from sqlalchemy import select, update

    from app.core.migrate import resync_savings_topups
    from app.models import SystemVariable, Transaction

    h, email = _user(client)
    cur = _acc(client, h)
    box = _acc(client, h, name="Копилка", kind="savings", balance=0)
    _goal(client, h, box)
    before = _expense(client, h)
    _put(client, h, cur, box, 8000)
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        # as the database of the old rule kept it: not spending
        db.execute(update(Transaction).where(Transaction.user_id == user.id).values(savings_topup=False))
        db.execute(update(SystemVariable).where(SystemVariable.key == "migration.savings_topups").values(value=None))
        db.commit()
    assert _expense(client, h) == before

    def untouched():  # what the rebuild of the flag must not move: the reserve, the forecast, debt-to-income, the limit
        plan = client.get(f"{API}/money-plan", headers=h).json()
        forecast = client.get(f"{API}/forecast/balance?days=30", headers=h).json()
        dti = client.get(f"{API}/obligations/dti-history", headers=h).json()
        return plan["accounts"]["reserve"]["days"], plan["plan"]["limitDaily"], forecast, dti

    was = untouched()
    with SessionLocal() as db:
        assert resync_savings_topups(db) >= 1
    assert _expense(client, h) == before + 8000
    assert untouched() == was
    with SessionLocal() as db:
        assert resync_savings_topups(db) == 0
    assert _expense(client, h) == before + 8000


def test_a_frozen_savings_account_leaves_only_the_open_part_until_the_date(client):
    h, _ = _user(client)
    _acc(client, h)
    box = _acc(client, h, name="Копилка", kind="savings", balance=1_000_000, frozenUntil="2099-01-01", frozenAmount=600_000)
    assert (box["frozenAmount"], box["availableBalance"]) == (600_000, 400_000)
    assert client.patch(f"{API}/me", headers=h, json={"essentialExpenses": 100_000}).status_code == 200

    def reserve():
        plan = client.get(f"{API}/money-plan", headers=h).json()
        return plan["accounts"]["savings"], plan["accounts"]["reserve"]["days"]

    assert reserve() == (400_000, 120)
    after = client.patch(f"{API}/accounts/{box['id']}", headers=h,
                         json={"frozenUntil": (as_of() - timedelta(days=1)).isoformat()}).json()
    assert after["availableBalance"] == 1_000_000
    assert reserve() == (1_000_000, 300)


def test_the_goal_is_chosen_from_the_account_too(client):
    h, _ = _user(client)
    _acc(client, h)  # 200 000 on the card
    box = _acc(client, h, name="Копилка", kind="savings", balance=70_000)
    second = _acc(client, h, name="Вторая", kind="savings", balance=10_000)
    dep = _acc(client, h, name="Депозит", kind="deposit", balance=300_000)
    flat, trip = _goal(client, h, name="Квартира"), _goal(client, h, name="Отпуск")

    def goals():
        return {g["name"]: (g["accountId"], g["saved"]) for g in client.get(f"{API}/goals", headers=h).json()}

    def choose(account, goal_id):
        return client.patch(f"{API}/accounts/{account['id']}", headers=h, json={"goalId": goal_id})

    assert choose(box, flat["id"]).status_code == 200
    assert goals()["Квартира"] == (box["id"], 70_000)
    assert choose(box, flat["id"]).status_code == 200 and goals()["Квартира"] == (box["id"], 70_000)  # the same again
    client.patch(f"{API}/accounts/{box['id']}", headers=h, json={"name": "Копилка 2"})
    assert goals()["Квартира"][0] == box["id"]  # not sent: unchanged
    # the goal moves to another account; another goal takes the free one
    assert choose(second, flat["id"]).status_code == 200
    assert goals()["Квартира"] == (second["id"], 10_000)
    assert choose(second, trip["id"]).status_code == 200
    assert goals()["Отпуск"] == (second["id"], 10_000)
    assert goals()["Квартира"] == (None, 10_000)  # keeps the last balance as saved
    assert choose(second, None).status_code == 200
    assert goals()["Отпуск"] == (None, 10_000)

    liquid = lambda: client.get(f"{API}/money-plan", headers=h).json()["liquid"]  # noqa: E731
    assert liquid() == 500_000
    assert choose(dep, flat["id"]).status_code == 200
    assert liquid() == 200_000  # the goal's deposit leaves «можно тратить»

    other, _ = _user(client)
    foreign = _goal(client, other, name="Чужая")
    assert choose(box, foreign["id"]).status_code == 404
    assert choose(box, "999999").status_code == 404
