"""The Telegram bot (services/telegram_bot.py): the buttons of the profile and the webhook Telegram calls."""
import hmac
import logging

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.core.errors import ApiError
from app.core.security import current_user
from app.models import User
from app.schemas import InModel, Ok
from app.services import account_merge
from app.services import telegram_bot as bot
from app.services.telegram_api import TelegramError, configured, tg

log = logging.getLogger("app.telegram")
router = APIRouter(tags=["telegram"])
MAX_UPDATE = 64 * 1024


class TelegramStatusOut(BaseModel):
    configured: bool  # the server has a bot; without it the profile shows nothing
    linked: bool
    linkedAt: str | None = None
    digestOn: bool = True  # the morning digest
    alertsOn: bool = True  # payments, the money running out, an income that ends
    weeklyOn: bool = True  # the weekly total


class TelegramTopicsIn(InModel):
    digestOn: bool | None = None
    alertsOn: bool | None = None
    weeklyOn: bool | None = None


class TelegramLinkOut(BaseModel):
    url: str  # https://t.me/<bot>?start=<one-time code>
    expiresAt: str


def _need_bot() -> None:
    if not configured():
        raise ApiError(404, "Telegram-бот не настроен")


@router.get("/me/telegram", response_model=TelegramStatusOut)
def telegram_status(u: User = Depends(current_user), db: Session = Depends(get_db)):
    link = bot.link_of(db, u) if configured() else None
    return _status(link)


def _status(link) -> TelegramStatusOut:
    if link is None:
        return TelegramStatusOut(configured=configured(), linked=False)
    return TelegramStatusOut(configured=True, linked=True, linkedAt=link.linked_at.isoformat(), digestOn=link.digest_on,
                             alertsOn=link.alerts_on, weeklyOn=link.weekly_on)


@router.patch("/me/telegram", response_model=TelegramStatusOut)
def telegram_topics(body: TelegramTopicsIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """The person's switches of what the bot may say on its own."""
    link = bot.link_of(db, u)
    if link is None:
        raise ApiError(404, "Telegram не подключён")
    for field, column in (("digestOn", "digest_on"), ("alertsOn", "alerts_on"), ("weeklyOn", "weekly_on")):
        if (value := getattr(body, field)) is not None:
            setattr(link, column, value)
    db.commit()
    return _status(link)


@router.post("/me/telegram/link", response_model=TelegramLinkOut)
def telegram_link(u: User = Depends(current_user), db: Session = Depends(get_db)):
    """«Привязать Telegram»: a one-time code (10 minutes) in the address that opens the bot. The person still confirms in the chat."""
    _need_bot()
    url, expires = bot.new_link(db, u)
    return TelegramLinkOut(url=url, expiresAt=expires.isoformat())


@router.delete("/me/telegram", response_model=Ok)
async def telegram_unlink(u: User = Depends(current_user), db: Session = Depends(get_db)):
    if account_merge.only_way_in_is_telegram(db, u):  # an account made in Telegram with no address: this is its only door
        raise ApiError(409, "Telegram — единственный способ войти в этот аккаунт. Сначала добавьте почту в профиле.")
    chat = bot.unlink(db, u)
    if chat is not None and configured():
        try:
            await tg.send(chat, "Telegram отвязан на сайте. Выписки в этом чате больше не принимаются.")
        except TelegramError:
            pass
    return Ok()


@router.post("/telegram/webhook", include_in_schema=False)
async def webhook(request: Request, db: Session = Depends(get_db)):
    """Updates from Telegram. Only a request with our secret in the header is read; whatever happens next, Telegram gets 200
    (an error is logged without the update: it holds names, sums and files), or it would send the same update again."""
    if not configured():
        raise ApiError(404, "Не найдено")
    if not hmac.compare_digest(request.headers.get("x-telegram-bot-api-secret-token", ""), settings.telegram_webhook_secret):
        raise ApiError(403, "Запрещено")
    body = await request.body()
    if len(body) > MAX_UPDATE:
        return JSONResponse({"ok": True})
    try:
        update = await request.json()
        await bot.handle_update(db, update)
    except Exception:  # noqa: BLE001
        db.rollback()
        log.exception("telegram: an update failed")
    return JSONResponse({"ok": True})
