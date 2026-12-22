"""What the bot says on its own: the digest and the reminders, once, in the person's hours, only for the switched-on topics.
Today is 2026-10-20 (APP_AS_OF in conftest); 05:00 UTC is 10:00 in Almaty."""
import asyncio
import random
from datetime import datetime, timezone

from sqlalchemy import select

from app.core.db import SessionLocal
from app.models import TelegramLink
from app.services import telegram_push
from app.services.telegram_api import Blocked
from tests.conftest import API
from tests.test_telegram import FakeTelegram, connect, say, tgbot  # noqa: F401  (the fixture and the recorder)

MORNING = datetime(2026, 10, 20, 5, 0, tzinfo=timezone.utc)
NIGHT = datetime(2026, 10, 20, 18, 0, tzinfo=timezone.utc)  # 23:00 in Almaty


def _owed(client, h, name="Аренда", day=22):
    r = client.post(f"{API}/obligations", headers=h, json={"name": name, "kind": "rent", "amount": 50000, "dayOfMonth": day})
    assert r.status_code == 201, r.text


def _run(now):
    return asyncio.run(telegram_push.run_once(now))


def _to(fake, chat):
    return [t for c, t, _ in fake.sent if c == chat]


def test_the_digest_is_sent_once_and_names_the_payment(client, tgbot, new_user):
    chat = connect(client, tgbot, new_user)
    _owed(client, new_user)  # in 2 days
    before = len(_to(tgbot, chat))
    _run(MORNING)
    got = _to(tgbot, chat)[before:]
    assert len(got) == 1 and got[0].startswith("Сводка на сегодня") and "Через 2 дня платёж «Аренда»" in got[0]
    _run(MORNING)
    assert len(_to(tgbot, chat)) == before + 1  # not again: neither the digest nor the payment it told


def test_nothing_is_sent_at_night(client, tgbot, new_user):
    chat = connect(client, tgbot, new_user)
    _owed(client, new_user)
    before = len(_to(tgbot, chat))
    _run(NIGHT)
    assert len(_to(tgbot, chat)) == before


def test_topics_are_the_persons_switches(client, tgbot, new_user):
    chat = connect(client, tgbot, new_user)
    st = client.get(f"{API}/me/telegram", headers=new_user).json()
    assert (st["digestOn"], st["alertsOn"], st["weeklyOn"]) == (True, True, True)
    r = client.patch(f"{API}/me/telegram", headers=new_user, json={"digestOn": False})
    assert r.status_code == 200 and r.json()["digestOn"] is False and r.json()["alertsOn"] is True
    _owed(client, new_user)
    before = len(_to(tgbot, chat))
    _run(MORNING)
    got = _to(tgbot, chat)[before:]
    assert len(got) == 1 and not got[0].startswith("Сводка") and "платёж «Аренда»" in got[0]  # a reminder, not the digest
    client.patch(f"{API}/me/telegram", headers=new_user, json={"alertsOn": False})
    _owed(client, new_user, "Интернет", 21)
    n = len(_to(tgbot, chat))
    _run(MORNING)
    assert len(_to(tgbot, chat)) == n  # everything off


def test_switches_need_a_connected_chat(client, tgbot, new_user):
    assert client.patch(f"{API}/me/telegram", headers=new_user, json={"digestOn": False}).status_code == 404


def test_a_person_who_blocked_the_bot_is_disconnected(client, tgbot, new_user, monkeypatch):
    chat = connect(client, tgbot, new_user)
    _owed(client, new_user)

    async def blocked(c, text, buttons=None):
        if c == chat:
            raise Blocked("sendMessage")
        return 1

    monkeypatch.setattr(tgbot, "send", blocked)
    _run(MORNING)
    with SessionLocal() as db:
        assert db.scalars(select(TelegramLink).where(TelegramLink.chat_id == chat)).first() is None
    assert client.get(f"{API}/me/telegram", headers=new_user).json()["linked"] is False


def test_today_gives_the_digest_on_request(client, tgbot, new_user):
    chat = connect(client, tgbot, new_user)
    _owed(client, new_user)
    say(client, chat, "/today")
    assert "Через 2 дня платёж «Аренда»" in tgbot.sent[-1][1]
    say(client, random.randint(10**9, 10**10), "/today")
    assert "не подключён" in tgbot.sent[-1][1]
