"""An account made in Telegram and an account made on the site become one when the person connects the chat on the site
(services/account_merge.py): only an empty account is ever removed, a Telegram-only account is never cut off from its
only way in, and two accounts with data are left as they are."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.core.db import Base, SessionLocal
from app.models import PasskeyCredential, TelegramCode, TelegramLink, User, UserIdentity
from app.services import account_merge
from tests.conftest import API
from tests.test_telegram import say, tap, tgbot  # noqa: F401 (tgbot is a fixture)
from tests.test_telegram_app import miniapp, signed, tg_id  # noqa: F401 (miniapp is a fixture)


@pytest.fixture()
def new_user(client):
    """A person who registered on the site (the Mini App switches the consent on, so it is given here)."""
    email = f"user-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": "secret-test-12", "name": "Тест", "consent": True})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.cookies['session']}"}


def tg_account(client, chat=None, consent=True) -> tuple[dict, int, int]:
    """An account made in the Mini App: (headers, chat id, user id)."""
    chat = chat or tg_id()
    r = client.post(f"{API}/auth/telegram/register", json={"initData": signed(chat), "consent": consent})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}, chat, int(r.json()["user"]["id"])


def site_account(client, new_user) -> int:
    with SessionLocal() as db:
        return db.scalar(select(User.id).order_by(User.id.desc()))


def add_card(client, h, name="Карта"):
    r = client.post(f"{API}/accounts", headers=h, json={"bank": "Kaspi", "name": name, "kind": "current", "balance": 100_000, "currency": "KZT"})
    assert r.status_code in (200, 201), r.text


def start_link(client, tgbot, site_headers, chat):
    """The site account asks for «Привязать Telegram», the chat presses Start and answers «Да»."""
    url = client.post(f"{API}/me/telegram/link", headers=site_headers).json()["url"]
    say(client, chat, "/start " + url.split("start=")[1])
    tap(client, tgbot, chat, tgbot.data("Да"))


def users(*ids):
    with SessionLocal() as db:
        return [db.get(User, i) for i in ids]


def link_of(chat):
    with SessionLocal() as db:
        return db.scalar(select(TelegramLink.user_id).where(TelegramLink.chat_id == chat))


def test_a_fresh_account_is_empty_and_one_with_a_card_is_not(client, new_user):
    uid = site_account(client, new_user)
    with SessionLocal() as db:
        assert account_merge.holds_data(db, db.get(User, uid)) is False
    add_card(client, new_user)
    with SessionLocal() as db:
        assert account_merge.holds_data(db, db.get(User, uid)) is True


def test_every_table_with_a_user_is_data_unless_it_is_listed_as_a_way_in(client):
    names = {t.name for t in Base.metadata.sorted_tables if "user_id" in t.c}
    assert account_merge.NOT_DATA_TABLES <= names  # a renamed table must not stay in the list unnoticed


def test_the_bot_does_not_unlink_the_only_way_in(client, tgbot, miniapp):
    h, chat, uid = tg_account(client)
    say(client, chat, "/stop")
    assert link_of(chat) == uid
    assert "другого входа" in tgbot.sent[-1][1] and "Добавить почту" in tgbot.sent[-1][1]


def test_the_site_does_not_unlink_the_only_way_in_either(client, tgbot, miniapp):
    h, chat, uid = tg_account(client)
    r = client.delete(f"{API}/me/telegram", headers=h)
    assert r.status_code == 409
    assert link_of(chat) == uid


def test_a_blocked_bot_mutes_a_telegram_only_account_and_keeps_its_link(client, tgbot, miniapp):
    from app.services import telegram_push

    h, chat, uid = tg_account(client)
    telegram_push._unlink(uid)
    with SessionLocal() as db:
        link = db.scalar(select(TelegramLink).where(TelegramLink.chat_id == chat))
        assert link is not None and (link.digest_on, link.alerts_on, link.weekly_on) == (False, False, False)


def test_unlinking_is_allowed_once_the_account_has_another_way_in(client, tgbot, miniapp):
    h, chat, uid = tg_account(client)
    with SessionLocal() as db:
        u = db.get(User, uid)
        u.email = f"real-{uuid.uuid4().hex[:6]}@example.com"
        db.commit()
    assert client.delete(f"{API}/me/telegram", headers=h).status_code == 200
    assert link_of(chat) is None


def test_the_empty_telegram_account_is_merged_into_the_site_account(client, tgbot, miniapp, new_user):
    site = site_account(client, new_user)
    h, chat, tgid = tg_account(client)
    start_link(client, tgbot, new_user, chat)
    assert "отдельный аккаунт" in tgbot.last()[0] and link_of(chat) == tgid  # asked, nothing done yet
    tap(client, tgbot, chat, tgbot.data("Да, объединить"))
    assert link_of(chat) == site
    with SessionLocal() as db:
        assert db.get(User, tgid) is None  # the empty account is gone
        assert db.get(User, site) is not None
    assert "Готово" in tgbot.last()[0]


def test_nothing_is_deleted_without_the_yes(client, tgbot, miniapp, new_user):
    site = site_account(client, new_user)
    h, chat, tgid = tg_account(client)
    start_link(client, tgbot, new_user, chat)
    tap(client, tgbot, chat, tgbot.data("Нет"))
    assert link_of(chat) == tgid
    with SessionLocal() as db:
        assert db.get(User, tgid) is not None and db.get(User, site) is not None
        assert db.scalars(select(TelegramCode).where(TelegramCode.user_id == site)).first() is None


def test_the_account_with_data_stays_and_takes_the_address_and_password_of_the_empty_one(client, tgbot, miniapp, new_user):
    site = site_account(client, new_user)
    with SessionLocal() as db:
        site_email, site_hash = db.get(User, site).email, db.get(User, site).password_hash
        db.add(UserIdentity(user_id=site, provider="google", subject="g-" + uuid.uuid4().hex, email=site_email))
        db.add(PasskeyCredential(user_id=site, credential_id=uuid.uuid4().bytes, public_key=b"k"))
        db.commit()
    h, chat, tgid = tg_account(client)
    add_card(client, h, "Из Telegram")
    start_link(client, tgbot, new_user, chat)
    tap(client, tgbot, chat, tgbot.data("Да, объединить"))
    with SessionLocal() as db:
        kept = db.get(User, tgid)
        assert db.get(User, site) is None
        assert (kept.email, kept.password_hash) == (site_email, site_hash)
        assert db.scalar(select(UserIdentity.user_id).where(UserIdentity.user_id == tgid)) == tgid  # the Google sign-in moved over
        assert db.scalar(select(PasskeyCredential.user_id).where(PasskeyCredential.user_id == tgid)) == tgid
    assert link_of(chat) == tgid
    login = client.post(f"{API}/auth/login", json={"email": site_email, "password": "secret-test-12"})
    assert login.status_code == 200
    cards = client.get(f"{API}/accounts", headers={"Authorization": f"Bearer {login.cookies['session']}"}).json()
    assert any(a["name"] == "Из Telegram" for a in cards)


def test_the_consent_of_the_removed_account_is_not_lost(client, tgbot, miniapp, new_user):
    site = site_account(client, new_user)
    h, chat, tgid = tg_account(client, consent=True)
    with SessionLocal() as db:
        db.get(User, tgid).consent_at = None  # the account with data never gave it, the empty one did
        db.get(User, site).consent_at = datetime.now(timezone.utc)
        db.commit()
    add_card(client, h)
    start_link(client, tgbot, new_user, chat)
    tap(client, tgbot, chat, tgbot.data("Да, объединить"))
    with SessionLocal() as db:
        assert db.get(User, tgid).consent_at is not None


def test_two_accounts_with_data_are_left_alone(client, tgbot, miniapp, new_user):
    site = site_account(client, new_user)
    add_card(client, new_user)
    h, chat, tgid = tg_account(client)
    add_card(client, h, "Из Telegram")
    start_link(client, tgbot, new_user, chat)
    assert "пока нельзя объединить" in tgbot.last()[0] and "Ничего не изменилось" in tgbot.last()[0]
    assert not any(b["text"].startswith("Да") for row in (tgbot.last()[1] or []) for b in row)
    assert link_of(chat) == tgid
    with SessionLocal() as db:
        assert db.get(User, tgid) is not None and db.get(User, site) is not None


def test_a_confirmation_from_another_chat_or_after_expiry_does_nothing(client, tgbot, miniapp, new_user):
    site = site_account(client, new_user)
    h, chat, tgid = tg_account(client)
    start_link(client, tgbot, new_user, chat)
    data = tgbot.data("Да, объединить")
    tap(client, tgbot, chat + 1, data)  # a stranger's chat
    assert link_of(chat) == tgid
    with SessionLocal() as db:
        db.execute(TelegramCode.__table__.update().values(expires_at=datetime.now(timezone.utc) - timedelta(minutes=1)))
        db.commit()
    tap(client, tgbot, chat, data)
    assert link_of(chat) == tgid
    with SessionLocal() as db:
        assert db.get(User, tgid) is not None and db.get(User, site) is not None


def test_data_that_appears_before_the_yes_stops_the_merge(client, tgbot, miniapp, new_user):
    site = site_account(client, new_user)
    h, chat, tgid = tg_account(client)
    start_link(client, tgbot, new_user, chat)
    add_card(client, h)
    add_card(client, new_user)  # both have data by the time of the answer
    tap(client, tgbot, chat, tgbot.data("Да, объединить"))
    assert "пока нельзя объединить" in tgbot.last()[0]
    with SessionLocal() as db:
        assert db.get(User, tgid) is not None and db.get(User, site) is not None
    assert link_of(chat) == tgid


def test_the_same_outside_sign_in_in_both_accounts_stops_the_merge(client, tgbot, miniapp, new_user):
    site = site_account(client, new_user)
    h, chat, tgid = tg_account(client)
    with SessionLocal() as db:
        for uid in (site, tgid):
            db.add(UserIdentity(user_id=uid, provider="google", subject="g-" + uuid.uuid4().hex))
        db.commit()
    start_link(client, tgbot, new_user, chat)
    assert "один и тот же сервис" in tgbot.last()[0]
    assert link_of(chat) == tgid


def test_a_chat_of_the_same_account_is_connected_as_before(client, tgbot, new_user):
    from tests.test_telegram import connect

    chat = connect(client, tgbot, new_user)
    again = connect(client, tgbot, new_user)
    assert chat != again


def test_the_kazakh_and_english_texts_of_the_merge_exist():
    from app.core import messages
    from app.services import telegram_bot as b

    for text in (b.MERGE_INTRO, b.MERGE_ASK, b.MERGE_DONE, b.MERGE_DONE_SITE, b.NO_UNLINK_ALONE,
                 b.MERGE_KEEP_SITE.format(mask="a***@x.kz"), b.MERGE_KEEP_TG.format(mask="a***@x.kz"), b.MERGE_DONE_TG.format(mask="a***@x.kz"),
                 b.MERGE_BOTH_DATA.format(mask="a***@x.kz"), b.MERGE_CLASH, b.MERGE_NOT_ALLOWED, "Да, объединить", "Нет, оставить как есть"):
        for to in ("kk", "en"):
            assert messages.tr_text(text, to) != text, (to, text)
    assert "{" not in messages.tr_text(b.MERGE_KEEP_TG.format(mask="a***@x.kz"), "en")
