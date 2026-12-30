"""A new password leaves the account with that password only (services/identities.close_other_doors)."""
import re
import uuid
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.core.config import settings
from app.core.db import SessionLocal
from app.models import EmailToken, PasskeyCredential, TelegramLink, User, UserIdentity
from app.services import email_tokens, identities, oauth
from tests.conftest import API
from tests.test_passkeys import Device, on  # noqa: F401 (on is a fixture)
from tests.test_telegram import say, tap, tgbot  # noqa: F401
from tests.test_telegram_app import miniapp, signed, tg_id  # noqa: F401

OLD, NEW = "secret-test-12", "brand-new-Pass-77"


@pytest.fixture()
def google(monkeypatch):
    """Google that vouches for whoever `claims` names."""
    for k, v in (("google_client_id", "cid"), ("google_client_secret", "s"), ("app_url", "https://navigator.test")):
        monkeypatch.setattr(settings, k, v)
    who = {}
    monkeypatch.setattr(oauth, "fetch_claims", lambda p, code, st: oauth.Claims(subject=who["sub"], email=who["email"], name="A"))
    return who


def register(client):
    email = f"door-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": OLD, "name": "Тест", "consent": True})
    assert r.status_code == 201, r.text
    return email, {"Authorization": f"Bearer {r.cookies['session']}"}


def come_back(client, url, cookie):
    state = re.search(r"[?&]state=([^&]+)", url).group(1)
    return client.get(f"{API}/auth/oauth/google/callback", params={"code": "c", "state": state},
                      headers={"Cookie": f"oauth_state={cookie}"}, follow_redirects=False)


def link_google(client, h):
    r = client.post(f"{API}/me/identities/google/start", headers=h)
    return r.json()["url"], r.cookies["oauth_state"]


def add_passkey(client, h):
    d = Device()
    b = client.post(f"{API}/auth/passkeys/options", headers=h).json()
    r = client.post(f"{API}/auth/passkeys", headers=h, json={"challengeId": b["challengeId"], "credential": d.register(b["options"]), "name": "x"})
    assert r.status_code == 201, r.text
    return d


def passkey_status(client, d):
    b = client.post(f"{API}/auth/passkey/options").json()
    return client.post(f"{API}/auth/passkey/login", json={"challengeId": b["challengeId"], "credential": d.sign_in(b["options"])}).status_code


def mcp_token(client, h):
    return client.post(f"{API}/assistant/mcp/tokens", headers=h, json={"name": "x", "scopes": ["get_reserve"], "expiresInDays": 365}).json()["token"]


def mcp_status(client, token):
    return client.post(f"{API}/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"}, headers={"Authorization": "Bearer " + token}).status_code


def connect_chat(client, tgbot, h):  # noqa: F811
    chat = tg_id()
    say(client, chat, "/start " + client.post(f"{API}/me/telegram/link", headers=h).json()["url"].split("start=")[1])
    tap(client, tgbot, chat, tgbot.data("Да"))
    return chat


def reset(client, email):
    raw = uuid.uuid4().hex
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == email))
        db.add(EmailToken(user_id=u.id, purpose="reset", email=email, token_hash=email_tokens._hash(raw), expires_at=email_tokens._now() + timedelta(hours=1)))
        db.commit()
    r = client.post(f"{API}/auth/password/reset", json={"token": raw, "password": NEW})
    assert r.status_code == 200, r.text


def change(client, h):
    r = client.post(f"{API}/auth/password", headers=h, json={"current": OLD, "new": NEW})
    assert r.status_code == 200, r.text


def by_admin(client, email):
    admin, h = register(client)
    with SessionLocal() as db:
        db.scalar(select(User).where(User.email == admin)).role = "admin"
        uid = db.scalar(select(User.id).where(User.email == email))
        db.commit()
    r = client.post(f"{API}/admin/users/{uid}/password", headers=h, json={"password": NEW})
    assert r.status_code == 200, r.text


def take_back(client, email):
    with SessionLocal() as db:
        identities.take_back_unproved(db, db.scalar(select(User).where(User.email == email)))
        db.commit()


@pytest.mark.parametrize("way", ["reset", "reset_proved", "change", "admin", "take_back"])
def test_a_new_password_closes_every_other_way_in(client, on, tgbot, miniapp, google, way):  # noqa: F811
    email, h = register(client)
    if way == "reset_proved":  # the letter with the confirmation was opened: it makes no difference
        with SessionLocal() as db:
            db.scalar(select(User).where(User.email == email)).email_verified_at = email_tokens._now()
            db.commit()
    google.update(sub=uuid.uuid4().hex, email=f"other-{uuid.uuid4().hex[:6]}@example.com")
    come_back(client, *link_google(client, h))
    device, token, chat = add_passkey(client, h), mcp_token(client, h), connect_chat(client, tgbot, h)
    assert passkey_status(client, device) == 200 and mcp_status(client, token) == 200

    {"reset": lambda: reset(client, email), "reset_proved": lambda: reset(client, email), "change": lambda: change(client, h),
     "admin": lambda: by_admin(client, email), "take_back": lambda: take_back(client, email)}[way]()

    assert client.get(f"{API}/me", headers=h).status_code == 401
    assert passkey_status(client, device) != 200
    assert mcp_status(client, token) == 401
    assert client.post(f"{API}/auth/telegram", json={"initData": signed(chat)}).json()["status"] == "new"
    r = client.get(f"{API}/auth/oauth/google/start", follow_redirects=False)
    assert "oauth-consent" in come_back(client, r.headers["location"], r.cookies["oauth_state"]).headers["location"]  # a stranger now
    if way != "take_back":
        assert client.post(f"{API}/auth/login", json={"email": email, "password": NEW}).status_code == 200


def test_a_link_started_before_the_reset_does_not_finish_after_it(client, google, tgbot):  # noqa: F811
    email, h = register(client)
    google.update(sub=uuid.uuid4().hex, email="late@example.com")
    trip = link_google(client, h)
    code = client.post(f"{API}/me/telegram/link", headers=h).json()["url"].split("start=")[1]
    reset(client, email)
    come_back(client, *trip)
    chat = tg_id()
    say(client, chat, "/start " + code)
    assert "устарела" in tgbot.sent[-1][1]
    with SessionLocal() as db:
        assert db.scalar(select(UserIdentity.id).where(UserIdentity.subject == google["sub"])) is None
        assert db.scalar(select(TelegramLink.id).where(TelegramLink.chat_id == chat)) is None


def test_google_with_the_address_of_the_account_stays(client, google):
    email, h = register(client)
    google.update(sub=uuid.uuid4().hex, email=email)
    come_back(client, *link_google(client, h))
    reset(client, email)
    r = client.get(f"{API}/auth/oauth/google/start", follow_redirects=False)
    r = come_back(client, r.headers["location"], r.cookies["oauth_state"])
    assert client.get(f"{API}/me", headers={"Authorization": f"Bearer {r.cookies['session']}"}).json()["email"] == email


def test_an_account_made_in_telegram_keeps_its_only_door(client, miniapp):  # noqa: F811
    chat = tg_id()
    r = client.post(f"{API}/auth/telegram/register", json={"initData": signed(chat), "consent": True})
    by_admin(client, r.json()["user"]["email"])
    assert client.post(f"{API}/auth/telegram", json={"initData": signed(chat)}).json()["status"] == "signed_in"


def test_a_change_made_in_telegram_keeps_the_chat(client, tgbot, miniapp):  # noqa: F811
    email, h = register(client)
    chat = connect_chat(client, tgbot, h)
    token = client.post(f"{API}/auth/telegram", json={"initData": signed(chat)}).json()["auth"]["token"]
    change(client, {"Authorization": f"Bearer {token}"})
    assert client.post(f"{API}/auth/telegram", json={"initData": signed(chat)}).json()["status"] == "signed_in"


def test_another_person_is_not_touched(client, on):  # noqa: F811
    email, h = register(client)
    _, other = register(client)
    device = add_passkey(client, other)
    reset(client, email)
    assert client.get(f"{API}/me", headers=other).status_code == 200 and passkey_status(client, device) == 200
    with SessionLocal() as db:
        assert db.scalar(select(PasskeyCredential.id)) is not None
