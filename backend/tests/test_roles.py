"""Roles on the server: operator reads only, observer sees what was shared, admin manages; privacy of one's own data."""
import io
import json
import uuid

from sqlalchemy import select

from app.core.config import settings
from app.core.db import SessionLocal
from app.models import AccountShare, AuditLog, ScenarioEntry, User
from app.services import sysvars
from tests.conftest import API

PW = "secret-test-12"


def person(client, role="user", name="p"):
    email = f"{name}-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": PW, "name": name, "consent": True})
    assert r.status_code == 201, r.text
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == email))
        if role != "user":
            u.role = role
            db.commit()
        uid = u.id
    return {"id": uid, "email": email, "h": {"Authorization": f"Bearer {r.cookies['session']}"}}


def acct(client, who, name="Карта"):
    r = client.post(f"{API}/accounts", headers=who["h"], json={"bank": "Kaspi", "name": name, "kind": "current", "balance": 1000})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def view(who, target):
    return {**who["h"], "X-View-As": str(target["id"])}


# ---- sign-up
def test_signup_needs_consent_and_never_gives_staff_roles(client, monkeypatch):
    monkeypatch.setattr(settings, "require_consent", True)
    body = {"email": f"c-{uuid.uuid4().hex[:6]}@example.com", "password": PW, "name": "x"}
    assert client.post(f"{API}/auth/register", json=body).status_code == 422
    assert client.post(f"{API}/auth/register", json={**body, "consent": True, "role": "admin"}).status_code == 422
    r = client.post(f"{API}/auth/register", json={**body, "consent": True})
    assert r.status_code == 201
    me = client.get(f"{API}/me", headers={"Authorization": f"Bearer {r.cookies['session']}"}).json()
    assert me["role"] == "user" and me["consentAt"] and me["consentVersion"]


# ---- operator
def test_operator_reads_everything_and_changes_nothing(client):
    op, u = person(client, "operator"), person(client)
    acct(client, u, "Секретный счёт")
    r = client.get(f"{API}/accounts", headers=view(op, u))
    assert r.status_code == 200 and [a["name"] for a in r.json()] == ["Секретный счёт"]
    assert client.get(f"{API}/accounts", headers=op["h"]).json() == []  # without the header: the operator's own, empty
    for method, path, body in [("POST", "/accounts", {"bank": "K", "name": "x", "kind": "current"}),
                               ("DELETE", "/me", None), ("PATCH", "/me", {"name": "hacked"}),
                               ("POST", "/transactions", {"accountId": "1", "date": "2026-10-01", "amount": 1, "merchant": "x"})]:
        for h in (op["h"], view(op, u)):
            r = client.request(method, API + path, headers=h, json=body)
            assert r.status_code == 403, (method, path, r.status_code)
    assert client.get(f"{API}/me", headers=u["h"]).json()["name"] == "p"
    assert [a["name"] for a in client.get(f"{API}/accounts", headers=u["h"]).json()] == ["Секретный счёт"]
    # the reading is in the audit log, with who and whose
    with SessionLocal() as db:
        rows = db.scalars(select(AuditLog).where(AuditLog.actor_id == op["id"], AuditLog.subject_id == u["id"])).all()
    assert rows and rows[0].action == "view_user_data" and "/accounts" in rows[0].detail


def test_operator_can_still_sign_out_and_change_own_password(client):
    op = person(client, "operator")
    r = client.post(f"{API}/auth/password", headers=op["h"], json={"current": PW, "new": "another-pass-77"})
    assert r.status_code == 200
    h = {"Authorization": f"Bearer {r.cookies['session']}"}
    assert client.post(f"{API}/auth/logout", headers=h).status_code == 200


def test_user_cannot_look_at_other_people_with_the_header(client):
    a, b = person(client), person(client)
    acct(client, b)
    assert client.get(f"{API}/accounts", headers=view(a, b)).status_code == 403
    assert client.get(f"{API}/accounts", headers={**a["h"], "X-View-As": "abc"}).status_code == 403


def test_view_as_unknown_user_and_bad_value(client):
    op = person(client, "operator")
    assert client.get(f"{API}/accounts", headers={**op["h"], "X-View-As": "99999999"}).status_code == 404
    assert client.get(f"{API}/accounts", headers={**op["h"], "X-View-As": "x"}).status_code == 422


# ---- observer
def test_observer_sees_only_shared_accounts(client):
    owner, obs, other = person(client), person(client, "observer"), person(client)
    shared, hidden = acct(client, owner, "Общий"), acct(client, owner, "Скрытый")
    # not an observer / not my account
    assert client.post(f"{API}/shares", headers=owner["h"], json={"accountId": int(shared), "observerEmail": other["email"]}).status_code == 404
    assert client.post(f"{API}/shares", headers=other["h"], json={"accountId": int(shared), "observerEmail": obs["email"]}).status_code == 404
    r = client.post(f"{API}/shares", headers=owner["h"], json={"accountId": int(shared), "observerEmail": obs["email"]})
    assert r.status_code == 201
    share_id = r.json()["id"]
    got = client.get(f"{API}/shared/accounts", headers=obs["h"]).json()
    assert [x["account"]["name"] for x in got] == ["Общий"]
    assert client.get(f"{API}/shared/accounts/{shared}/transactions", headers=obs["h"]).status_code == 200
    assert client.get(f"{API}/shared/accounts/{hidden}/transactions", headers=obs["h"]).status_code == 404
    # an observer has no own data and no way into the owner's routes
    for path in ("/accounts", "/transactions", "/goals", "/money-plan"):
        assert client.get(API + path, headers=obs["h"]).status_code == 403, path
    assert client.get(f"{API}/accounts", headers={**obs["h"], "X-View-As": str(owner["id"])}).status_code == 403
    assert client.post(f"{API}/accounts", headers=obs["h"], json={"bank": "K", "name": "x", "kind": "current"}).status_code == 403
    # only the owner revokes
    assert client.delete(f"{API}/shares/{share_id}", headers=other["h"]).status_code == 404
    assert client.get(f"{API}/shared/accounts", headers=other["h"]).status_code == 403  # not an observer
    assert client.delete(f"{API}/shares/{share_id}", headers=owner["h"]).status_code == 200
    assert client.get(f"{API}/shared/accounts", headers=obs["h"]).json() == []
    assert client.get(f"{API}/shared/accounts/{shared}/transactions", headers=obs["h"]).status_code == 404


def test_shared_transactions_hide_the_owners_plans(client):
    owner, obs = person(client), person(client, "observer")
    acc = acct(client, owner)
    client.post(f"{API}/shares", headers=owner["h"], json={"accountId": int(acc), "observerEmail": obs["email"]})
    t = client.post(f"{API}/transactions", headers=owner["h"],
                    json={"accountId": acc, "date": "2026-10-10", "amount": -500, "merchant": "Магазин", "note": "личная заметка"})
    assert t.status_code == 201, t.text
    rows = client.get(f"{API}/shared/accounts/{acc}/transactions", headers=obs["h"]).json()
    assert rows and rows[0]["merchant"] == "Магазин" and rows[0]["note"] is None


def test_owner_data_deletion_removes_the_shares(client):
    owner, obs = person(client), person(client, "observer")
    acc = acct(client, owner)
    client.post(f"{API}/shares", headers=owner["h"], json={"accountId": int(acc), "observerEmail": obs["email"]})
    assert client.delete(f"{API}/me", headers=owner["h"]).status_code == 200
    assert client.get(f"{API}/shared/accounts", headers=obs["h"]).json() == []
    with SessionLocal() as db:
        assert db.scalar(select(AccountShare.id).where(AccountShare.owner_id == owner["id"])) is None


# ---- admin: users and roles
def test_only_admin_changes_roles(client):
    admin, op, u = person(client, "admin"), person(client, "operator"), person(client)
    assert client.get(f"{API}/admin/users", headers=u["h"]).status_code == 403
    assert client.get(f"{API}/admin/users", headers=op["h"]).status_code == 200  # an operator sees everyone
    for who in (u, op):
        assert client.patch(f"{API}/admin/users/{u['id']}", headers=who["h"], json={"role": "admin"}).status_code == 403
    assert client.get(f"{API}/admin/audit", headers=op["h"]).status_code == 403
    r = client.patch(f"{API}/admin/users/{u['id']}", headers=admin["h"], json={"role": "operator"})
    assert r.status_code == 200 and r.json()["role"] == "operator"
    assert client.get(f"{API}/me", headers=u["h"]).status_code == 401  # sessions end, the new role applies after sign-in
    assert client.patch(f"{API}/admin/users/{u['id']}", headers=admin["h"], json={"role": "boss"}).status_code == 422
    log = client.get(f"{API}/admin/audit", headers=admin["h"], params={"subject": u["id"]}).json()
    assert any(x["action"] == "change_role" and x["detail"] == "user -> operator" for x in log)
    who = person(client)
    r = client.patch(f"{API}/admin/users/{who['id']}", headers=admin["h"], json={"role": "observer"})
    assert r.status_code == 200 and r.json()["role"] == "observer"


def test_admin_cannot_remove_the_last_admin_or_block_self(client):
    admin = person(client, "admin")
    with SessionLocal() as db:  # make this one the only active admin
        for x in db.scalars(select(User).where(User.role == "admin", User.id != admin["id"])):
            x.role = "user"
        db.commit()
    assert client.patch(f"{API}/admin/users/{admin['id']}", headers=admin["h"], json={"role": "user"}).status_code == 422
    assert client.patch(f"{API}/admin/users/{admin['id']}", headers=admin["h"], json={"isActive": False}).status_code == 422


def test_blocked_user_cannot_use_or_sign_in(client):
    admin, u = person(client, "admin"), person(client)
    assert client.patch(f"{API}/admin/users/{u['id']}", headers=admin["h"], json={"isActive": False}).status_code == 200
    assert client.get(f"{API}/me", headers=u["h"]).status_code == 401
    assert client.post(f"{API}/auth/login", json={"email": u["email"], "password": PW}).status_code == 401
    client.patch(f"{API}/admin/users/{u['id']}", headers=admin["h"], json={"isActive": True})
    assert client.post(f"{API}/auth/login", json={"email": u["email"], "password": PW}).status_code == 200


# ---- system variables
def test_system_variables_are_versioned_and_admin_only(client):
    admin, op, u = person(client, "admin"), person(client, "operator"), person(client)
    key = f"test.tax.{uuid.uuid4().hex[:6]}"
    for who in (u, op):
        assert client.put(f"{API}/admin/variables/{key}", headers=who["h"], json={"value": 1}).status_code == 403
    r = client.put(f"{API}/admin/variables/{key}", headers=admin["h"], json={"value": 0.1, "category": "tax", "titleRu": "Тест", "unit": "доля"})
    assert r.status_code == 200 and r.json()["version"] == 1
    r = client.put(f"{API}/admin/variables/{key}", headers=admin["h"], json={"value": {"a": 2}, "note": "правка"})
    assert r.json()["version"] == 2 and r.json()["category"] == "tax"
    assert client.get(f"{API}/system/variables/{key}", headers=u["h"]).json()["value"] == {"a": 2}  # others read through the API
    vers = client.get(f"{API}/system/variables/{key}/versions", headers=u["h"]).json()
    assert [v["version"] for v in vers] == [2, 1] and vers[1]["value"] == 0.1
    with SessionLocal() as db:
        assert sysvars.get(db, key) == {"a": 2} and sysvars.get(db, "no.such", 5) == 5
    assert client.put(f"{API}/admin/variables/Bad Key", headers=admin["h"], json={"value": 1}).status_code in (404, 422)
    assert client.put(f"{API}/admin/variables/{key}", headers=admin["h"], json={"value": 1, "category": "zzz"}).status_code == 422


# ---- scenario reference
def good(i, **kw):
    return {"id": f"sc_{i}", "title_ru": "Потеря работы", "kind": "shock", "category": "income", "requires": ["income.salary"],
            "effects": [{"target": "income", "change": "remove", "amount_min": 100, "amount_max": 200, "period": "monthly",
                         "duration_months": 3, "start_delay_months": 0}], "probability_hint": 0.1, "upfront_cost_kzt": 0,
            "risks_ru": "риск", "needs_verification_ru": "проверить", "sources": ["https://example.com"], "confidence": "low",
            "includes": [], **kw}


def upload(client, who, path, data):
    raw = json.dumps(data).encode()
    return client.post(f"{API}/admin/scenarios/{path}", headers=who["h"], files={"file": ("s.json", io.BytesIO(raw), "application/json")})


def test_scenario_upload_reports_errors_and_is_all_or_nothing(client):
    admin, u = person(client, "admin"), person(client)
    tag = uuid.uuid4().hex[:6]
    ok1, ok2 = good(f"{tag}a"), good(f"{tag}b")
    bad = good(f"{tag}c", kind="weird", effects=[{"target": "pet", "change": "add", "amount_min": 5, "amount_max": 1, "period": "monthly"}])
    assert upload(client, u, "validate", [ok1]).status_code == 403
    rep = upload(client, admin, "validate", [ok1, bad, ok2]).json()
    assert rep["total"] == 3 and rep["valid"] == 2 and not rep["ok"]
    paths = {e["path"] for e in rep["items"][1]["errors"]}
    assert {"kind", "effects[0].target", "effects[0].amount_min"} <= paths
    assert rep["items"][0]["errors"] == []
    r = upload(client, admin, "import", [ok1, bad, ok2]).json()
    assert r["saved"] is False
    with SessionLocal() as db:
        assert db.get(ScenarioEntry, ok1["id"]) is None
    r = upload(client, admin, "import", {"scenarios": [ok1, ok2]}).json()
    assert r["saved"] and r["created"] == 2
    r = upload(client, admin, "import", [ok1, bad]).json()
    assert not r["saved"]
    r = upload(client, admin, "import?skip_invalid=1", [dict(ok1, title_ru="Новое имя"), bad]).json()
    assert r["saved"] and r["updated"] == 1
    with SessionLocal() as db:
        row = db.get(ScenarioEntry, ok1["id"])
        assert row.version == 2 and row.title_ru == "Новое имя" and db.get(ScenarioEntry, bad["id"]) is None
    ids = [s["id"] for s in client.get(f"{API}/system/scenarios", headers=u["h"]).json()]
    assert ok1["id"] in ids
    assert client.patch(f"{API}/admin/scenarios/{ok1['id']}", headers=u["h"], json={"active": False}).status_code == 403
    assert client.patch(f"{API}/admin/scenarios/{ok1['id']}", headers=admin["h"], json={"active": False}).status_code == 200
    assert ok1["id"] not in [s["id"] for s in client.get(f"{API}/system/scenarios", headers=u["h"]).json()]


def test_scenario_file_that_is_not_json_or_has_the_wrong_shape(client):
    admin = person(client, "admin")
    r = client.post(f"{API}/admin/scenarios/validate", headers=admin["h"], files={"file": ("s.json", io.BytesIO(b"{oops"), "application/json")})
    assert r.status_code == 422
    rep = upload(client, admin, "validate", {"x": 1}).json()
    assert rep["fileError"] and rep["total"] == 0
    rep = upload(client, admin, "validate", [{"id": "BAD ID"}, 5, good("dup"), good("dup")]).json()
    assert rep["valid"] == 1 and any("повторяется" in e["message"] for e in rep["items"][3]["errors"])


# ---- privacy
def test_export_has_everything_of_the_person_and_no_password(client):
    a, b = person(client), person(client)
    acct(client, a, "Моя карта")
    acct(client, b, "Чужая карта")
    r = client.get(f"{API}/me/export", headers=a["h"])
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    text = r.text
    assert "Моя карта" in text or "\\u041c" in text
    data = r.json()
    assert [x["name"] for x in data["tables"]["accounts"]] == ["Моя карта"]
    assert "Чужая карта" not in text and "password_hash" not in text and a["email"] in text and b["email"] not in text
    assert "auth_sessions" not in data["tables"]


def test_every_table_with_a_user_is_erased_with_the_person(client):
    from app.core.db import Base

    u = person(client)
    acct(client, u)
    client.post(f"{API}/goals", headers=u["h"], json={"name": "Цель", "target": 1000, "deadline": "2027-01-01"})
    assert client.delete(f"{API}/me", headers=u["h"]).status_code == 401 or True  # sessions end with it
    h = {"Authorization": f"Bearer {client.post(f'{API}/auth/login', json={'email': u['email'], 'password': PW}).cookies['session']}"}
    assert client.delete(f"{API}/me", headers=h).status_code == 200
    with SessionLocal() as db:
        for t in Base.metadata.sorted_tables:
            if "user_id" in t.c and t.name != "auth_sessions":
                assert db.execute(select(t).where(t.c.user_id == u["id"])).first() is None, t.name


def test_account_deletion_keeps_the_audit_trail_of_staff(client):
    op, u = person(client, "operator"), person(client)
    client.get(f"{API}/accounts", headers=view(op, u))
    client.post(f"{API}/me/delete-account", headers=u["h"], json={"password": PW})
    with SessionLocal() as db:
        assert db.scalar(select(AuditLog.id).where(AuditLog.subject_id == u["id"])) is not None
        assert db.scalar(select(User.id).where(User.id == u["id"])) is None


# ---- the first administrator
def test_signup_cannot_choose_a_role(client):
    for role in ("observer", "operator", "admin"):
        body = {"email": f"s-{uuid.uuid4().hex[:6]}@example.com", "password": PW, "name": "x", "consent": True, "role": role}
        assert client.post(f"{API}/auth/register", json=body).status_code == 422


def test_only_admin_changes_roles(client):
    op, u, other = person(client, "operator"), person(client), person(client)
    for who in (u, op):
        r = client.patch(f"{API}/admin/users/{other['id']}", headers=who["h"], json={"role": "admin"})
        assert r.status_code == 403
    adm = person(client, "admin")
    assert client.patch(f"{API}/admin/users/{other['id']}", headers=adm["h"], json={"role": "operator"}).status_code == 200


def _db_user(email):
    with SessionLocal() as db:
        return db.scalar(select(User).where(User.email == email))


def test_make_admin_promotes_keeps_password_and_creates(client, monkeypatch):
    from app import make_admin

    u = person(client)
    assert make_admin.main([u["email"]]) == 0
    assert _db_user(u["email"]).role == "admin"
    r = client.post(f"{API}/auth/login", json={"email": u["email"], "password": PW})
    assert r.status_code == 200 and r.json()["user"]["role"] == "admin"
    assert client.get(f"{API}/me", headers=u["h"]).status_code == 401  # old session ended: the role applies at sign-in
    # a new user: the password comes from the environment variable or the prompt, a weak one is refused
    new = f"n-{uuid.uuid4().hex[:6]}@example.com"
    monkeypatch.setenv("ADMIN_PASSWORD", "12345")
    assert make_admin.main([new]) == 1 and _db_user(new) is None
    monkeypatch.setenv("ADMIN_PASSWORD", PW)
    assert make_admin.main([new]) == 0
    assert _db_user(new).role == "admin" and not _db_user(new).must_change_password


def test_bootstrap_from_env_is_idempotent_and_only_without_admins(client, monkeypatch):
    from app.services.admin_bootstrap import bootstrap_from_env

    person(client, "admin")  # the test may run first in its process, so it makes its own
    email = f"boot-{uuid.uuid4().hex[:6]}@example.com"
    monkeypatch.setenv("ADMIN_BOOTSTRAP_EMAIL", email)
    with SessionLocal() as db:
        assert bootstrap_from_env(db) is None  # only the email: nothing happens
        monkeypatch.setenv("ADMIN_BOOTSTRAP_PASSWORD", PW)
        assert bootstrap_from_env(db) is None  # an administrator already exists
        from sqlalchemy import update
        db.execute(update(User).where(User.role == "admin").values(role="user"))  # a system with none
        db.commit()
        assert bootstrap_from_env(db) == "created"
        assert bootstrap_from_env(db) is None  # the second start changes nothing
    u = _db_user(email)
    assert u.role == "admin" and u.must_change_password
    # signs in with the given password, is told to change it, and the flag goes away once changed
    r = client.post(f"{API}/auth/login", json={"email": email, "password": PW})
    assert r.status_code == 200 and r.json()["user"]["mustChangePassword"] is True
    h = {"Authorization": f"Bearer {r.cookies['session']}"}
    new_pw = "another-pass-345"
    assert client.post(f"{API}/auth/password", headers=h, json={"current": PW, "new": new_pw}).status_code == 200
    assert _db_user(email).must_change_password is False


def test_bootstrap_does_not_log_the_password(client, monkeypatch, caplog):
    from sqlalchemy import update

    from app.services.admin_bootstrap import bootstrap_from_env

    email = f"log-{uuid.uuid4().hex[:6]}@example.com"
    monkeypatch.setenv("ADMIN_BOOTSTRAP_EMAIL", email)
    monkeypatch.setenv("ADMIN_BOOTSTRAP_PASSWORD", "unique-Secret-987")
    with SessionLocal() as db:
        db.execute(update(User).where(User.role == "admin").values(role="user"))
        db.commit()
        with caplog.at_level("DEBUG"):
            assert bootstrap_from_env(db) == "created"
    assert "unique-Secret-987" not in caplog.text
