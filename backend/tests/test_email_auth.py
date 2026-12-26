"""Proof of the e-mail address and the forgotten password: one-time links from letters."""
import re
import uuid

import pytest
from sqlalchemy import delete, select

from app.core.config import settings
from app.core.db import SessionLocal
from app.models import EmailOutbox, EmailToken, User
from app.models.base import utcnow
from app.services import mail, sysvars
from tests.conftest import API

PASSWORD = "secret-test-12"
NEW = "another-secret-34"


@pytest.fixture()
def letters(monkeypatch):
    """Mail is on; letters stay in the queue (params keep the link) and nothing leaves the process."""
    for k, v in (("smtp_host", "smtp.test.invalid"), ("smtp_from", "noreply@test.invalid"), ("smtp_security", "starttls"),
                 ("app_url", "https://navigator.test")):
        monkeypatch.setattr(settings, k, v)
    monkeypatch.setattr(mail, "_smtp_send", lambda msg: None)
    with SessionLocal() as db:
        db.execute(delete(EmailOutbox))
        sysvars.put(db, "mail.enabled", True, None)
        db.commit()
    yield
    with SessionLocal() as db:
        sysvars.put(db, "mail.enabled", False, None)
        db.commit()


def register(client):
    email = f"mail-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": PASSWORD, "name": "Аня", "consent": True})
    assert r.status_code == 201, r.text
    assert r.json()["user"]["emailVerified"] is False
    return email, {"Authorization": f"Bearer {r.cookies['session']}"}


def token_of(email: str, template: str) -> str:
    with SessionLocal() as db:
        row = db.scalars(select(EmailOutbox).where(EmailOutbox.to_email == email, EmailOutbox.template == template)
                         .order_by(EmailOutbox.id.desc())).first()
        assert row is not None and row.params, "the letter with the link is queued"
        return re.search(r"token=([\w-]+)", row.params["link"]).group(1)


def verified(email: str) -> bool:
    with SessionLocal() as db:
        return db.scalar(select(User.email_verified_at).where(User.email == email)) is not None


def test_registration_sends_a_link_and_it_proves_the_address_once(client, letters):
    email, h = register(client)
    token = token_of(email, "confirm_email")
    assert not verified(email)
    assert client.post(f"{API}/auth/email/confirm", json={"token": token}).status_code == 200
    assert verified(email)
    assert client.get(f"{API}/me", headers=h).json()["emailVerified"] is True
    assert client.post(f"{API}/auth/email/confirm", json={"token": token}).status_code == 400  # used up


def test_a_wrong_expired_or_moved_link_is_one_answer(client, letters):
    email, h = register(client)
    assert client.post(f"{API}/auth/email/confirm", json={"token": "x" * 43}).status_code == 400
    token = token_of(email, "confirm_email")
    with SessionLocal() as db:  # the link is older than a day
        db.execute(EmailToken.__table__.update().values(expires_at=utcnow().replace(year=2020)))
        db.commit()
    r = client.post(f"{API}/auth/email/confirm", json={"token": token})
    assert r.status_code == 400 and not verified(email)
    # an address that changed after the letter was sent: the old link is dead
    assert client.post(f"{API}/auth/email/send", headers=h).status_code == 200
    token = token_of(email, "confirm_email")
    with SessionLocal() as db:
        db.execute(User.__table__.update().where(User.email == email).values(email=f"moved-{email}"))
        db.commit()
    assert client.post(f"{API}/auth/email/confirm", json={"token": token}).status_code == 400
    assert not verified(f"moved-{email}")


def test_resend_voids_the_previous_link(client, letters):
    email, h = register(client)
    first = token_of(email, "confirm_email")
    assert client.post(f"{API}/auth/email/send", headers=h).status_code == 200
    second = token_of(email, "confirm_email")
    assert first != second
    assert client.post(f"{API}/auth/email/confirm", json={"token": first}).status_code == 400
    assert client.post(f"{API}/auth/email/confirm", json={"token": second}).status_code == 200


def test_resend_needs_a_session_and_mail(client, letters, new_user):
    assert client.post(f"{API}/auth/email/send").status_code == 401
    with SessionLocal() as db:
        sysvars.put(db, "mail.enabled", False, None)
        db.commit()
    assert client.post(f"{API}/auth/email/send", headers=new_user).status_code == 409


def test_registration_works_with_mail_off(client):
    email = f"off-{uuid.uuid4().hex[:8]}@example.com"
    assert client.post(f"{API}/auth/register", json={"email": email, "password": PASSWORD, "name": "Аня", "consent": True}).status_code == 201
    with SessionLocal() as db:
        assert db.scalar(select(EmailToken.id).join(User, User.id == EmailToken.user_id).where(User.email == email)) is None


def test_forgot_answers_the_same_for_a_stranger_and_sends_only_to_an_account(client, letters):
    email, _ = register(client)
    ghost = f"ghost-{uuid.uuid4().hex[:8]}@example.com"
    a = client.post(f"{API}/auth/password/forgot", json={"email": email})
    b = client.post(f"{API}/auth/password/forgot", json={"email": ghost})
    assert a.status_code == b.status_code == 200 and a.json() == b.json()
    token_of(email, "password_reset")
    with SessionLocal() as db:
        assert db.scalar(select(EmailOutbox.id).where(EmailOutbox.to_email == ghost)) is None


def test_reset_sets_the_password_ends_sessions_and_works_once(client, letters):
    email, h = register(client)
    assert client.post(f"{API}/auth/password/forgot", json={"email": email}).status_code == 200
    token = token_of(email, "password_reset")
    weak = client.post(f"{API}/auth/password/reset", json={"token": token, "password": "1234567890"})
    assert weak.status_code == 422  # the link survives a refused password
    r = client.post(f"{API}/auth/password/reset", json={"token": token, "password": NEW})
    assert r.status_code == 200
    assert client.get(f"{API}/me", headers=h).status_code == 401  # the old session is gone
    assert client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD}).status_code == 401
    assert client.post(f"{API}/auth/login", json={"email": email, "password": NEW}).status_code == 200
    assert verified(email)  # opening the link proved the address
    assert client.post(f"{API}/auth/password/reset", json={"token": token, "password": "third-secret-56"}).status_code == 400


def test_a_confirm_link_cannot_reset_a_password(client, letters):
    email, _ = register(client)
    token = token_of(email, "confirm_email")
    assert client.post(f"{API}/auth/password/reset", json={"token": token, "password": NEW}).status_code == 400
    assert client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD}).status_code == 200


def test_telegram_placeholder_and_demo_get_no_letters(client, letters):
    with SessionLocal() as db:
        u = User(email="tg-777@telegram.invalid", name="Т", password_hash="x")
        db.add(u)
        db.commit()
    assert client.post(f"{API}/auth/password/forgot", json={"email": "tg-777@telegram.invalid"}).status_code == 200
    assert client.post(f"{API}/auth/password/forgot", json={"email": "demo@zapas.kz"}).status_code == 200
    with SessionLocal() as db:
        assert db.scalar(select(EmailOutbox.id).where(EmailOutbox.template == "password_reset")) is None


def test_site_state_says_whether_mail_is_on(client, letters):
    assert client.get(f"{API}/features/public").json()["mail"] is True
    with SessionLocal() as db:
        sysvars.put(db, "mail.enabled", False, None)
        db.commit()
    assert client.get(f"{API}/features/public").json()["mail"] is False
