"""The Bot API of Telegram: the few calls the bot needs. The token is in the URL of every call, so an error from the
network library (its text holds the URL) is never passed on or logged: only a short description is."""
import logging

import httpx

from app.core import messages
from app.core.config import settings

log = logging.getLogger("app.telegram")
API = "https://api.telegram.org"
TIMEOUT = 20.0


class TelegramError(Exception):
    """A short text without the token."""


class Blocked(TelegramError):
    """The person blocked the bot or deleted the chat (403): nothing more is sent there."""


def configured() -> bool:
    return bool(settings.telegram_token and settings.telegram_bot_username and settings.telegram_webhook_secret)


def _labelled(buttons: list[list[dict]]) -> list[list[dict]]:
    """The labels of the buttons in the language of the chat (core/lang.py): the code writes them in Russian."""
    return [[{**b, "text": messages.tr_text(b["text"])} for b in row] for row in buttons]


class TelegramClient:
    async def call(self, method: str, **params) -> dict | list | bool:
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT) as c:
                r = await c.post(f"{API}/bot{settings.telegram_token}/{method}", json=params)
        except httpx.HTTPError as e:
            raise TelegramError(f"{method}: {type(e).__name__}") from None
        if r.status_code == 403:
            raise Blocked(method)
        try:
            body = r.json()
        except ValueError:
            body = {}
        if r.status_code != 200 or not body.get("ok"):
            raise TelegramError(f"{method}: {r.status_code} {str(body.get('description', ''))[:100]}")
        return body["result"]

    async def send(self, chat_id: int, text: str, buttons: list[list[dict]] | None = None) -> int | None:
        """Buttons: rows of {"text", "callback_data"} or {"text", "url"}. Returns the id of the message."""
        params: dict = {"chat_id": chat_id, "text": messages.tr_text(text), "disable_web_page_preview": True}
        if buttons:
            params["reply_markup"] = {"inline_keyboard": _labelled(buttons)}
        return (await self.call("sendMessage", **params)).get("message_id")

    async def send_document(self, chat_id: int, name: str, data: bytes, caption: str = "") -> None:
        try:
            async with httpx.AsyncClient(timeout=60.0) as c:
                r = await c.post(f"{API}/bot{settings.telegram_token}/sendDocument", data={"chat_id": str(chat_id), "caption": messages.tr_text(caption)},
                                 files={"document": (name, data, "application/pdf")})
        except httpx.HTTPError as e:
            raise TelegramError(f"sendDocument: {type(e).__name__}") from None
        if r.status_code == 403:
            raise Blocked("sendDocument")
        if r.status_code != 200:
            raise TelegramError(f"sendDocument: {r.status_code}")

    async def edit(self, chat_id: int, message_id: int, text: str, buttons: list[list[dict]] | None = None) -> None:
        await self.call("editMessageText", chat_id=chat_id, message_id=message_id, text=messages.tr_text(text),
                        disable_web_page_preview=True, reply_markup={"inline_keyboard": _labelled(buttons or [])})

    async def answer(self, callback_id: str) -> None:
        await self.call("answerCallbackQuery", callback_query_id=callback_id)

    async def delete(self, chat_id: int, message_id: int) -> None:
        await self.call("deleteMessage", chat_id=chat_id, message_id=message_id)

    async def download(self, file_id: str, limit: int) -> bytes:
        """The file of a message. The Bot API serves files up to 20 MB; `limit` is ours."""
        info = await self.call("getFile", file_id=file_id)
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT) as c:
                r = await c.get(f"{API}/file/bot{settings.telegram_token}/{info['file_path']}")
        except httpx.HTTPError as e:
            raise TelegramError(f"download: {type(e).__name__}") from None
        if r.status_code != 200:
            raise TelegramError(f"download: {r.status_code}")
        if len(r.content) > limit:
            raise TelegramError("download: too large")
        return r.content


tg = TelegramClient()  # tests replace it
