"""The administrator's tools: journal of actions, user card, password reset, signing in as a user, erasure, health."""
import uuid

from sqlalchemy import select

from app.core.db import SessionLocal
from app.models import AuditLog, User
from tests.conftest import API

PASSWORD = "secret-test-12"


def person(client, role="user"):
    email = f"adm-{uuid.uuid4().hex[:8]}@example.com"
    res = client.post(f"{API}/auth/register", json={"email": email, "password": PASSWORD, "name": "Тест"})
    r, token = res.json(), res.cookies["session"]
    uid = int(r["user"]["id"])
    if role != "user":
        with SessionLocal() as db:
            db.get(User, uid).role = role
            db.commit()
    return {"id": uid, "email": email, "h": {"Authorization": f"Bearer {token}"}}


def journal(client, admin, **params):
    r = client.get(f"{API}/admin/audit", headers=admin["h"], params=params)
    assert r.status_code == 200, r.text
    return r.json()


def login(client, email, password):
    return client.post(f"{API}/auth/login", json={"email": email, "password": password})


def account(client, who):
    r = client.post(f"{API}/accounts", headers=who["h"], json={"bank": "Kaspi", "name": "Секретная карта", "kind": "current"})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_user_actions_are_in_the_journal_without_contents(client):
    admin, u = person(client, "admin"), person(client)
    acc = account(client, u)
    assert client.patch(f"{API}/accounts/{acc}", headers=u["h"], json={"name": "Другое имя"}).status_code == 200
    assert login(client, u["email"], "wrong-password-1").status_code == 401
    assert login(client, u["email"], PASSWORD).status_code == 200
    rows = journal(client, admin, user=u["id"])
    assert {"register", "create_account", "update_account", "login", "login_failed"} <= {r["action"] for r in rows}
    changed = next(r for r in rows if r["action"] == "update_account")
    assert changed["detail"] == f"account_id={acc}" and changed["actorEmail"] == u["email"]
    assert "Секретная" not in str(rows) and "Другое имя" not in str(rows)
    assert {r["action"] for r in journal(client, admin, user=u["id"], action="login")} == {"login"}
    assert journal(client, admin, user=u["id"], date_from="2099-01-01") == []
    assert journal(client, admin, user=u["id"], date_to="2000-01-01") == []
    r = client.get(f"{API}/admin/audit/export", headers=admin["h"], params={"user": u["id"]})
    assert r.status_code == 200 and "create_account" in r.text and r.headers["content-type"].startswith("text/csv")


def test_staff_tools_are_for_the_admin_only(client):
    op, u = person(client, "operator"), person(client)
    base = f"/admin/users/{u['id']}"
    for who in (op, u):
        for method, path, body in (("GET", base, None), ("POST", f"{base}/password", {}), ("POST", f"{base}/logout", None),
                                   ("POST", f"{base}/impersonate", None), ("POST", f"{base}/erase", {"email": u["email"]}),
                                   ("GET", "/admin/audit/export", None), ("GET", "/admin/audit/actions", None),
                                   ("GET", "/admin/imports", None), ("GET", "/admin/alerts", None),
                                   ("GET", "/admin/health", None)):
            assert client.request(method, f"{API}{path}", headers=who["h"], json=body).status_code == 403, path


def test_user_card_lists_accounts_without_money(client):
    admin, u = person(client, "admin"), person(client)
    account(client, u)
    card = client.get(f"{API}/admin/users/{u['id']}", headers=admin["h"]).json()
    assert [a["name"] for a in card["accounts"]] == ["Секретная карта"] and "balance" not in str(card)
    assert card["user"]["lastSeenAt"] and card["sessions"] == 1
    assert journal(client, admin, subject=u["id"], action="view_user_card")


def test_password_reset(client):
    admin, u = person(client, "admin"), person(client)
    url = f"{API}/admin/users/{u['id']}/password"
    temp = client.post(url, headers=admin["h"], json={}).json()["temporary"]
    assert client.get(f"{API}/me", headers=u["h"]).status_code == 401  # signed out everywhere
    assert login(client, u["email"], PASSWORD).status_code == 401
    assert login(client, u["email"], temp).json()["user"]["mustChangePassword"] is True
    r = client.post(url, headers=admin["h"], json={"password": "another-pass-77"})
    assert r.json() == {"temporary": None} and login(client, u["email"], "another-pass-77").status_code == 200
    assert client.post(url, headers=admin["h"], json={"password": "1"}).status_code == 422
    assert client.post(f"{API}/admin/users/{admin['id']}/password", headers=admin["h"], json={}).status_code == 422
    with SessionLocal() as db:
        details = db.scalars(select(AuditLog.detail).where(AuditLog.subject_id == u["id"],
                                                           AuditLog.action == "set_password")).all()
    assert len(details) == 2 and temp not in str(details)


def test_force_logout(client):
    admin, u = person(client, "admin"), person(client)
    assert client.post(f"{API}/admin/users/{u['id']}/logout", headers=admin["h"]).status_code == 200
    assert client.get(f"{API}/me", headers=u["h"]).status_code == 401


def test_impersonation(client):
    admin, other, u = person(client, "admin"), person(client, "admin"), person(client)
    for target in (admin, other):
        assert client.post(f"{API}/admin/users/{target['id']}/impersonate", headers=admin["h"]).status_code == 403
    r = client.post(f"{API}/admin/users/{u['id']}/impersonate", headers=admin["h"])
    assert r.status_code == 200, r.text
    h = {"Authorization": f"Bearer {r.cookies['session']}"}
    assert client.get(f"{API}/me", headers=h).json()["email"] == u["email"]
    account(client, {"h": h})
    for method, path, body in (("POST", "/auth/password", {"current": PASSWORD, "new": "another-pass-77"}),
                               ("DELETE", "/me", None), ("POST", "/me/delete-account", {"password": PASSWORD}),
                               ("GET", "/me/export", None), ("POST", "/me/import", {"format": "zapas-export-1", "tables": {}}), ("POST", "/me/consent", None),
                               ("GET", "/auth/sessions", None), ("POST", "/auth/sessions/all", None),
                               ("POST", "/shares", {"accountId": 1, "observerEmail": "x@example.com"}),
                               ("GET", "/admin/users", None)):
        res = client.request(method, f"{API}{path}", headers=h, json=body)
        assert res.status_code == 403, (path, res.text)
    assert client.get(f"{API}/me", headers=u["h"]).status_code == 200  # the user stays signed in
    assert client.post(f"{API}/auth/logout", headers=h).status_code == 200
    assert client.get(f"{API}/me", headers=h).status_code == 401
    rows = journal(client, admin, user=u["id"])
    start = next(r for r in rows if r["action"] == "impersonation_start")
    assert start["actorId"] == admin["id"] and start["subjectId"] == u["id"]
    for action in ("create_account", "impersonation_end"):
        row = next(r for r in rows if r["action"] == action)
        assert row["actorId"] == u["id"] and row["impersonatorId"] == admin["id"]


def test_impersonation_ends_when_the_admin_loses_the_role(client):
    admin, u = person(client, "admin"), person(client)
    token = client.post(f"{API}/admin/users/{u['id']}/impersonate", headers=admin["h"]).cookies["session"]
    with SessionLocal() as db:
        db.get(User, admin["id"]).role = "user"
        db.commit()
    assert client.get(f"{API}/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_erase_data_on_request(client):
    admin, u = person(client, "admin"), person(client)
    account(client, u)
    url = f"{API}/admin/users/{u['id']}/erase"
    assert client.post(url, headers=admin["h"], json={"email": "other@example.com"}).status_code == 422
    assert client.post(url, headers=admin["h"], json={"email": u["email"]}).status_code == 200
    assert client.get(f"{API}/admin/users/{u['id']}", headers=admin["h"]).json()["accounts"] == []
    assert login(client, u["email"], PASSWORD).status_code == 200  # the sign-in stays
    found = client.get(f"{API}/admin/alerts", headers=admin["h"]).json()
    assert any(a["kind"] == "data_erased" and a["userId"] == u["id"] for a in found)


def test_failed_imports_and_alerts(client):
    admin, u = person(client, "admin"), person(client)
    for _ in range(3):
        r = client.post(f"{API}/imports", headers=u["h"], data={"bank": "Kaspi"},
                        files={"file": ("secret-name.pdf", b"not a pdf", "application/pdf")})
        assert r.status_code >= 400
    for _ in range(5):
        login(client, u["email"], "wrong-password-1")
    failures = client.get(f"{API}/admin/imports", headers=admin["h"]).json()["failures"]
    mine = [f for f in failures if f["userId"] == u["id"]]
    assert len(mine) == 3 and "bank=Kaspi" in mine[0]["detail"] and "secret-name" not in str(mine)
    found = client.get(f"{API}/admin/alerts", headers=admin["h"]).json()
    assert {a["kind"] for a in found if a["userId"] == u["id"]} == {"import_failures", "failed_logins"}


def test_deleting_a_bank_account_is_not_deleting_the_profile(client):
    admin, u = person(client, "admin"), person(client)
    assert client.delete(f"{API}/accounts/{account(client, u)}", headers=u["h"]).status_code == 200
    actions = [r["action"] for r in journal(client, admin, user=u["id"])]
    assert "delete_bank_account" in actions and "delete_account" not in actions


def test_health(client, monkeypatch, tmp_path):
    admin = person(client, "admin")
    (tmp_path / "diploma-2026-01-01.dump.age").write_bytes(b"x")
    monkeypatch.setenv("BACKUP_STATUS_DIR", str(tmp_path))
    items = {i["key"]: i for i in client.get(f"{API}/admin/health", headers=admin["h"]).json()}
    assert set(items) == {"version", "nbk", "rate", "prices", "cpi", "backup"} and items["backup"]["ok"] is True
