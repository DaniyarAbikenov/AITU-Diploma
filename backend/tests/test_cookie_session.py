"""The sign-in in an httpOnly cookie (ADR-0005): 30 days extended by use, CSRF token and Origin on every change,
the administrator's way back after working in someone's account. Every test has its own client: it keeps cookies."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.db import SessionLocal
from app.core.security import SESSION_TTL, cookie_header
from app.main import app
from app.models import AuditLog, AuthSession, User

API = "/api/v1"
PW = "secret-test-12"


@pytest.fixture()
def browser(client):  # `client` first: it starts the app once for the whole run
    return TestClient(app)


def register(c, role="user"):
    email = f"cookie-{uuid.uuid4().hex[:8]}@example.com"
    r = c.post(f"{API}/auth/register", json={"email": email, "password": PW, "name": "Тест"})
    assert r.status_code == 201, r.text
    if role != "user":
        with SessionLocal() as db:
            db.get(User, int(r.json()["user"]["id"])).role = role
            db.commit()
    return r


def change(c, csrf, **kw):
    return c.patch(f"{API}/me", json={"name": "Новое имя"}, headers={"X-CSRF-Token": csrf, **kw})


def test_sign_in_sets_an_httponly_cookie_and_no_token_in_the_body(browser):
    r = register(browser)
    assert r.json()["token"] is None and r.json()["csrf"]
    cookie = r.headers["set-cookie"]
    assert cookie.startswith("session=") and "HttpOnly" in cookie and "SameSite=Lax" in cookie and "Path=/" in cookie
    assert f"Max-Age={int(SESSION_TTL.total_seconds())}" in cookie and SESSION_TTL == timedelta(days=30)
    assert browser.get(f"{API}/me").status_code == 200
    assert TestClient(app).get(f"{API}/me").status_code == 401  # nothing without the cookie


def test_secure_in_production(monkeypatch):
    monkeypatch.setattr(settings, "production", True)
    assert "Secure" in cookie_header("x", "y", 10)


def test_a_change_needs_the_csrf_token_of_this_session(browser):
    csrf = register(browser).json()["csrf"]
    assert browser.patch(f"{API}/me", json={"name": "X"}).status_code == 403
    assert change(browser, "0" * 64).status_code == 403
    assert change(browser, csrf).status_code == 200
    again = browser.get(f"{API}/auth/session").json()  # a new tab or the installed app started again
    assert again["csrf"] == csrf and again["user"]["name"] == "Новое имя" and again["impersonating"] is False and again["token"] is None
    other = TestClient(app)
    assert change(browser, register(other).json()["csrf"]).status_code == 403  # another session's token


def test_a_tab_whose_session_was_replaced_is_told_by_code_and_can_take_the_new_token(browser):
    """Two tabs (or a tab and the installed app) share one cookie jar. The second signs in again: the cookie now names a
    new session, the first tab's token is stale. The answer says so by `code`, and /auth/session hands out the new one."""
    first = register(browser).json()
    email = first["user"]["email"]
    second = browser.post(f"{API}/auth/login", json={"email": email, "password": PW})
    assert second.status_code == 200, second.text
    stale = change(browser, first["csrf"])
    assert stale.status_code == 403
    assert stale.json()["code"] == "csrf" and stale.json()["detail"].startswith("Страница устарела")
    fresh = browser.get(f"{API}/auth/session").json()
    assert fresh["csrf"] == second.json()["csrf"] != first["csrf"] and fresh["user"]["id"] == first["user"]["id"]
    assert change(browser, fresh["csrf"]).status_code == 200


def test_a_page_of_another_site_is_refused(browser):
    csrf = register(browser).json()["csrf"]
    assert change(browser, csrf, Origin="https://evil.example").status_code == 403
    assert change(browser, csrf, Origin=settings.cors_origins[0]).status_code == 200
    assert change(browser, csrf, Origin="http://testserver").status_code == 200  # the API's own site
    email = f"x-{uuid.uuid4().hex[:6]}@example.com"
    r = browser.post(f"{API}/auth/register", json={"email": email, "password": PW, "name": "Т"},
                     headers={"Origin": "https://evil.example"})
    assert r.status_code == 403 and "set-cookie" not in r.headers


def test_sign_out_clears_the_cookie_and_ends_the_session(browser):
    csrf = register(browser).json()["csrf"]
    kept = browser.cookies["session"]
    r = browser.post(f"{API}/auth/logout", headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200 and "Max-Age=0" in r.headers["set-cookie"]
    assert browser.get(f"{API}/me").status_code == 401
    assert TestClient(app, cookies={"session": kept}).get(f"{API}/me").status_code == 401  # a copied cookie too


def test_the_session_is_extended_by_use_once_a_day(browser):
    uid = int(register(browser).json()["user"]["id"])
    r = browser.get(f"{API}/me")
    assert "set-cookie" not in r.headers  # fresh: nothing to extend
    with SessionLocal() as db:
        row = db.query(AuthSession).filter_by(user_id=uid).one()
        row.expires_at = datetime.now(timezone.utc) + timedelta(days=3)
        db.commit()
    r = browser.get(f"{API}/me")
    assert r.status_code == 200 and "Max-Age=2592000" in r.headers["set-cookie"]
    with SessionLocal() as db:
        left = db.query(AuthSession).filter_by(user_id=uid).one().expires_at.replace(tzinfo=timezone.utc)
    assert left - datetime.now(timezone.utc) > timedelta(days=29)
    assert browser.get(f"{API}/me").status_code == 200  # the new cookie works


def test_an_expired_session_answers_401_and_clears_the_cookie(browser):
    uid = int(register(browser).json()["user"]["id"])
    with SessionLocal() as db:
        db.query(AuthSession).filter_by(user_id=uid).one().expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()
    r = browser.get(f"{API}/me")
    assert r.status_code == 401 and "Max-Age=0" in r.headers["set-cookie"]


def test_new_password_moves_the_cookie_to_a_new_session(browser):
    csrf = register(browser).json()["csrf"]
    old = browser.cookies["session"]
    r = browser.post(f"{API}/auth/password", json={"current": PW, "new": "another-pass-34"}, headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200 and r.json()["csrf"] != csrf
    assert browser.get(f"{API}/me").status_code == 200
    assert TestClient(app, cookies={"session": old}).get(f"{API}/me").status_code == 401


def test_a_bearer_session_moves_into_the_cookie(client, browser):
    token = register(TestClient(app)).cookies["session"]
    r = browser.post(f"{API}/auth/cookie", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200 and r.json()["csrf"]
    assert browser.get(f"{API}/me").status_code == 200


def test_the_administrator_works_in_a_users_account_and_comes_back(browser):
    admin = register(browser, role="admin").json()
    browser.post(f"{API}/auth/login", json={"email": admin["user"]["email"], "password": PW})  # the role is in /me now
    csrf = browser.get(f"{API}/auth/session").json()["csrf"]
    user = register(TestClient(app)).json()["user"]
    r = browser.post(f"{API}/admin/users/{user['id']}/impersonate", headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200, r.text
    assert "session_back=" in r.headers["set-cookie"] and "Max-Age=1800" in r.headers["set-cookie"]
    assert browser.get(f"{API}/me").json()["id"] == user["id"]
    assert browser.get(f"{API}/auth/session").json()["impersonating"] is True
    assert browser.get(f"{API}/admin/users").status_code == 403  # the administrator's rights stay behind
    r = browser.post(f"{API}/auth/back")
    assert r.status_code == 200 and r.json()["user"]["id"] == admin["user"]["id"]
    assert browser.get(f"{API}/me").json()["id"] == admin["user"]["id"]
    assert "session_back" not in browser.cookies
    with SessionLocal() as db:
        assert db.query(AuthSession).filter(AuthSession.user_id == int(user["id"]),
                                            AuthSession.impersonator_id.isnot(None)).count() == 0
        assert db.query(AuditLog).filter_by(action="impersonation_end", actor_id=int(user["id"])).count() == 1
    assert browser.post(f"{API}/auth/back").status_code == 401  # nothing to come back to


def test_no_way_back_without_the_administrators_own_cookie(browser):
    register(browser)
    r = browser.post(f"{API}/auth/back")
    assert r.status_code == 401
    assert browser.get(f"{API}/me").status_code == 401  # and the session cookie is cleared too
