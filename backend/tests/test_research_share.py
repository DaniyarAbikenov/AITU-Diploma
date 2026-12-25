<<<<<<< Updated upstream
"""Sharing monthly numbers for the forecast model (services/research_share.py).

Invariants:
- off by default: nothing is stored and nothing is built until the person agrees;
- the table holds no user, email, amount, operation date, merchant or description;
- a row holds only coarse numbers (bands, steps of 5 %, forecast misses);
- withdrawing deletes the rows at once and drops the key; agreeing again makes a new key;
- erasing the person's data takes the rows too, and the export lists them;
- an administrator working in a person's account cannot agree for them."""
import uuid
from datetime import date, timedelta

from sqlalchemy import inspect, select

from app.core.db import SessionLocal, engine
from app.models import ResearchRow, User
from app.parsers import synthetic
from app.services import research_share as rs
from app.services.imports import import_statement
from tests.conftest import API

PW = "secret-test-12"
ALLOWED = {"id", "research_key", "month", "income_band", "spend_pct", "shares", "err30", "err60", "err90", "banks",
           "history_months", "created_at"}


def person(client, with_history: bool = True):
    email = f"rs-{uuid.uuid4().hex[:10]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": PW, "name": "Т"})
    assert r.status_code == 201, r.text
    if with_history:
        today = date(2026, 10, 20)
        with SessionLocal() as db:
            u = db.scalar(select(User).where(User.email == email))
            import_statement(db, u, synthetic.generate("Kaspi Bank", today - timedelta(days=300), today - timedelta(days=1)),
                             source="synthetic")
    return {"Authorization": f"Bearer {r.cookies['session']}"}, email


def user_of(email):
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == email))
        return u.research_key, u.research_consent_at, u.research_revoked_at


def test_table_has_no_personal_columns(client):
    cols = {c["name"] for c in inspect(engine).get_columns("research_rows")}
    assert cols == ALLOWED


def test_off_by_default_and_nothing_stored(client):
    h, email = person(client)
    s = client.get(f"{API}/research-share", headers=h).json()
    assert s["on"] is False and s["months"] == 0
    assert client.get(f"{API}/research-share/rows", headers=h).json() == {"rows": []}
    assert user_of(email)[0] is None
    with SessionLocal() as db:  # an import does not store anything for a person who did not agree
        assert rs.sync(db, db.scalar(select(User).where(User.email == email))) == 0
    assert client.get(f"{API}/me", headers=h).json()["shareCategoryVotes"] is False


def test_preview_shows_the_persons_own_row_and_stores_nothing(client):
    h, email = person(client)
    row = client.get(f"{API}/research-share/preview", headers=h).json()["row"]
    assert row and set(row) == {"month", "incomeBand", "spendPct", "shares", "err30", "err60", "err90", "banks", "historyMonths"}
    assert all(v % 5 == 0 for v in row["shares"].values())
    assert row["spendPct"] is None or row["spendPct"] % 5 == 0
    assert user_of(email)[0] is None


def test_agree_stores_coarse_rows_and_withdraw_deletes_them(client):
    h, email = person(client)
    s = client.post(f"{API}/research-share", headers=h)
    assert s.status_code == 201 and s.json()["on"] is True and s.json()["months"] >= 3
    key, at, _ = user_of(email)
    assert key and at
    rows = client.get(f"{API}/research-share/rows", headers=h).json()["rows"]
    assert len(rows) == s.json()["months"]
    assert any(r["err30"] is not None for r in rows)
    for r in rows:
        assert r["incomeBand"] in {label for _, label in rs.BANDS} | {rs.OPEN_BAND, rs.NO_BAND}
        assert r["err30"] is None or abs(r["err30"]) < 5
    d = client.delete(f"{API}/research-share", headers=h)
    assert d.status_code == 200 and d.json()["deleted"] == len(rows)
    key2, at2, revoked = user_of(email)
    assert key2 is None and at2 is None and revoked is not None
    with SessionLocal() as db:
        assert db.scalar(select(ResearchRow.id).where(ResearchRow.research_key == key)) is None
    assert client.get(f"{API}/research-share/rows", headers=h).json() == {"rows": []}
    client.post(f"{API}/research-share", headers=h)  # agreeing again: a new key
    assert user_of(email)[0] not in (None, key)


def test_a_new_import_adds_nothing_after_withdrawal(client):
    h, email = person(client)
    client.post(f"{API}/research-share", headers=h)
    client.delete(f"{API}/research-share", headers=h)
    with SessionLocal() as db:
        assert rs.sync(db, db.scalar(select(User).where(User.email == email))) == 0


def test_export_lists_and_erase_removes_the_rows(client):
    h, email = person(client)
    client.post(f"{API}/research-share", headers=h)
    key = user_of(email)[0]
    exp = client.get(f"{API}/me/export", headers=h).json()
    assert exp["tables"]["research_rows"]
    assert client.delete(f"{API}/me", headers=h).status_code == 200
    with SessionLocal() as db:
        assert db.scalar(select(ResearchRow.id).where(ResearchRow.research_key == key)) is None
    assert user_of(email)[0] is None


def test_a_person_without_history_has_no_rows(client):
    h, _ = person(client, with_history=False)
    assert client.get(f"{API}/research-share/preview", headers=h).json() == {"row": None}
    assert client.post(f"{API}/research-share", headers=h).json()["months"] == 0


def test_only_the_person_agrees(client):
    from app.core.security import create_token

    h, email = person(client)
    with SessionLocal() as db:
        admin = db.scalar(select(User).where(User.role == "admin"))
        uid = db.scalar(select(User.id).where(User.email == email))
        if admin is None:
            return
        token = create_token(db, uid, "t", impersonator_id=admin.id)
    r = client.post(f"{API}/research-share", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 403
=======


def test_category_sharing_is_switched_off_once_for_everybody(client):
    from app.core.migrate import switch_off_category_votes
    _, email = person(client, with_history=False)
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == email))
        u.share_category_votes = True
        db.execute(delete(SystemVariable).where(SystemVariable.key == "migration.category_votes_off"))  # the first start
        db.commit()
    with SessionLocal() as db:
        assert switch_off_category_votes(db) >= 1
        assert db.scalar(select(User.share_category_votes).where(User.email == email)) is False
        db.scalar(select(User).where(User.email == email)).share_category_votes = True  # the person switches it on again
        db.commit()
        assert switch_off_category_votes(db) == 0  # and it stays on
        assert db.scalar(select(User.share_category_votes).where(User.email == email)) is True
>>>>>>> Stashed changes
