"""The Telegram bot: connecting a chat with a one-time code, a statement sent to the bot, the answer «into which account»,
the result and the undo. Telegram itself is replaced by a recorder; the webhook is called like Telegram calls it."""
import random
import re

import pytest
from sqlalchemy import select

from app.core.config import settings
from app.core.db import SessionLocal
from app.models import TelegramCode, TelegramLink, TelegramPending
from tests.conftest import API

SECRET = "s" * 32
HOOK = {"X-Telegram-Bot-Api-Secret-Token": SECRET}


class FakeTelegram:
    def __init__(self):
        self.sent, self.deleted, self.files, self.log, self.documents = [], [], {}, [], []
        self.delete_fails = False

    async def send(self, chat, text, buttons=None):
        self.sent.append((chat, text, buttons))
        self.log.append((text, buttons))
        return len(self.sent)

    async def edit(self, chat, mid, text, buttons=None):
        self.log.append((text, buttons))

    async def send_document(self, chat, name, data, caption=""):
        self.documents.append((chat, name, data, caption))

    async def answer(self, callback_id):
        pass

    async def delete(self, chat, mid):
        if self.delete_fails:
            from app.services.telegram_api import TelegramError

            raise TelegramError("deleteMessage: 400 message can't be deleted")
        self.deleted.append((chat, mid))

    async def download(self, file_id, limit):
        return self.files[file_id]

    def last(self):
        """The last thing the person sees: (text, buttons) of the newest message or edit."""
        return self.log[-1]

    def data(self, label: str) -> str:
        """callback_data of the button whose text starts with `label`, in the newest message or edit."""
        _, buttons = self.last()
        for row in buttons or []:
            for b in row:
                if b["text"].startswith(label):
                    return b["callback_data"]
        raise AssertionError(f"no button {label!r} in {buttons}")


@pytest.fixture()
def tgbot(monkeypatch):
    from app.routers import telegram as router
    from app.services import telegram_bot, telegram_push

    fake = FakeTelegram()
    for target in (telegram_bot, telegram_push, router):
        monkeypatch.setattr(target, "tg", fake)
    monkeypatch.setattr(settings, "telegram_token", "123:test-token")
    monkeypatch.setattr(settings, "telegram_bot_username", "test_bot")
    monkeypatch.setattr(settings, "telegram_webhook_secret", SECRET)
    return fake


def hook(client, update, headers=HOOK):
    return client.post(f"{API}/telegram/webhook", json=update, headers=headers)


def say(client, chat, text, mid=1):
    return hook(client, {"message": {"message_id": mid, "chat": {"id": chat, "type": "private"}, "text": text}})


def tap(client, fake, chat, data):
    mid = len(fake.sent)
    return hook(client, {"callback_query": {"id": "1", "data": data, "message": {"message_id": mid, "chat": {"id": chat, "type": "private"}}}})


def send_pdf(client, fake, chat, pdf, mid=7):
    fake.files["f1"] = pdf
    return hook(client, {"message": {"message_id": mid, "chat": {"id": chat, "type": "private"},
                                     "document": {"file_id": "f1", "file_name": "statement.pdf", "mime_type": "application/pdf",
                                                  "file_size": len(pdf)}}})


def connect(client, tgbot, headers) -> int:
    chat = random.randint(10**9, 10**10)
    url = client.post(f"{API}/me/telegram/link", headers=headers).json()["url"]
    say(client, chat, "/start " + url.split("start=")[1])
    tap(client, tgbot, chat, tgbot.data("Да"))
    return chat


@pytest.fixture()
def pdf():
    from tests import kaspi_fixture as fx

    if not fx.font_available():
        pytest.skip("DejaVu font for the PDF fixture is not installed")
    return fx.build_pdf()


def operations(client, h):
    return client.get(f"{API}/transactions", headers=h).json()


def test_without_a_bot_the_profile_shows_nothing_and_the_webhook_is_closed(client, new_user, monkeypatch):
    monkeypatch.setattr(settings, "telegram_token", "")
    assert client.get(f"{API}/me/telegram", headers=new_user).json()["configured"] is False
    assert client.post(f"{API}/me/telegram/link", headers=new_user).status_code == 404
    assert hook(client, {}).status_code == 404


def test_the_webhook_needs_the_secret(client, tgbot):
    assert hook(client, {}, headers={}).status_code == 403
    assert hook(client, {}, headers={"X-Telegram-Bot-Api-Secret-Token": "x" * 32}).status_code == 403
    assert hook(client, {}).status_code == 200


def test_the_chat_is_connected_only_after_the_code_and_the_yes(client, tgbot, new_user):
    st = client.get(f"{API}/me/telegram", headers=new_user).json()
    assert (st["configured"], st["linked"], st["linkedAt"]) == (True, False, None)
    link = client.post(f"{API}/me/telegram/link", headers=new_user).json()
    assert re.fullmatch(r"https://t\.me/test_bot\?start=link_[A-Za-z0-9_-]{32}", link["url"])
    code = link["url"].split("start=")[1]
    assert len(code) <= 64  # the limit of Telegram
    with SessionLocal() as db:
        assert code.removeprefix("link_") not in {c.code_hash for c in db.scalars(select(TelegramCode))}  # only the hash is stored
    chat = random.randint(10**9, 10**10)
    say(client, chat, "/start " + code)
    assert "Подключить аккаунт" in tgbot.sent[-1][1] and "@" in tgbot.sent[-1][1]
    assert client.get(f"{API}/me/telegram", headers=new_user).json()["linked"] is False  # the code alone connects nothing
    tap(client, tgbot, chat, tgbot.data("Да"))
    assert client.get(f"{API}/me/telegram", headers=new_user).json()["linked"] is True
    say(client, chat, "/start " + code)  # the code works once
    assert "устарела" in tgbot.sent[-1][1]


def test_a_refused_or_foreign_confirmation_connects_nothing(client, tgbot, new_user):
    code = client.post(f"{API}/me/telegram/link", headers=new_user).json()["url"].split("start=")[1]
    chat = random.randint(10**9, 10**10)
    say(client, chat, "/start " + code)
    yes, no = tgbot.data("Да"), tgbot.data("Нет")
    tap(client, tgbot, chat + 1, yes)  # another chat cannot confirm the code that was opened in this one
    assert client.get(f"{API}/me/telegram", headers=new_user).json()["linked"] is False
    tap(client, tgbot, chat, no)
    assert client.get(f"{API}/me/telegram", headers=new_user).json()["linked"] is False
    say(client, chat, "/start link_nonsense")
    assert "устарела" in tgbot.sent[-1][1]


def test_an_expired_code_is_refused(client, tgbot, new_user):
    from datetime import datetime, timedelta, timezone

    code = client.post(f"{API}/me/telegram/link", headers=new_user).json()["url"].split("start=")[1]
    with SessionLocal() as db:
        for c in db.scalars(select(TelegramCode)):
            c.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
    say(client, random.randint(10**9, 10**10), "/start " + code)
    assert "устарела" in tgbot.sent[-1][1]


def test_a_statement_from_an_unconnected_chat_is_refused(client, tgbot, pdf):
    send_pdf(client, tgbot, random.randint(10**9, 10**10), pdf)
    assert "не подключён" in tgbot.sent[-1][1]


def test_the_statement_waits_for_the_answer_then_imports_and_can_be_undone(client, tgbot, new_user, pdf):
    chat = connect(client, tgbot, new_user)
    send_pdf(client, tgbot, chat, pdf)
    assert tgbot.deleted == []  # the file stays until the person has answered
    ask_mid = len(tgbot.sent)
    text, _ = tgbot.last()
    assert "операций: 6" in text and "Kaspi" in text
    assert operations(client, new_user) == []  # nothing is added before the tap
    with SessionLocal() as db:
        assert db.scalars(select(TelegramPending)).first() is not None
    tap(client, tgbot, chat, tgbot.data("Новый счёт"))
    assert len(operations(client, new_user)) == 6
    text, buttons = tgbot.last()
    assert "Добавлено операций: 6" in text
    assert sorted(tgbot.deleted) == sorted([(chat, 7), (chat, ask_mid)])  # the file and our question are gone from the chat
    assert len(tgbot.sent) == ask_mid + 1 and tgbot.sent[-1][1] == text  # the result is a new message
    assert "Баланс счёта после загрузки:" in text
    with SessionLocal() as db:
        assert db.scalars(select(TelegramPending).where(TelegramPending.chat_id == chat)).first() is None  # the file is gone
    tap(client, tgbot, chat, tgbot.data("Отменить загрузку"))
    assert operations(client, new_user) == []
    assert "Загрузка отменена" in tgbot.last()[0]


def test_a_known_account_is_only_a_default_and_still_asks(client, tgbot, new_user, pdf):
    chat = connect(client, tgbot, new_user)
    send_pdf(client, tgbot, chat, pdf)
    tap(client, tgbot, chat, tgbot.data("Новый счёт"))
    send_pdf(client, tgbot, chat, pdf)
    text, _ = tgbot.last()
    assert "Добавить в счёт" in text
    assert len(operations(client, new_user)) == 6  # the second statement asks again, nothing is added yet
    tap(client, tgbot, chat, tgbot.data("Да, в"))
    assert len(operations(client, new_user)) == 6  # the same statement adds nothing twice
    assert "Уже были загружены ранее: 6" in tgbot.last()[0]


def test_another_account_can_be_chosen(client, tgbot, new_user, pdf):
    r = client.post(f"{API}/accounts", headers=new_user, json={"bank": "Kaspi", "name": "Моя карта", "currency": "KZT",
                                                               "kind": "current", "balance": 1000, "balanceAsOf": "2026-10-19"})
    assert r.status_code == 201, r.text
    chat = connect(client, tgbot, new_user)
    send_pdf(client, tgbot, chat, pdf)
    tap(client, tgbot, chat, tgbot.data("Выбрать счёт"))
    tap(client, tgbot, chat, tgbot.data("Моя карта"))
    assert len(operations(client, new_user)) == 6
    assert "«Моя карта»" in tgbot.last()[0]


def test_cancel_and_timeout_delete_the_file(client, tgbot, new_user, pdf):
    from datetime import datetime, timedelta, timezone

    chat = connect(client, tgbot, new_user)
    send_pdf(client, tgbot, chat, pdf)
    tap(client, tgbot, chat, tgbot.data("Отмена"))
    with SessionLocal() as db:
        assert db.scalars(select(TelegramPending).where(TelegramPending.chat_id == chat)).first() is None
    assert operations(client, new_user) == []
    send_pdf(client, tgbot, chat, pdf)
    new = tgbot.data("Новый счёт")
    with SessionLocal() as db:
        for p in db.scalars(select(TelegramPending).where(TelegramPending.chat_id == chat)):
            p.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
    tap(client, tgbot, chat, new)
    assert "Время ответа вышло" in tgbot.last()[0]
    assert operations(client, new_user) == []


def test_a_statement_cannot_be_answered_from_another_chat(client, tgbot, new_user, pdf):
    chat = connect(client, tgbot, new_user)
    send_pdf(client, tgbot, chat, pdf)
    tap(client, tgbot, chat + 5, tgbot.data("Новый счёт"))
    assert operations(client, new_user) == []


def test_files_that_are_not_statements_are_refused(client, tgbot, new_user):
    chat = connect(client, tgbot, new_user)
    hook(client, {"message": {"message_id": 3, "chat": {"id": chat, "type": "private"},
                              "document": {"file_id": "x", "file_name": "photo.png", "mime_type": "image/png", "file_size": 10}}})
    assert "PDF" in tgbot.sent[-1][1]
    tgbot.files["bad"] = b"%PDF-not really"
    hook(client, {"message": {"message_id": 4, "chat": {"id": chat, "type": "private"},
                              "document": {"file_id": "bad", "file_name": "a.pdf", "mime_type": "application/pdf", "file_size": 15}}})
    assert operations(client, new_user) == []
    hook(client, {"message": {"message_id": 5, "chat": {"id": chat, "type": "private"},
                              "document": {"file_id": "big", "file_name": "a.pdf", "mime_type": "application/pdf",
                                           "file_size": 11 * 1024 * 1024}}})
    assert "10 МБ" in tgbot.sent[-1][1]


def test_limit_and_stop(client, tgbot, new_user):
    chat = connect(client, tgbot, new_user)
    say(client, chat, "/limit")
    assert tgbot.sent[-1][1]  # the assistant's sentence, or why there is no number yet
    say(client, chat, "/stop")
    assert client.get(f"{API}/me/telegram", headers=new_user).json()["linked"] is False
    say(client, chat, "/limit")
    assert "не подключён" in tgbot.sent[-1][1]


def test_unlinking_on_the_site_tells_the_chat_and_drops_waiting_files(client, tgbot, new_user, pdf):
    chat = connect(client, tgbot, new_user)
    send_pdf(client, tgbot, chat, pdf)
    assert client.delete(f"{API}/me/telegram", headers=new_user).status_code == 200
    assert "отвязан" in tgbot.sent[-1][1]
    with SessionLocal() as db:
        assert db.scalars(select(TelegramLink).where(TelegramLink.chat_id == chat)).first() is None
        assert db.scalars(select(TelegramPending).where(TelegramPending.chat_id == chat)).first() is None


def test_a_new_chat_replaces_the_old_one(client, tgbot, new_user):
    old = connect(client, tgbot, new_user)
    new = connect(client, tgbot, new_user)
    with SessionLocal() as db:
        links = list(db.scalars(select(TelegramLink).where(TelegramLink.chat_id.in_([old, new]))))
    assert [x.chat_id for x in links] == [new]


def test_export_holds_no_file_and_no_code_hash(client, tgbot, new_user, pdf):
    chat = connect(client, tgbot, new_user)
    send_pdf(client, tgbot, chat, pdf)
    client.post(f"{API}/me/telegram/link", headers=new_user)
    body = client.get(f"{API}/me/export", headers=new_user).json()["tables"]
    assert all("file" not in row for row in body["telegram_pending"])
    assert all("code_hash" not in row for row in body["telegram_codes"])
    assert body["telegram_links"][0]["chat_id"] == chat


def test_erasing_the_data_erases_the_link_and_the_waiting_file(client, tgbot, new_user, pdf):
    chat = connect(client, tgbot, new_user)
    send_pdf(client, tgbot, chat, pdf)
    assert client.delete(f"{API}/me", headers=new_user).status_code == 200
    with SessionLocal() as db:
        assert db.scalars(select(TelegramLink).where(TelegramLink.chat_id == chat)).first() is None
        assert db.scalars(select(TelegramPending).where(TelegramPending.chat_id == chat)).first() is None


def test_a_bare_start_explains_how_to_connect_and_a_connected_chat_gets_the_help(client, tgbot, new_user):
    chat = random.randint(10**9, 10**10)
    say(client, chat, "/start")
    assert "Привязать Telegram" in tgbot.sent[-1][1]
    chat = connect(client, tgbot, new_user)
    say(client, chat, "/start")
    assert "/limit" in tgbot.sent[-1][1] and "PDF" in tgbot.sent[-1][1]


def test_a_labelled_link_from_a_post_is_a_welcome_not_a_dead_code(client, tgbot, new_user, monkeypatch):
    monkeypatch.setattr(settings, "app_url", "https://baiyz.test")
    monkeypatch.setattr(settings, "telegram_miniapp_enabled", True)
    chat = random.randint(10**9, 10**10)
    say(client, chat, "/start TikTok")
    _, text, buttons = tgbot.sent[-1]
    assert "Я бот Baiyz" in text and "устарела" not in text
    assert "прямо здесь" in text and "Привязать Telegram" not in text  # the Mini App makes the account itself
    assert buttons[0][0]["web_app"]["url"].endswith("&src=tiktok")
    say(client, chat, "/start x" + "&evil=1")  # not a label: greeted all the same, nothing goes into the address
    assert "Я бот Baiyz" in tgbot.sent[-1][1] and "src=" not in tgbot.sent[-1][2][0][0]["web_app"]["url"]
    chat = connect(client, tgbot, new_user)
    say(client, chat, "/start tiktok")
    assert "/limit" in tgbot.sent[-1][1]


def test_a_message_that_cannot_be_deleted_does_not_break_the_import(client, tgbot, new_user, pdf):
    chat = connect(client, tgbot, new_user)
    send_pdf(client, tgbot, chat, pdf)
    tgbot.delete_fails = True  # older than 48 hours, or already deleted by the person
    tap(client, tgbot, chat, tgbot.data("Новый счёт"))
    assert len(operations(client, new_user)) == 6
    assert "Добавлено операций: 6" in tgbot.last()[0]


def test_cancel_cleans_the_chat(client, tgbot, new_user, pdf):
    chat = connect(client, tgbot, new_user)
    send_pdf(client, tgbot, chat, pdf)
    ask_mid = len(tgbot.sent)
    tap(client, tgbot, chat, tgbot.data("Отмена"))
    assert sorted(tgbot.deleted) == sorted([(chat, 7), (chat, ask_mid)])
    assert "Отменено" in tgbot.last()[0]


def test_a_button_that_fails_tells_the_person_and_answers_the_tap(client, tgbot, new_user, pdf, monkeypatch):
    from app.services import imports

    answered = []

    async def answer(callback_id):
        answered.append(callback_id)

    monkeypatch.setattr(tgbot, "answer", answer)
    chat = connect(client, tgbot, new_user)
    send_pdf(client, tgbot, chat, pdf)

    def boom(*a, **k):
        raise ValueError("boom")

    monkeypatch.setattr(imports, "import_statement", boom)
    r = tap(client, tgbot, chat, tgbot.data("Новый счёт"))
    assert r.status_code == 200 and answered  # the tap is answered first (the spinner stops)
    assert "Не получилось" in tgbot.last()[0]  # and the person is not left with a silent button
    with SessionLocal() as db:
        assert db.scalars(select(TelegramPending).where(TelegramPending.chat_id == chat)).first() is not None  # they can retry


def test_the_bot_greets_by_name_and_offers_actions(client, tgbot, new_user, monkeypatch):
    monkeypatch.setattr(settings, "app_url", "https://navigator.test")
    chat = random.randint(10**9, 10**10)
    hook(client, {"message": {"message_id": 1, "chat": {"id": chat, "type": "private"}, "from": {"first_name": "Данияр"}, "text": "/start"}})
    text, buttons = tgbot.sent[-1][1], tgbot.sent[-1][2]
    assert text.startswith("Привет, Данияр!") and "Привязать Telegram" in text
    assert buttons[0][0]["text"] == "Открыть Baiyz" and buttons[0][0]["url"] == "https://navigator.test"
    chat = connect(client, tgbot, new_user)
    say(client, chat, "привет")
    assert "Привет" in tgbot.sent[-1][1] and tgbot.data("Сводка") == "cm:today"
    say(client, chat, "что-то непонятное")
    assert "PDF-выписки" in tgbot.sent[-1][1]
    tap(client, tgbot, chat, "cm:limit")
    assert tgbot.sent[-1][1]  # the limit sentence, as /limit
    tap(client, tgbot, chat, "cm:report")
    assert "Отчёт для банка" in tgbot.sent[-1][1]
