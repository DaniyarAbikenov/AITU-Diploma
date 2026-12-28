"""What the bot says on its own: a morning digest and reminders, from the notification centre's facts.

- the digest (once a day, from DIGEST_HOUR in the person's time zone): how much can be spent, payments of the next days,
  the plan for the salary; the weekly total is added on the day the centre has it;
- reminders: a payment due soon or not found, the money running out before the payout, an income that ends. Each fact
  once (its id in `telegram_sent`); a fact the digest has told is not repeated.

At most MAX_PER_DAY messages a day, none between QUIET_FROM and DIGEST_HOUR, and only the topics the person switched on.
A person who blocked the bot is disconnected. Run by the loop in main.py, in the leader worker only."""
import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import delete, distinct, func, select

from app.core import lang
from app.core.config import DEFAULT_TZ
from app.core.db import SessionLocal
from app.core.lang import pick
from app.insights.snapshot import Snapshot
from app.models import TelegramLink, TelegramPending, TelegramSent, User
from app.services import account_merge, nudge_feed, payday_plan, telegram_bot
from app.services import notifications as centre
from app.services.assistant import day, money
from app.services.limit_sentence import limit_sentence
from app.services.telegram_api import Blocked, TelegramError, tg
from app.services.telegram_text import words

log = logging.getLogger("app.telegram")

DIGEST_HOUR = 9
QUIET_FROM = 22
MAX_PER_DAY = 2
KEEP_DAYS = 45
ALERT_KINDS = ("payment_due", "planned_due", "payment_late", "income_ends", "gap_ahead")
DIGEST_KINDS = ("payment_due", "planned_due", "payment_late", "gap_ahead")  # told in the digest, so not again
NO_NUMBER = ("Лимит пока не посчитан", "Лимит әлі есептелген жоқ", "The limit is not calculated yet")


@dataclass
class Message:
    keys: list[str]
    text: str
    buttons: list[list[dict]] | None = None


def _salary_line(db, u: User) -> str | None:
    """The plan for the latest payout, in one or two lines (the same plan as «План на зарплату» on the site)."""
    if not nudge_feed.enabled(db, u):
        return None
    out = payday_plan.out(payday_plan.build(Snapshot(db, u)))
    if out["status"] == "gap" and out.get("until"):
        until, short = day(datetime.fromisoformat(out["until"])), money(out["shortfall"])
        return pick(f"План на зарплату: до {until} не хватает {short}.", f"Жалақы жоспары: {until} дейін {short} жетпейді.",
                    f"Salary plan: by {until} you are short of {short}.")
    if out["status"] != "ready":
        return None
    until, free = day(datetime.fromisoformat(out["until"])), money(out["free"])
    line = pick(f"План на зарплату: свободно {free} до {until}.", f"Жалақы жоспары: {until} дейін {free} бос.",
                f"Salary plan: {free} is free until {until}.")
    heavy = [pick(f"«{h['name']}» {money(h['amount'])} к {day(datetime.fromisoformat(h['due']))}",
                  f"«{h['name']}» {money(h['amount'])}, {day(datetime.fromisoformat(h['due']))} дейін",
                  f"«{h['name']}» {money(h['amount'])} by {day(datetime.fromisoformat(h['due']))}")
             for h in out["heavy"][:3] if h["amount"] > 0]
    return line + (pick(" Отложить: ", " Бөліп қойыңыз: ", " Set aside: ") + ", ".join(heavy) + "." if heavy else "")


def digest(db, u: User, items: list[centre.Item]) -> tuple[str, list[str]] | None:
    """The digest text and the ids of the notifications it tells; None when there is nothing to say."""
    lines, keys = [], []
    limit = limit_sentence(db, u)
    if not limit.startswith(NO_NUMBER):  # a tuple: the sentence of any language
        lines.append(limit)
    told = [i for i in items if i.kind in DIGEST_KINDS]
    if told:
        lines.append("")
        lines += [f"• {words(i)}" for i in told if words(i)]
        keys += [i.id for i in told]
    if (salary := _salary_line(db, u)):
        lines += ["", salary]
    weekly = [i for i in items if i.kind == "weekly"]
    if weekly:
        lines += ["", words(weekly[0])]
        keys.append(weekly[0].id)
    n = telegram_bot.first_name(u.name)
    head = f"Привет, {n}! ☀️ Вот сводка на сегодня." if n else "Привет! ☀️ Вот сводка на сегодня."  # translated when sent (core/messages_bot.py)
    tail = ["", "Откроем Baiyz и посмотрим подробнее?"] if telegram_bot.open_button() else []
    return ("\n".join([head, "", *lines, *tail]), keys) if lines else None


def on_request(db, u: User) -> str:
    """`/today`: the digest now, whatever was sent before."""
    got = digest(db, u, centre.build(db, u))
    return got[0] if got else "Пока нечего показать. Добавьте счёт и остаток в Baiyz или пришлите выписку PDF прямо сюда."


def plan_for(db, link: TelegramLink, now: datetime) -> list[Message]:
    """The messages to send to this person now. Nothing is written."""
    u = db.get(User, link.user_id)
    if u is None or not u.is_active or u.role not in telegram_bot.BOT_ROLES:
        return []
    local = now.astimezone(ZoneInfo(u.timezone or DEFAULT_TZ))
    if not DIGEST_HOUR <= local.hour < QUIET_FROM:
        return []
    midnight = local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    today = db.scalar(select(func.count(distinct(TelegramSent.sent_at))).where(
        TelegramSent.user_id == u.id, TelegramSent.sent_at >= midnight)) or 0
    room = MAX_PER_DAY - today
    if room <= 0:
        return []
    sent = set(db.scalars(select(TelegramSent.key).where(TelegramSent.user_id == u.id)))
    items = centre.build(db, u, now)
    out: list[Message] = []
    digest_key = f"digest:{local.date().isoformat()}"
    if link.digest_on and digest_key not in sent:
        fresh = [i for i in items if i.id not in sent and (i.kind != "weekly" or link.weekly_on)]
        got = digest(db, u, fresh)
        if got:
            out.append(Message([digest_key, *got[1]], got[0], telegram_bot._open_row() or None))
            sent |= set(got[1])
    alerts = [i for i in items if i.id not in sent and (
        (i.kind in ALERT_KINDS and link.alerts_on) or (i.kind == "weekly" and link.weekly_on))]
    if alerts:
        text = "\n".join(f"• {words(i)}" for i in alerts if words(i))
        out.append(Message([i.id for i in alerts], text, telegram_bot._open_row() or None))
    return out[:room]


def _plan(user_id: int, now: datetime) -> tuple[int, str, list[Message]]:
    with SessionLocal() as db:
        link = db.scalar(select(TelegramLink).where(TelegramLink.user_id == user_id))
        if not link:
            return 0, lang.DEFAULT, []
        u = db.get(User, user_id)
        language = lang.normalize(u.language if u else None) or lang.DEFAULT
        lang.use(language)  # this thread builds the texts of the person in their language
        return link.chat_id, language, plan_for(db, link, now)


def _record(user_id: int, keys: list[str], now: datetime) -> None:
    with SessionLocal() as db:
        have = set(db.scalars(select(TelegramSent.key).where(TelegramSent.user_id == user_id, TelegramSent.key.in_(keys))))
        db.add_all(TelegramSent(user_id=user_id, key=k, sent_at=now) for k in keys if k not in have)
        db.commit()


def _unlink(user_id: int) -> None:
    with SessionLocal() as db:
        u = db.get(User, user_id)
        if u is None:
            return
        if account_merge.only_way_in_is_telegram(db, u):
            # the person blocked the bot but may still open the Mini App: the link is their way in, so it stays; only the messages stop
            link = telegram_bot.link_of(db, u)
            link.digest_on = link.alerts_on = link.weekly_on = False
            db.execute(delete(TelegramPending).where(TelegramPending.user_id == u.id))
            db.commit()
        else:
            telegram_bot.unlink(db, u)


def _prune(now: datetime) -> list[int]:
    with SessionLocal() as db:
        db.execute(delete(TelegramSent).where(TelegramSent.sent_at < now - timedelta(days=KEEP_DAYS)))
        db.commit()
        return list(db.scalars(select(TelegramLink.user_id)))


async def run_once(now: datetime | None = None) -> int:
    """Sends what is due to everybody who connected the bot. Returns the number of messages."""
    now = now or datetime.now(timezone.utc)
    count = 0
    for user_id in await asyncio.to_thread(_prune, now):
        try:
            chat, language, messages = await asyncio.to_thread(_plan, user_id, now)
            lang.use(language)  # the buttons are translated when they are sent (services/telegram_api.py)
            for m in messages:
                await tg.send(chat, m.text, m.buttons)
                await asyncio.to_thread(_record, user_id, m.keys, now)
                count += 1
        except Blocked:
            await asyncio.to_thread(_unlink, user_id)  # the person blocked the bot: nothing more is sent
        except TelegramError:
            log.warning("telegram: a message was not delivered")
        except Exception:  # noqa: BLE001 (one person's failure must not stop the others)
            log.exception("telegram: the digest of a person failed")
        await asyncio.sleep(0.05)  # far below the limits of the Bot API (about 30 messages a second)
    return count
