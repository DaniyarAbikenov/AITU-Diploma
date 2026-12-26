"""Telegram Mini App sign-in: the signature of initData, a first visit that makes an account, «I already have an account»."""
import hashlib
import hmac
import json
import time
from urllib.parse import urlencode

import pytest
from sqlalchemy import select

from app.core.config import settings
from app.core.db import SessionLocal
from app.models import AuthSession, TelegramLink, User
from app.services import telegram_webapp as webapp
from tests.conftest import API

TOKEN = "123:test-token"


def signed(tg_id: int, age: int = 0, token: str = TOKEN, first="Айдар", **extra) -> str:
    fields = {"auth_date": str(int(time.time()) - age), "query_id": "AAE", "user": json.dumps({"id": tg_id, "first_name": first}), **extra}
    check = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    return urlencode({**fields, "hash": hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()})


@pytest.fixture()
def site_user(client):
    """A person who registered on the site with an e-mail and a password."""
    import uuid

    email, password = f"user-{uuid.uuid4().hex[:8]}@example.com", "secret-test-12"
    assert client.post(f"{API}/auth/register", json={"email": email, "password": password, "name": "Тест", "consent": True}).status_code == 201
    return {"email": email, "password": password}


@pytest.fixture()
def miniapp(monkeypatch):
    monkeypatch.setattr(settings, "telegram_token", TOKEN)
    monkeypatch.setattr(settings, "telegram_bot_username", "test_bot")
    monkeypatch.setattr(settings, "telegram_webhook_secret", "s" * 32)
    monkeypatch.setattr(settings, "telegram_miniapp_enabled", True)
    monkeypatch.setattr(settings, "require_consent", True)


def tg_id() -> int:
    import random

    return random.randint(10**10, 10**11)


def test_verify_accepts_a_signed_copy_and_refuses_the_rest(miniapp):
    uid = tg_id()
    assert webapp.verify(signed(uid))["id"] == uid
    for bad in (signed(uid, token="999:other"), signed(uid, age=7200), signed(uid, age=-600), "", "hash=x", signed(uid) + "x"):
        with pytest.raises(webapp.BadInitData):
            webapp.verify(bad)
    tampered = signed(uid).replace(f"%22id%22%3A+{uid}", f"%22id%22%3A+{uid + 1}")
    with pytest.raises(webapp.BadInitData):
        webapp.verify(tampered)


def test_off_by_default(client, monkeypatch):
    monkeypatch.setattr(settings, "telegram_miniapp_enabled", False)
    assert client.post(f"{API}/auth/telegram", json={"initData": signed(1)}).status_code == 404


def test_bad_signature_is_401(client, miniapp):
    r = client.post(f"{API}/auth/telegram", json={"initData": signed(tg_id(), token="1:x")})
    assert r.status_code == 401


def test_first_visit_registers_then_signs_in(client, miniapp):
    uid = tg_id()
    first = client.post(f"{API}/auth/telegram", json={"initData": signed(uid)}).json()
    assert first["status"] == "new" and first["firstName"] == "Айдар" and first["auth"] is None
    no_consent = client.post(f"{API}/auth/telegram/register", json={"initData": signed(uid), "consent": False})
    assert no_consent.status_code == 422
    r = client.post(f"{API}/auth/telegram/register", json={"initData": signed(uid), "consent": True})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["token"] and body["user"]["name"] == "Айдар" and body["user"]["email"].endswith("@telegram.invalid")
    me = client.get(f"{API}/auth/session", headers={"Authorization": f"Bearer {body['token']}"})
    assert me.status_code == 200 and me.json()["user"]["id"] == body["user"]["id"]
    again = client.post(f"{API}/auth/telegram", json={"initData": signed(uid)}).json()
    assert again["status"] == "signed_in" and again["auth"]["user"]["id"] == body["user"]["id"]
    assert client.post(f"{API}/auth/telegram/register", json={"initData": signed(uid), "consent": True}).status_code == 409
    with SessionLocal() as db:
        u = db.get(User, int(body["user"]["id"]))
        assert u.consent_at is not None and db.scalar(select(TelegramLink.chat_id).where(TelegramLink.user_id == u.id)) == uid


def test_no_password_login_for_a_telegram_account(client, miniapp):
    uid = tg_id()
    email = client.post(f"{API}/auth/telegram/register", json={"initData": signed(uid), "consent": True}).json()["user"]["email"]
    assert client.post(f"{API}/auth/login", json={"email": email, "password": ""}).status_code in (401, 422)
    assert client.post(f"{API}/auth/telegram/link", json={"initData": signed(tg_id()), "email": email, "password": "x"}).status_code == 401


def test_existing_account_is_linked_by_password(client, miniapp, site_user):
    uid = tg_id()
    email, password = site_user["email"], site_user["password"]
    wrong = client.post(f"{API}/auth/telegram/link", json={"initData": signed(uid), "email": email, "password": "nope-nope-1"})
    assert wrong.status_code == 401
    r = client.post(f"{API}/auth/telegram/link", json={"initData": signed(uid), "email": email, "password": password})
    assert r.status_code == 200, r.text
    assert r.json()["user"]["email"] == email
    again = client.post(f"{API}/auth/telegram", json={"initData": signed(uid)}).json()
    assert again["status"] == "signed_in" and again["auth"]["user"]["email"] == email


def test_a_telegram_with_an_account_is_not_moved_silently(client, miniapp, site_user):
    uid = tg_id()
    client.post(f"{API}/auth/telegram/register", json={"initData": signed(uid), "consent": True})
    r = client.post(f"{API}/auth/telegram/link", json={"initData": signed(uid), "email": site_user["email"], "password": site_user["password"]})
    assert r.status_code == 409


def test_no_letters_to_the_placeholder_address():
    from app.services import mail

    with SessionLocal() as db, pytest.raises(mail.MailError):
        mail.enqueue(db, "tg-1@telegram.invalid", "test")


def test_each_open_replaces_the_telegram_session_instead_of_adding_a_row(client, miniapp):
    uid = tg_id()
    client.post(f"{API}/auth/telegram/register", json={"initData": signed(uid), "consent": True})
    for _ in range(3):
        last = client.post(f"{API}/auth/telegram", json={"initData": signed(uid)}).json()["auth"]
    with SessionLocal() as db:
        rows = db.scalars(select(AuthSession).where(AuthSession.user_id == int(last["user"]["id"]), AuthSession.device == "Telegram")).all()
    assert len(rows) == 1
    assert client.get(f"{API}/auth/session", headers={"Authorization": f"Bearer {last['token']}"}).status_code == 200
