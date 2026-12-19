"""«Мой путь»: stations, XP and level on the server (fresh users, as of 2026-10-20)."""
import uuid

import pytest
from sqlalchemy import create_engine, inspect, select

from app.core.db import SessionLocal
from tests.conftest import API


@pytest.fixture()
def h(client):
    r = client.post(f"{API}/auth/register", json={"email": f"pt-{uuid.uuid4().hex[:8]}@example.com",
                                                 "password": "secret-test-12", "name": "Тест"})
    return {"Authorization": f"Bearer {r.cookies['session']}"}


def sync(client, h):
    r = client.post(f"{API}/path/sync", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def status(p):
    return {s["id"]: s["status"] for s in p["stations"]}


def acc(client, h, balance=300_000, on="2026-10-19", **kw):
    r = client.post(f"{API}/accounts", headers=h, json={"bank": "Kaspi Bank", "name": "Gold", "kind": "current",
                                                       "balance": balance, "balanceAsOf": on, **kw})
    assert r.status_code == 201, r.text
    return r.json()


def plan(client, h):
    assert client.post(f"{API}/income-sources", headers=h, json={"name": "Зарплата", "amount": 400_000, "dayOfMonth": 5}).status_code == 201
    assert client.post(f"{API}/obligations", headers=h, json={"name": "Аренда", "kind": "rent", "amount": 100_000, "dayOfMonth": 25}).status_code == 201


def test_a_new_user_starts_at_level_one_with_the_first_station_current(client, h):
    p = client.get(f"{API}/path", headers=h).json()
    assert (p["xp"], p["level"], p["levelXp"], p["levelSize"]) == (0, 1, 0, 50)
    assert [s["id"] for s in p["stations"]] == ["accounts", "plan", "week", "reserve", "month"]
    assert status(p) == {"accounts": "current", "plan": "ahead", "week": "ahead", "reserve": "ahead", "month": "ahead"}
    assert p["companionHidden"] is False and p["current"] == "accounts"
    s = sync(client, h)
    assert s["xp"] == 0 and s["new"] == [] and s["levelUp"] is False


def test_get_never_pays_only_sync_does(client, h):
    acc(client, h)
    assert client.get(f"{API}/path", headers=h).json()["xp"] == 0
    s = sync(client, h)
    assert s["xp"] == 15 and [n["id"] for n in s["new"]] == ["accounts"]
    assert client.get(f"{API}/path", headers=h).json()["xp"] == 15


def test_repeating_the_action_pays_once(client, h):
    acc(client, h)
    assert sync(client, h)["xp"] == 15
    for _ in range(3):
        again = sync(client, h)
        assert again["xp"] == 15 and again["new"] == []
    acc(client, h)  # a second account is not a second reward
    assert sync(client, h)["xp"] == 15
    with SessionLocal() as db:
        from app.models import ProgressAward, User

        uid = db.scalar(select(User.id).where(User.email.like("pt-%")).order_by(User.id.desc()))
        assert db.query(ProgressAward).filter(ProgressAward.user_id == uid, ProgressAward.key == "accounts").count() == 1


def test_the_database_refuses_a_second_award_for_a_station(client, h):
    from sqlalchemy.exc import IntegrityError

    from app.models import ProgressAward, User

    acc(client, h)
    sync(client, h)
    with SessionLocal() as db:
        uid = db.scalar(select(User.id).where(User.email.like("pt-%")).order_by(User.id.desc()))
        db.add(ProgressAward(user_id=uid, key="accounts", xp=15, awarded_on=__import__("datetime").date(2026, 10, 20)))
        with pytest.raises(IntegrityError):
            db.commit()


def test_plan_needs_income_and_a_payment(client, h):
    acc(client, h)
    client.post(f"{API}/income-sources", headers=h, json={"name": "Зарплата", "amount": 400_000, "dayOfMonth": 5})
    assert status(sync(client, h))["plan"] != "done"
    client.post(f"{API}/obligations", headers=h, json={"name": "Аренда", "kind": "rent", "amount": 100_000, "dayOfMonth": 25})
    s = sync(client, h)
    assert status(s)["plan"] == "done" and s["xp"] == 15 + 25 and s["levelXp"] == 40 and s["level"] == 1


def test_week_wants_fresh_balances_and_level_two_comes_at_fifty(client, h):
    a = acc(client, h, on="2026-10-18")  # the first balance is only the setup
    plan(client, h)
    s = sync(client, h)
    assert status(s)["week"] == "current" and s["xp"] == 40
    r = client.post(f"{API}/accounts/{a['id']}/checkpoints", headers=h, json={"balance": 310_000, "asOf": "2026-10-19"})
    assert r.status_code in (200, 201), r.text
    s = sync(client, h)
    assert status(s)["week"] == "done" and s["xp"] == 65
    assert (s["level"], s["levelXp"]) == (2, 15) and s["levelUp"] is True
    assert s["new"] == [{"id": "week", "label": "Сверка недели", "xp": 25}]
    assert sync(client, h)["levelUp"] is False


def test_an_award_is_not_taken_back_when_the_data_goes_away(client, h):
    a = acc(client, h, on="2026-10-18")
    plan(client, h)
    client.post(f"{API}/accounts/{a['id']}/checkpoints", headers=h, json={"balance": 310_000, "asOf": "2026-10-19"})
    assert sync(client, h)["xp"] == 15 + 25 + 25
    assert client.delete(f"{API}/accounts/{a['id']}", headers=h, params={"operations": "keep"}).status_code in (200, 204)
    p = sync(client, h)
    assert p["xp"] == 65 and status(p)["accounts"] == "done" and status(p)["week"] == "done"


def test_reserve_is_a_month_of_essential_expenses_in_cash(client, h):
    acc(client, h, balance=150_000)
    client.post(f"{API}/obligations", headers=h, json={"name": "Аренда", "kind": "rent", "amount": 100_000, "dayOfMonth": 25})
    assert client.post(f"{API}/daily-needs", headers=h, json={"name": "Еда", "amount": 100_000, "period": "month"}).status_code == 201
    assert status(sync(client, h))["reserve"] != "done"  # 150 000 of 200 000: three quarters of a month
    acc(client, h, balance=100_000)
    s = sync(client, h)
    assert status(s)["reserve"] == "done" and s["xp"] == 15 + 30


def test_month_wants_ten_days_with_checked_categories(client, h):
    a = acc(client, h)
    for d in range(1, 10):
        assert client.post(f"{API}/transactions", headers=h, json={"accountId": a["id"], "date": f"2026-09-{d:02d}", "amount": -2000,
                                                                  "merchant": "Кофе", "kind": "expense"}).status_code == 201
    assert status(sync(client, h))["month"] != "done"  # nine days
    t = client.post(f"{API}/transactions", headers=h, json={"accountId": a["id"], "date": "2026-09-10", "amount": -2000,
                                                           "merchant": "Кофе", "kind": "expense"})
    assert t.status_code == 201, t.text
    with SessionLocal() as db:
        from app.models import Transaction

        row = db.get(Transaction, int(t.json()["id"]))
        row.needs_review = True
        db.commit()
    assert status(sync(client, h))["month"] != "done"  # one category still to check
    with SessionLocal() as db:
        row = db.get(Transaction, int(t.json()["id"]))
        row.needs_review = False
        db.commit()
    s = sync(client, h)
    assert status(s)["month"] == "done"
    assert s["current"] in ("plan", "week", "reserve")  # stations may be passed in any order


def test_hiding_the_companion_keeps_the_xp(client, h):
    acc(client, h)
    sync(client, h)
    r = client.patch(f"{API}/path/settings", headers=h, json={"companionHidden": True})
    assert r.status_code == 200 and r.json()["companionHidden"] is True and r.json()["xp"] == 15
    assert client.get(f"{API}/path", headers=h).json()["companionHidden"] is True
    assert sync(client, h)["companionHidden"] is True
    assert client.patch(f"{API}/path/settings", headers=h, json={"companionHidden": "maybe"}).status_code == 422
    assert client.patch(f"{API}/path/settings", headers=h, json={}).status_code == 422


def test_progress_belongs_to_its_user_and_needs_a_login(client, h, new_user):
    acc(client, h)
    sync(client, h)
    assert client.get(f"{API}/path", headers=new_user).json()["xp"] == 0
    assert client.get(f"{API}/path").status_code == 401
    assert client.post(f"{API}/path/sync").status_code == 401


def test_erasing_my_data_clears_the_progress(client, h):
    acc(client, h)
    sync(client, h)
    client.patch(f"{API}/path/settings", headers=h, json={"companionHidden": True})
    assert client.delete(f"{API}/me", headers=h).status_code == 200
    from app.models import ProgressAward, User

    with SessionLocal() as db:
        uid = db.scalar(select(User.id).where(User.email.like("pt-%")).order_by(User.id.desc()))
        assert db.query(ProgressAward).filter(ProgressAward.user_id == uid).count() == 0
        assert db.get(User, uid).companion_hidden is False


def test_migration_is_additive_and_reversible_on_sqlite():
    from app.core.db import Base
    from app.core.migrate import add_missing_columns, drop_progress

    eng = create_engine("sqlite://")
    Base.metadata.create_all(eng)
    drop_progress(eng)  # an older database: no table, no column
    insp = inspect(eng)
    assert not insp.has_table("progress_awards")
    assert "companion_hidden" not in {c["name"] for c in insp.get_columns("users")}
    Base.metadata.create_all(eng)
    assert "users.companion_hidden" in add_missing_columns(eng)
    insp = inspect(eng)
    assert insp.has_table("progress_awards") and "companion_hidden" in {c["name"] for c in insp.get_columns("users")}
    assert drop_progress(eng) == ["progress_awards", "users.companion_hidden"]
    Base.metadata.create_all(eng)
    add_missing_columns(eng)
    assert inspect(eng).has_table("progress_awards")


# ---- daily actions (today is 2026-10-20)

def visit(client, h):
    r = client.post(f"{API}/path/event", headers=h, json={"type": "visit"})
    assert r.status_code == 200, r.text
    return r.json()


def done(p):
    return {a["id"]: a["xp"] for a in p["today"] if a["done"]}


def backdate(model, field, when="2026-10-20T06:00:00+00:00"):
    """Timestamps are the server's clock while «today» is pinned in tests: move them to the pinned day."""
    from datetime import datetime

    from sqlalchemy import update

    with SessionLocal() as db:
        db.execute(update(model).values({field: datetime.fromisoformat(when)}))
        db.commit()


def test_a_visit_pays_once_a_day_and_nothing_is_ever_taken(client, h, monkeypatch):
    assert visit(client, h)["xp"] == 1
    again = visit(client, h)
    assert (again["xp"], again["todayXp"], again["capXp"], again["newActions"]) == (1, 1, 10, [])
    monkeypatch.setenv("APP_AS_OF", "2026-10-21")
    next_day = visit(client, h)
    assert (next_day["xp"], next_day["todayXp"]) == (2, 1)
    assert [a["id"] for a in next_day["yesterday"]] == ["visit"]
    monkeypatch.setenv("APP_AS_OF", "2026-10-25")  # days without a visit cost nothing
    assert client.get(f"{API}/path", headers=h).json()["xp"] == 2


def test_only_a_visit_is_taken_on_the_clients_word(client, h):
    assert client.post(f"{API}/path/event", headers=h, json={"type": "goal"}).status_code == 422


def test_a_second_request_at_once_does_not_pay_twice(client, h):
    from sqlalchemy.exc import IntegrityError

    from app.models import ProgressAward, User
    from app.services import path as path_svc

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email.like("pt-%")).order_by(User.id.desc()))
        stale: dict = {}  # both requests read the awards before either paid
        first = path_svc._pay(db, user, dict(stale), "act:visit:2026-10-20", 1, user.created_at.date())
        second = path_svc._pay(db, user, dict(stale), "act:visit:2026-10-20", 1, user.created_at.date())
        assert (first, second) == (True, False)
        assert db.query(ProgressAward).filter(ProgressAward.user_id == user.id).count() == 1


def test_actions_of_today_pay_up_to_the_cap(client, h):
    from app.models import AuditLog, TransactionEdit

    a = acc(client, h, on="2026-10-20")
    r = client.post(f"{API}/transactions", headers=h, json={"accountId": a["id"], "date": "2026-10-19", "amount": -2_000,
                                                            "merchant": "Magnum", "category": "food"})
    assert r.status_code == 201, r.text
    tx = r.json()["id"]
    assert client.patch(f"{API}/transactions/{tx}", headers=h, json={"category": "cafe"}).status_code == 200
    plan(client, h)  # an income and a payment: a confirmation by the journal
    g = client.post(f"{API}/goals", headers=h, json={"name": "Отпуск", "target": 500_000, "deadline": "2027-06", "monthly": 10_000})
    assert g.status_code == 201, g.text
    gid = client.get(f"{API}/goals", headers=h).json()[0]["id"]
    assert client.post(f"{API}/goals/{gid}/contributions", headers=h, json={"amount": 5_000, "date": "2026-10-20"}).status_code == 201
    backdate(TransactionEdit, "created_at")
    backdate(AuditLog, "at")
    p = visit(client, h)
    assert set(done(p)) == {"visit", "balance", "ops", "cats", "confirm", "goal", "saved"}
    assert p["todayXp"] == 10 and sum(done(p).values()) == 10
    assert sync(client, h)["todayXp"] == 10


def test_saved_needs_yesterdays_operations_and_ignores_savings(client, h):
    a = acc(client, h, on="2026-10-17")
    assert "saved" not in done(sync(client, h))  # nothing about yesterday: nothing to judge by
    for amount, category in ((-1_000, "food"), (-900_000, "savings")):
        r = client.post(f"{API}/transactions", headers=h, json={"accountId": a["id"], "date": "2026-10-19", "amount": amount,
                                                                "merchant": "Запись", "category": category})
        assert r.status_code == 201, r.text
    client.post(f"{API}/income-sources", headers=h, json={"name": "Зарплата", "amount": 400_000, "dayOfMonth": 5})
    top = acc(client, h, balance=2_000_000, on="2026-10-19")
    assert top and done(sync(client, h))["saved"] == 2


def test_unchanged_data_does_not_build_a_snapshot_again_and_a_change_does(client, h, monkeypatch):
    from app.services import path as path_svc

    builds = []
    real = path_svc.Snapshot
    monkeypatch.setattr(path_svc, "Snapshot", lambda *a, **k: builds.append(1) or real(*a, **k))
    sync(client, h)
    assert len(builds) == 1
    again = sync(client, h)
    ev = client.post(f"{API}/path/event", headers=h, json={"type": "visit"})
    assert ev.status_code == 200
    assert len(builds) == 1 and again["new"] == []  # the check is skipped, the visit is paid without a snapshot
    assert [a["id"] for a in ev.json()["newActions"]] == ["visit"]
    acc(client, h)  # a change of the person's data
    p = sync(client, h)
    assert len(builds) == 2 and status(p)["accounts"] == "done"
