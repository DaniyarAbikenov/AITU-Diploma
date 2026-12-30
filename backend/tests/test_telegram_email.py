"""Telegram Mini App sign-in by a code sent to an e-mail, and «Добавить почту» for Telegram accounts."""
import uuid

from sqlalchemy import select

from app.core.db import SessionLocal
from app.models import EmailOutbox, PasskeyCredential, TelegramLink, User
from tests.conftest import API
from tests.test_email_auth import PASSWORD, letters, register  # noqa: F401
from tests.test_telegram_app import miniapp, signed, site_user, tg_id  # noqa: F401


def code_for(email: str) -> str:
    with SessionLocal() as db:
        row = db.scalars(select(EmailOutbox).where(EmailOutbox.to_email == email, EmailOutbox.template == "login_code")
                         .order_by(EmailOutbox.id.desc())).first()
        assert row is not None and row.params
        return row.params["code"]


def ask(client, uid, email):
    return client.post(f"{API}/auth/telegram/email", json={"initData": signed(uid), "email": email})


def verify(client, uid, email, code, **extra):
    return client.post(f"{API}/auth/telegram/email/verify", json={"initData": signed(uid), "email": email, "code": code, **extra})


def link_of(uid):
    with SessionLocal() as db:
        return db.scalar(select(TelegramLink.user_id).where(TelegramLink.chat_id == uid))


def test_code_links_telegram_to_the_account_with_that_address(client, miniapp, letters):  # noqa: F811
    email, _ = register(client)
    with SessionLocal() as db:  # the address was proved earlier
        db.execute(User.__table__.update().where(User.email == email).values(email_verified_at=User.created_at))
        db.commit()
    uid = tg_id()
    assert ask(client, uid, email).status_code == 200
    assert verify(client, uid, email, "000000").status_code == 400
    r = verify(client, uid, email, code_for(email))
    assert r.status_code == 200 and r.json()["user"]["email"] == email
    assert link_of(uid) is not None
    assert client.post(f"{API}/auth/telegram", json={"initData": signed(uid)}).json()["status"] == "signed_in"
    assert client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD}).status_code == 200  # password kept


def test_a_new_address_makes_a_new_proved_account(client, miniapp, letters):  # noqa: F811
    email, uid = f"new-{uuid.uuid4().hex[:8]}@example.com", tg_id()
    assert ask(client, uid, email).status_code == 200
    code = code_for(email)
    assert verify(client, uid, email, code).status_code == 422  # consent is asked
    assert ask(client, uid, email).status_code == 200
    r = verify(client, uid, email, code_for(email), consent=True)
    assert r.status_code == 201 or r.status_code == 200
    assert r.json()["user"]["emailVerified"] is True


def test_the_code_is_for_one_address_one_chat_and_one_use(client, miniapp, letters):  # noqa: F811
    email, _ = register(client)
    other, uid, intruder = f"o-{uuid.uuid4().hex[:6]}@example.com", tg_id(), tg_id()
    assert ask(client, uid, email).status_code == 200
    code = code_for(email)
    assert verify(client, uid, other, code).status_code == 400  # the code of another address
    assert ask(client, uid, email).status_code == 200
    code = code_for(email)
    assert verify(client, intruder, email, code).status_code == 400  # another Telegram
    assert verify(client, uid, email, code, consent=True).status_code == 200
    assert verify(client, uid, email, code, consent=True).status_code == 409  # this Telegram is connected now


def test_five_wrong_tries_void_the_code(client, miniapp, letters):  # noqa: F811
    email, _ = register(client)
    uid = tg_id()
    assert ask(client, uid, email).status_code == 200
    code = code_for(email)
    wrong = "111111" if code != "111111" else "222222"
    for _ in range(5):
        assert verify(client, uid, email, wrong).status_code == 400
    assert verify(client, uid, email, code).status_code == 400


def test_an_unproved_account_is_taken_back_by_the_mailbox_owner(client, miniapp, letters):  # noqa: F811
    """Someone signed up with an address that is not theirs; the real owner comes through Telegram."""
    email, squatter = register(client)
    with SessionLocal() as db:
        uid_of = db.scalar(select(User.id).where(User.email == email))
        db.add(PasskeyCredential(user_id=uid_of, credential_id=b"c", public_key=b"k", sign_count=0, name="x"))
        db.commit()
    uid = tg_id()
    assert ask(client, uid, email).status_code == 200
    assert verify(client, uid, email, code_for(email), consent=True).status_code == 200
    assert client.get(f"{API}/me", headers=squatter).status_code == 401  # their session is gone
    assert client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD}).status_code == 401  # and their password
    with SessionLocal() as db:
        assert db.scalar(select(PasskeyCredential.id).where(PasskeyCredential.user_id == uid_of)) is None
        assert db.scalar(select(User.email_verified_at).where(User.id == uid_of)) is not None
    assert link_of(uid) == uid_of


def test_the_answer_does_not_tell_whether_an_account_exists(client, miniapp, letters):  # noqa: F811
    email, _ = register(client)
    a = ask(client, tg_id(), email)
    b = ask(client, tg_id(), f"nobody-{uuid.uuid4().hex[:6]}@example.com")
    assert a.status_code == b.status_code == 200 and a.json() == b.json()


def test_an_empty_account_gives_its_address_to_the_owner_of_the_mailbox(client, miniapp, letters):  # noqa: F811
    email, other_h = register(client)
    with SessionLocal() as db:
        other = db.scalar(select(User.id).where(User.email == email))
        db.add(PasskeyCredential(user_id=other, credential_id=uuid.uuid4().bytes, public_key=b"k"))
        db.commit()
    r = client.post(f"{API}/auth/telegram/register", json={"initData": signed(tg_id()), "consent": True})
    h, uid = {"Authorization": "Bearer " + r.json()["token"]}, int(r.json()["user"]["id"])
    assert client.post(f"{API}/me/email", headers=h, json={"email": email}).status_code == 200
    assert client.get(f"{API}/me", headers=other_h).status_code == 200  # nothing happens before the code
    assert client.post(f"{API}/me/email/verify", headers=h, json={"code": code_for(email)}).status_code == 200
    assert client.get(f"{API}/me", headers=h).json()["email"] == email
    assert client.get(f"{API}/me", headers=other_h).status_code == 401
    assert client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD}).status_code == 401  # its password is not taken over
    with SessionLocal() as db:
        assert db.get(User, other) is None
        assert db.scalar(select(PasskeyCredential.id).where(PasskeyCredential.user_id == uid)) is None


def test_an_account_that_got_data_before_the_code_keeps_its_address(client, miniapp, letters):  # noqa: F811
    email, other_h = register(client)
    r = client.post(f"{API}/auth/telegram/register", json={"initData": signed(tg_id()), "consent": True})
    h = {"Authorization": "Bearer " + r.json()["token"]}
    assert client.post(f"{API}/me/email", headers=h, json={"email": email}).status_code == 200
    card = {"bank": "Kaspi", "name": "Карта", "kind": "current", "balance": 1000, "currency": "KZT"}
    assert client.post(f"{API}/accounts", headers=other_h, json=card).status_code in (200, 201)
    assert client.post(f"{API}/me/email/verify", headers=h, json={"code": code_for(email)}).status_code == 409
    assert client.get(f"{API}/me", headers=other_h).json()["email"] == email


def test_add_an_address_to_a_telegram_account(client, miniapp, letters, site_user):  # noqa: F811
    uid = tg_id()
    r = client.post(f"{API}/auth/telegram/register", json={"initData": signed(uid), "consent": True})
    assert r.status_code == 201
    h = {"Authorization": "Bearer " + r.json()["token"]}
    with SessionLocal() as db:
        db.scalar(select(User).where(User.email == site_user["email"])).phone = "+77010000000"  # not empty
        db.commit()
    taken = client.post(f"{API}/me/email", headers=h, json={"email": site_user["email"]})
    assert taken.status_code == 409  # that address is another account with data: no silent merge
    email = f"add-{uuid.uuid4().hex[:8]}@example.com"
    assert client.post(f"{API}/me/email", headers=h, json={"email": email}).status_code == 200
    assert client.post(f"{API}/me/email/verify", headers=h, json={"code": "000000"}).status_code == 400
    assert client.post(f"{API}/me/email/verify", headers=h, json={"code": code_for(email)}).status_code == 200
    me = client.get(f"{API}/me", headers=h).json()
    assert me["email"] == email and me["emailVerified"] is True
    assert client.post(f"{API}/me/email", headers=h, json={"email": f"x-{email}"}).status_code == 409  # already has one


def test_mail_off_says_so(client, miniapp):  # noqa: F811
    assert ask(client, tg_id(), "a@example.com").status_code == 409
