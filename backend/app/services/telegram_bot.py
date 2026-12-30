"""The Telegram bot: a door to the statement import, not a second application. It connects a chat to an account with a
one-time code, takes a statement sent with «Поделиться», asks into which account it goes, imports it through the same
service the site uses and tells the result. It never decides the account alone: every statement waits for a tap.

Messages and buttons are plain text and callback data (at most 64 bytes): `lk:y|n:<code id>` (connect), `lm:y|n:<code id>` (merge with the account the chat already has), `ok|ot|nw|no:<id>`
and `ac:<id>:<account id>` (the answer for a waiting statement), `un:<batch id>` (undo). The bot shows no operations and
no account numbers: only sums and totals."""
import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core import came_from, lang
from app.core.config import settings
from app.core.errors import ApiError
from app.core.ratelimit import hit
from app.models import Account, ImportBatch, TelegramCode, TelegramLink, TelegramPending, User
from app.parsers import sandbox
from app.services import account_edit, account_merge, accounts, imports, statements
from app.services import telegram_webapp as webapp
from app.services.limit_sentence import limit_sentence
from app.services.telegram_api import Blocked, TelegramError, tg

log = logging.getLogger("app.telegram")

CODE_TTL = timedelta(minutes=10)
PENDING_TTL = timedelta(minutes=30)
MAX_FILE = 10 * 1024 * 1024  # as on the site
MAX_PENDING = 5
BOT_ROLES = ("user", "admin")  # an observer has no data of their own, an operator only reads

HELP = ("Вот что я умею:\n"
        "📄 пришлите выписку PDF (в приложении банка: «Поделиться» → этот бот), и я добавлю её в ваш счёт после вашего подтверждения;\n"
        "💰 /limit — сколько можно тратить сегодня;\n"
        "☀️ /today — сводка: лимит, платежи, план на зарплату;\n"
        "🧾 /report — отчёт для банка (PDF);\n"
        "🔌 /stop — отвязать Telegram.\n\n"
        "Или просто нажмите кнопку ниже.")
NOT_LINKED = ("Этот чат пока не подключён к аккаунту, поэтому ничего показать не могу. Откройте Baiyz → Профиль → "
              "«Привязать Telegram»: это минута, и я сразу начну работать.")
WELCOME_NEW = ("{hello} Я бот Baiyz. Помогаю понять, сколько можно тратить сегодня, напоминаю о платежах и принимаю "
               "выписки прямо из банка, без копирования в приложение.\n\n"
               "{begin}")
BEGIN_HERE = "Чтобы начать, нажмите «Открыть Baiyz»: аккаунт создаётся прямо здесь. Если он уже есть на сайте, войдите в него там же."
BEGIN_ON_SITE = "Чтобы начать, подключите аккаунт: Baiyz → Профиль → «Привязать Telegram». Это минута."
# `/start <payload>` carries two different things: the one-time code of «Привязать Telegram» and the label of a link in a
# post. The prefix tells them apart, so a label is never read as a dead code. Telegram allows 64 of A-Z a-z 0-9 _ -
LINK_PREFIX = "link_"
GREETINGS = ("привет", "здравствуй", "добрый", "доброе", "хай", "hi", "hello", "салам", "сәлем", "здорово", "/hi")
NO_UNLINK_ALONE = ("Этот аккаунт создан в Telegram, и другого входа в него нет. Если отвязать Telegram, попасть в аккаунт и в его данные будет нельзя.\n"
                   "Сначала добавьте почту: Baiyz → Профиль → «Добавить почту». После этого Telegram можно отвязать.")
EXPIRED = "Время ответа вышло, выписка удалена. Пришлите её ещё раз."


MERGE_INTRO = "Этот Telegram уже открывал Baiyz, и в нём создан отдельный аккаунт."
MERGE_KEEP_SITE = ("В нём пока нет данных. Останется аккаунт {mask}, а пустой аккаунт из Telegram будет удалён. "
                   "Потом входить можно будет и с сайта, и из Telegram.")
MERGE_ASK = "Объединить аккаунты?"
MERGE_DONE = "Готово, аккаунты объединены. Выписки из этого чата попадут в общий аккаунт."
MERGE_DONE_SITE = "Откройте Baiyz снова: в Telegram или на сайте вы увидите один и тот же аккаунт."
MERGE_BOTH_DATA = ("Этот Telegram уже открывал Baiyz, и в нём есть отдельный аккаунт с данными. В аккаунте {mask} данные тоже есть.\n"
                   "Два аккаунта с данными пока нельзя объединить: так мы не потеряем и не задвоим операции.\n"
                   "Ничего не изменилось, оба аккаунта целы.")
MERGE_ADD_EMAIL = ("Этот Telegram уже открывал Baiyz, и ваши данные лежат в аккаунте из Telegram.\n"
                   "Чтобы входить в него и с сайта, добавьте свою почту: Baiyz в Telegram → Профиль → «Добавить почту». На неё придёт код.\n"
                   "Ничего не изменилось, оба аккаунта целы.")
MERGE_OTHER = ("К этому Telegram уже подключён другой аккаунт с данными.\n"
               "Чтобы сменить аккаунт, сначала отвяжите Telegram командой /stop.\n"
               "Ничего не изменилось, оба аккаунта целы.")
LINK_WARN = "Соглашайтесь, только если вы сами нажали «Привязать Telegram» на сайте: владелец этого аккаунта увидит всё, что вы сюда пришлёте."
MERGE_NOT_ALLOWED = "Эти аккаунты нельзя объединить. Ничего не изменилось."


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _hash(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


def first_name(name: str | None) -> str:
    """The first word of a name for a greeting; nothing for the placeholder the Mini App gives to a nameless person."""
    word = (name or "").strip().split(" ")[0]
    return "" if word in ("", "Пользователь") else word


def open_button(source: str | None = None) -> dict | None:
    """«Открыть Baiyz»: inside Telegram when the Mini App is on, a plain link otherwise; none without an https address.
    `source`: the label of the link that opened the bot goes on to the sign-up (core/came_from.py)."""
    url = settings.app_url
    if not url.startswith("https://"):
        return None
    if settings.telegram_miniapp_enabled:
        return {"text": "Открыть Baiyz", "web_app": {"url": f"{url}/tg?lang={lang.current()}{f'&src={source}' if source else ''}"}}  # the page speaks the chat's language
    query = "&".join(([f"lang={lang.current()}"] if lang.current() != lang.DEFAULT else []) + ([f"src={source}"] if source else []))
    return {"text": "Открыть Baiyz", "url": f"{url}/?{query}" if query else url}


def _open_row(source: str | None = None) -> list[list[dict]]:
    b = open_button(source)
    return [[b]] if b else []


def _menu() -> list[list[dict]]:
    """The quick actions of a connected chat: the same as the commands, one tap."""
    return [[{"text": "Сколько можно тратить?", "callback_data": "cm:limit"}, {"text": "Сводка", "callback_data": "cm:today"}],
            [{"text": "Отчёт для банка", "callback_data": "cm:report"}], *_open_row()]


def _hello(name: str | None) -> str:
    n = first_name(name)
    return f"Привет, {n}! 👋" if n else "Привет! 👋"


def _welcome(who: str | None) -> str:
    """The first words to a person without an account: where the Mini App is on, they start right here."""
    here = settings.telegram_miniapp_enabled and open_button() is not None
    return WELCOME_NEW.format(hello=_hello(who), begin=BEGIN_HERE if here else BEGIN_ON_SITE)


def _mask(email: str) -> str:
    name, _, domain = email.partition("@")
    return f"{name[:1]}***@{domain}"


# ---- the site's side: the code, the status, the unlink

def new_link(db: Session, u: User) -> tuple[str, datetime]:
    """A code for «Привязать Telegram»: returns the address that opens the bot with it. The code lives 10 minutes and works
    once; older codes of the person are void."""
    hit(db, [(10, ("tgcode", str(u.id)))])
    db.execute(delete(TelegramCode).where(TelegramCode.user_id == u.id))
    code = secrets.token_urlsafe(24)  # 192 bits: no guessing
    expires = _now() + CODE_TTL
    db.add(TelegramCode(user_id=u.id, code_hash=_hash(code), expires_at=expires))
    db.commit()
    return f"https://t.me/{settings.telegram_bot_username}?start={LINK_PREFIX}{code}", expires


def link_of(db: Session, u: User) -> TelegramLink | None:
    return db.scalar(select(TelegramLink).where(TelegramLink.user_id == u.id))


def unlink(db: Session, u: User) -> int | None:
    """Disconnects the chat and drops everything waiting in it. Returns the chat so the caller can say goodbye there."""
    link = link_of(db, u)
    db.execute(delete(TelegramPending).where(TelegramPending.user_id == u.id))
    db.execute(delete(TelegramCode).where(TelegramCode.user_id == u.id))
    chat = link.chat_id if link else None
    if link:
        db.delete(link)
    db.commit()
    return chat


# ---- updates

def prune(db: Session) -> None:
    now = _now()
    db.execute(delete(TelegramPending).where(TelegramPending.expires_at < now))
    db.execute(delete(TelegramCode).where(TelegramCode.expires_at < now))
    db.commit()


def chat_language(db: Session, update: dict) -> str:
    """The language of a chat: the one the person chose on the site (users.language) when the chat is connected, otherwise
    the language of their Telegram app (`language_code`), otherwise Russian."""
    obj = update.get("callback_query") or update.get("message") or {}
    chat = ((obj.get("message") or obj).get("chat") or {}).get("id")
    u = _user_of(db, chat) if chat is not None else None
    if u is not None and lang.normalize(u.language):
        return lang.normalize(u.language) or lang.DEFAULT
    return lang.normalize((obj.get("from") or {}).get("language_code")) or lang.DEFAULT


async def handle_update(db: Session, update: dict) -> None:
    lang.use(chat_language(db, update))  # every text and button of this update is sent in it (services/telegram_api.py)
    prune(db)
    if cb := update.get("callback_query"):
        await _callback(db, cb)
        return
    msg = update.get("message") or {}
    chat = (msg.get("chat") or {}).get("id")
    if chat is None or msg["chat"].get("type") != "private":
        return
    try:
        hit(db, [(120, ("tgchat", str(chat)))])
    except ApiError:
        return  # a flood from one chat: no answer, nothing is done
    try:
        text = (msg.get("text") or "").strip()
        who = (msg.get("from") or {}).get("first_name")
        if text.startswith("/"):
            await _command(db, chat, text, who)
        elif msg.get("document"):
            await _document(db, chat, msg)
        else:
            await _chat(db, chat, text, who)
    except Blocked:
        db.execute(delete(TelegramPending).where(TelegramPending.chat_id == chat))
        db.commit()


def _user_of(db: Session, chat: int) -> User | None:
    link = db.scalar(select(TelegramLink).where(TelegramLink.chat_id == chat))
    u = db.get(User, link.user_id) if link else None
    return u if u is not None and u.is_active and u.role in BOT_ROLES else None


async def _chat(db: Session, chat: int, text: str, who: str | None) -> None:
    """Free text: a greeting gets a greeting, anything else gets the list of what the bot can do."""
    u = _user_of(db, chat)
    if u is None:
        await tg.send(chat, _welcome(who), _open_row() or None)
        return
    name = u.name or who
    if text.lower().startswith(GREETINGS):
        await tg.send(chat, f"{_hello(name)} Рад вас видеть 🙂 Что сделаем: посмотрим лимит на сегодня или добавим выписку?", _menu())
    else:
        await tg.send(chat, "Я не умею вести беседу, зато умею быстро отвечать на главное. Выберите, что показать, "
                      "или пришлите выписку PDF.", _menu())


async def _command(db: Session, chat: int, text: str, who: str | None = None) -> None:
    cmd, _, arg = text.partition(" ")
    cmd = cmd.split("@")[0].lower()
    if cmd == "/start" and arg.strip().startswith(LINK_PREFIX):
        await _start_with_code(db, chat, arg.strip().removeprefix(LINK_PREFIX))
    elif cmd == "/stop":
        u = _user_of(db, chat)
        if u is not None and account_merge.only_way_in_is_telegram(db, u):
            await tg.send(chat, NO_UNLINK_ALONE, _open_row() or None)
            return
        if u is not None:
            unlink(db, u)
        await tg.send(chat, "Telegram отвязан, выписки в этом чате больше не принимаются. Данные в Baiyz остались. "
                      "Захотите вернуться: Профиль → «Привязать Telegram». Хорошего дня 🙂", _open_row() or None)
    elif cmd == "/today":
        from app.services import telegram_push  # here: telegram_push uses this module

        u = _user_of(db, chat)
        await tg.send(chat, telegram_push.on_request(db, u) if u else NOT_LINKED, (_open_row() or None))
    elif cmd == "/report":
        u = _user_of(db, chat)
        if u is None:
            await tg.send(chat, NOT_LINKED, _open_row() or None)
        else:
            await tg.send(chat, REPORT_ASK, _report_buttons(ALL_SECTIONS))
    elif cmd == "/limit":
        u = _user_of(db, chat)
        await tg.send(chat, _limit_text(db, u) if u else NOT_LINKED, (_open_row() or None))
    else:  # /start, /help and anything unknown
        u = _user_of(db, chat)
        if u is None:
            await tg.send(chat, _welcome(who), _open_row(came_from.clean(arg) if cmd == "/start" else None) or None)
        else:
            lead = "С возвращением" + (f", {first_name(u.name or who)}" if first_name(u.name or who) else "") + "! "
            await tg.send(chat, lead + HELP, _menu())


async def _start_with_code(db: Session, chat: int, code: str) -> None:
    row = db.scalar(select(TelegramCode).where(TelegramCode.code_hash == _hash(code)))
    if row is None or _aware(row.expires_at) < _now():
        await tg.send(chat, "Ссылка устарела или уже использована. На сайте нажмите «Привязать Telegram» ещё раз.")
        return
    u = db.get(User, row.user_id)
    if u is None or not u.is_active or u.role not in BOT_ROLES:
        await tg.send(chat, "Этот аккаунт нельзя подключить.")
        return
    row.chat_id = chat
    db.commit()
    await tg.send(chat, f"Подключить аккаунт {_mask(u.email)} к этому чату? Выписки из чата будут попадать в него.\n{LINK_WARN}",
                  [[{"text": "Да, подключить", "callback_data": f"lk:y:{row.id}"},
                    {"text": "Нет", "callback_data": f"lk:n:{row.id}"}]])


async def _callback(db: Session, cb: dict) -> None:
    msg = cb.get("message") or {}
    chat, mid = (msg.get("chat") or {}).get("id"), msg.get("message_id")
    if chat is None or mid is None:
        return
    try:
        await tg.answer(cb["id"])
    except TelegramError:
        pass
    parts = str(cb.get("data", "")).split(":")
    try:  # only the number of the callback is parsed here: a ValueError from the work below must not be taken for a foreign button
        nums = [int(x) for x in (parts[2:] if parts[0] in ("lk", "lm") else parts[1:])] if parts[0] not in ("rp", "cm") else []
    except ValueError:
        return  # callback_data that is not ours
    try:
        if parts[0] == "lk" and len(parts) == 3:
            await _link_answer(db, chat, mid, parts[1], nums[0])
        elif parts[0] == "lm" and len(parts) == 3:
            await _merge_answer(db, chat, mid, parts[1], nums[0])
        elif parts[0] in ("ok", "ot", "nw", "no") and len(parts) == 2:
            await _pending_answer(db, chat, mid, parts[0], nums[0], None)
        elif parts[0] == "ac" and len(parts) == 3:
            await _pending_answer(db, chat, mid, "ac", nums[0], nums[1])
        elif parts[0] == "rp" and len(parts) >= 2:
            await _report_answer(db, chat, mid, parts[1:])
        elif parts[0] == "cm" and len(parts) == 2:
            await _quick(db, chat, parts[1])
        elif parts[0] == "un" and len(parts) == 2:
            await _undo(db, chat, mid, nums[0])
    except Blocked:
        db.execute(delete(TelegramPending).where(TelegramPending.chat_id == chat))
        db.commit()
    except Exception:  # noqa: BLE001 (a button must never go silent: the person is told, the update is logged without its content)
        db.rollback()
        log.exception("telegram: a button failed")
        try:
            await tg.send(chat, "Не получилось выполнить действие. Нажмите кнопку ещё раз или отправьте выписку заново.")
        except TelegramError:
            pass


async def _quick(db: Session, chat: int, what: str) -> None:
    """A button of the menu: the same as the command of that name."""
    u = _user_of(db, chat)
    if u is None:
        await tg.send(chat, NOT_LINKED, _open_row() or None)
    elif what == "limit":
        await tg.send(chat, _limit_text(db, u), _open_row() or None)
    elif what == "today":
        from app.services import telegram_push  # here: telegram_push uses this module

        await tg.send(chat, telegram_push.on_request(db, u), _open_row() or None)
    elif what == "report":
        await tg.send(chat, REPORT_ASK, _report_buttons(ALL_SECTIONS))


async def _link_answer(db: Session, chat: int, mid: int, answer: str, code_id: int) -> None:
    row = db.get(TelegramCode, code_id)
    if row is None or row.chat_id != chat or _aware(row.expires_at) < _now():
        await tg.edit(chat, mid, "Ссылка устарела. На сайте нажмите «Привязать Telegram» ещё раз.")
        return
    if answer != "y":
        db.delete(row)
        db.commit()
        await tg.edit(chat, mid, "Хорошо, ничего не подключено.")
        return
    old = db.scalar(select(TelegramLink).where(TelegramLink.user_id == row.user_id))
    other = db.scalar(select(TelegramLink).where(TelegramLink.chat_id == chat))
    if other is not None and other.user_id != row.user_id:
        # this chat already opens another account: it is never cut off from it quietly, whatever the other way in is
        await _offer_merge(db, chat, mid, row, other)
        return
    for stale in {id(x): x for x in (old, other) if x is not None}.values():
        db.execute(delete(TelegramPending).where(TelegramPending.user_id == stale.user_id))
        db.delete(stale)  # a person has one chat and a chat one person: the new link replaces the old
    db.flush()
    db.add(TelegramLink(user_id=row.user_id, chat_id=chat))
    db.execute(delete(TelegramCode).where(TelegramCode.user_id == row.user_id))
    db.commit()
    if old is not None and old.chat_id != chat:
        try:
            await tg.send(old.chat_id, "Аккаунт подключён к другому чату, здесь он отвязан.")
        except TelegramError:
            pass
    await tg.edit(chat, mid, "Отлично, аккаунт подключён! 🎉 Теперь я на связи.\n\n"
                   "Для начала пришлите выписку из банка или нажмите «Сколько можно тратить?».\n\n" + HELP, _menu())


def _refusal(e: account_merge.MergeRefused, site: User | None, tgu: User | None) -> str:
    if e.reason == "both_have_data":
        return MERGE_BOTH_DATA.format(mask=_mask(site.email))
    if e.reason == "chat_has_data":
        return MERGE_ADD_EMAIL if webapp.has_placeholder(tgu.email) else MERGE_OTHER
    return MERGE_NOT_ALLOWED


async def _offer_merge(db: Session, chat: int, mid: int, row: TelegramCode, other: TelegramLink) -> None:
    """The chat has its own account (made in the Mini App). When it is empty, the person is asked to join it to the site
    account; when it holds data, nothing is changed and the person is told what to do (services/account_merge.check)."""
    site, tgu = db.get(User, row.user_id), db.get(User, other.user_id)
    try:
        if site is None or tgu is None:
            raise account_merge.MergeRefused("not_allowed")
        account_merge.check(db, site, tgu)
    except account_merge.MergeRefused as e:
        db.delete(row)
        db.commit()
        await tg.edit(chat, mid, _refusal(e, site, tgu), _open_row() or None)
        return
    lines = [MERGE_INTRO, MERGE_KEEP_SITE.format(mask=_mask(site.email)), LINK_WARN, MERGE_ASK]
    await tg.edit(chat, mid, "\n".join(lines), [[{"text": "Да, объединить", "callback_data": f"lm:y:{row.id}"},
                                                {"text": "Нет, оставить как есть", "callback_data": f"lm:n:{row.id}"}]])


async def _merge_answer(db: Session, chat: int, mid: int, answer: str, code_id: int) -> None:
    row = db.get(TelegramCode, code_id)
    if row is None or row.chat_id != chat or _aware(row.expires_at) < _now():
        await tg.edit(chat, mid, "Ссылка устарела. На сайте нажмите «Привязать Telegram» ещё раз.")
        return
    if answer != "y":
        db.delete(row)
        db.commit()
        await tg.edit(chat, mid, "Хорошо, ничего не изменилось.")
        return
    other = db.scalar(select(TelegramLink).where(TelegramLink.chat_id == chat))
    site = db.get(User, row.user_id)
    tgu = db.get(User, other.user_id) if other is not None else None
    if other is None or site is None or tgu is None or other.user_id == row.user_id:
        db.delete(row)
        db.commit()
        await tg.edit(chat, mid, "Ссылка устарела. На сайте нажмите «Привязать Telegram» ещё раз.")
        return
    try:
        old_chat = account_merge.merge(db, site, tgu, chat)
    except account_merge.MergeRefused as e:
        db.rollback()
        db.execute(delete(TelegramCode).where(TelegramCode.id == code_id))
        db.commit()
        await tg.edit(chat, mid, _refusal(e, site, tgu), _open_row() or None)
        return
    db.execute(delete(TelegramCode).where(TelegramCode.user_id == site.id))
    db.commit()
    if old_chat is not None:
        try:
            await tg.send(old_chat, "Аккаунт подключён к другому чату, здесь он отвязан.")
        except TelegramError:
            pass
    await tg.edit(chat, mid, MERGE_DONE + "\n" + MERGE_DONE_SITE, _menu())


# ---- a statement

async def _document(db: Session, chat: int, msg: dict) -> None:
    u = _user_of(db, chat)
    if u is None:
        await tg.send(chat, NOT_LINKED)
        return
    doc = msg["document"]
    if not (doc.get("mime_type") == "application/pdf" or str(doc.get("file_name", "")).lower().endswith(".pdf")):
        await tg.send(chat, "Нужна выписка в PDF. Другие файлы я не читаю.")
        return
    if (doc.get("file_size") or 0) > MAX_FILE:
        await tg.send(chat, "Файл больше 10 МБ. Загрузите выписку по частям (например, по месяцам) или на сайте.")
        return
    if db.scalar(select(TelegramPending.id).where(TelegramPending.user_id == u.id).offset(MAX_PENDING - 1)) is not None:
        await tg.send(chat, "Сначала ответьте на предыдущие выписки (или отмените их): ждут уже " + str(MAX_PENDING) + ".")
        return
    try:
        hit(db, [(40, ("upload", str(u.id)))])  # the same limit as the site: parsing costs a process
    except ApiError:
        await tg.send(chat, "Слишком много выписок за короткое время. Повторите через несколько минут.")
        return
    try:
        data = await tg.download(doc["file_id"], MAX_FILE)
    except TelegramError:
        await tg.send(chat, "Не удалось получить файл от Telegram. Отправьте его ещё раз.")
        return
    parsed = await _parse(chat, data)
    if parsed is None:
        return
    if parsed.contracts:
        await tg.send(chat, "Это справка о задолженности, а не выписка. Загрузите её на сайте: там можно сверить остатки.")
        return
    acc, how = imports.match_account(db, u, parsed)
    row = TelegramPending(user_id=u.id, chat_id=chat, file=data, suggested_account_id=acc.id if acc else None,
                          file_message_id=msg.get("message_id"), expires_at=_now() + PENDING_TTL)
    db.add(row)
    db.commit()
    dates = [r.booked_on for r in parsed.rows]
    period = f", {min(dates):%d.%m}–{max(dates):%d.%m.%Y}" if dates else ""
    what = f"{parsed.bank} {parsed.account_mask or parsed.account_name or ''}".strip()
    head = f"{what}{period}, операций: {len(parsed.rows)}.\n"
    pid = row.id
    cancel = {"text": "Отмена", "callback_data": f"no:{pid}"}
    if acc is not None:
        note = {"name": "\n⚠ Нашёл по названию, номер карты не совпал или не указан: проверьте.",
                "saved": "\nВы привязывали эту карту раньше."}.get(how, "")
        buttons = [[{"text": f"Да, в «{acc.name}»"[:60], "callback_data": f"ok:{pid}"}],
                   [{"text": "Другой счёт", "callback_data": f"ot:{pid}"}, {"text": "Новый счёт", "callback_data": f"nw:{pid}"}], [cancel]]
        row.ask_message_id = await tg.send(chat, head + f"Добавить в счёт «{acc.name}»?{note}", buttons)
    else:
        first = [{"text": "Выбрать счёт", "callback_data": f"ot:{pid}"}] if account_edit.accounts_of(db, u) else []
        row.ask_message_id = await tg.send(chat, head + "Такого счёта у вас ещё нет. Куда добавить?",
                                           [[*first, {"text": "Новый счёт", "callback_data": f"nw:{pid}"}], [cancel]])
    db.commit()


async def _parse(chat: int, data: bytes):
    """The statement, or None after telling the person why not (the texts of the site, shortened)."""
    try:
        return await sandbox.parse(data, "")
    except sandbox.Busy:
        await tg.send(chat, "Сейчас разбираются другие выписки. Нажмите кнопку ещё раз или отправьте файл через минуту.")
    except sandbox.ParseTimeout:
        await tg.send(chat, "Разбор занял слишком долго и был остановлен. Загрузите выписку по частям (например, по месяцам).")
    except LookupError as e:
        await tg.send(chat, str(e))
    except NotImplementedError:
        await tg.send(chat, "Разбор выписок этого банка ещё не реализован.")
    except ValueError as e:
        await tg.send(chat, f"Не удалось прочитать выписку: {e}")
    return None


async def _pending_answer(db: Session, chat: int, mid: int, action: str, pid: int, account_id: int | None) -> None:
    u = _user_of(db, chat)
    row = db.get(TelegramPending, pid)
    if u is None or row is None or row.chat_id != chat or row.user_id != u.id or _aware(row.expires_at) < _now():
        await tg.edit(chat, mid, EXPIRED)
        return
    own = {a.id: a for a in account_edit.accounts_of(db, u)}
    if action == "no":
        file_mid = row.file_message_id
        db.delete(row)
        db.commit()
        await _forget(chat, file_mid, mid)
        await tg.send(chat, "Отменено, выписка удалена.")
        return
    if action == "ot":
        if not own:
            await tg.edit(chat, mid, "Счетов пока нет.", [[{"text": "Новый счёт", "callback_data": f"nw:{pid}"}]])
            return
        rows = [[{"text": f"{a.name}"[:50], "callback_data": f"ac:{pid}:{a.id}"}] for a in list(own.values())[:10]]
        rows.append([{"text": "Новый счёт", "callback_data": f"nw:{pid}"}, {"text": "Отмена", "callback_data": f"no:{pid}"}])
        await tg.edit(chat, mid, "В какой счёт добавить выписку?", rows)
        return
    if action == "ok":
        if row.suggested_account_id not in own:
            await tg.edit(chat, mid, "Счёт не найден. Выберите другой или создайте новый.",
                          [[{"text": "Выбрать счёт", "callback_data": f"ot:{pid}"}, {"text": "Новый счёт", "callback_data": f"nw:{pid}"}]])
            return
        target = str(row.suggested_account_id)
    elif action == "ac":
        if account_id not in own:
            await tg.edit(chat, mid, "Счёт не найден.")
            return
        target = str(account_id)
    else:  # nw: like the site, "new" when a card was suggested, "auto" when not (the next statement of it finds this account)
        target = "new" if row.suggested_account_id else "auto"
    await _import(db, u, row, chat, mid, target)


async def _import(db: Session, u: User, row: TelegramPending, chat: int, mid: int, target: str) -> None:
    parsed = await _parse(chat, row.file)
    if parsed is None:
        return  # the statement stays: the buttons work again (busy) or the person sends another file
    try:
        batch = imports.import_statement(db, u, parsed, source="pdf", target=target)
    except LookupError:
        await tg.edit(chat, mid, "Счёт не найден. Пришлите выписку ещё раз.")
        db.delete(row)
        db.commit()
        return
    file_mid = row.file_message_id
    db.delete(row)  # the only copy of the file goes now
    db.commit()
    acc = db.get(Account, batch.account_id) if batch.account_id else None
    lines = [f"Готово ✅ Добавлено операций: {batch.parsed}" + (f", в счёт «{acc.name}»" if acc else "") + "."]
    if batch.duplicates:
        lines.append(f"Уже были загружены ранее: {batch.duplicates}.")
    if batch.skipped:
        lines.append(f"Не удалось прочитать строк: {batch.skipped}.")
    if batch.needs_review:
        lines.append(f"Ждут проверки категории: {batch.needs_review} (на сайте).")
    if acc is not None and (balance := _balance_line(db, acc)):
        lines.append(balance)
    lines.append("")
    lines.append(_limit_text(db, u))
    lines += ["", "👀 Загляните в Baiyz: там видно, как эти операции изменили прогноз."]
    buttons = [[{"text": "Отменить импорт", "callback_data": f"un:{batch.id}"}], *_open_row()]
    # the file and our question go from the chat; the result is a new message (the question it would edit is gone)
    await _forget(chat, file_mid, mid)
    await tg.send(chat, "\n".join(lines), buttons)


async def _forget(chat: int, *message_ids: int | None) -> None:
    """Delete messages of the chat. A message older than 48 hours or already gone cannot be deleted: that is not an error."""
    for m in message_ids:
        if m is None:
            continue
        try:
            await tg.delete(chat, m)
        except Blocked:
            raise
        except TelegramError:
            log.info("telegram: a message could not be deleted")


def _balance_line(db: Session, acc: Account) -> str | None:
    """The balance of the account after the import, as the site shows it; nothing when the balance is not known."""
    try:
        out = accounts.account_out(db, acc)
    except Exception:  # noqa: BLE001 (the balance must not hide the result of the import)
        log.exception("telegram: the balance could not be computed")
        return None
    if not out.balanceKnown or out.currentBalance is None:
        return None
    return f"Баланс счёта после импорта: {out.currentBalance:,.2f} {out.currency}".replace(",", " ")


async def _undo(db: Session, chat: int, mid: int, batch_id: int) -> None:
    u = _user_of(db, chat)
    if u is None or db.scalar(select(ImportBatch.id).where(ImportBatch.id == batch_id, ImportBatch.user_id == u.id)) is None:
        await tg.edit(chat, mid, "Импорт не найден.")
        return
    try:
        count = statements.import_undo_preview(db, u, batch_id).operations
        out = statements.undo_import(db, u, batch_id, count)
    except ApiError as e:
        await tg.edit(chat, mid, f"Не удалось отменить: {e.detail}")
        return
    await tg.edit(chat, mid, f"Импорт отменён, убрано операций: {out.operations}. Выписку можно отправить ещё раз.")


# ---- the bank report

SECTION_NAMES = (("resilience", "Устойчивость"), ("income", "Доходы"), ("obligations", "Обязательства"), ("capital", "Капитал"))
ALL_SECTIONS = 0b1111
REPORT_ASK = ("Отчёт для банка или кредитора (PDF): выберите разделы. Операций в нём нет, но есть суммы доходов, долгов и остатков. "
              "Файл пройдёт через серверы Telegram, чаты по умолчанию не со сквозным шифрованием.")


def _report_buttons(mask: int) -> list[list[dict]]:
    rows = [[{"text": ("✅ " if mask >> i & 1 else "⬜ ") + label, "callback_data": f"rp:t:{i}:{mask}"}]
            for i, (_, label) in enumerate(SECTION_NAMES)]
    return rows + [[{"text": "Сформировать", "callback_data": f"rp:go:{mask}"}, {"text": "Отмена", "callback_data": "rp:no"}]]


async def _report_answer(db: Session, chat: int, mid: int, parts: list[str]) -> None:
    u = _user_of(db, chat)
    if u is None:
        await tg.edit(chat, mid, NOT_LINKED)
        return
    action = parts[0]
    if action == "no":
        await tg.edit(chat, mid, "Отменено.")
        return
    mask = int(parts[-1]) & ALL_SECTIONS
    if action == "t" and len(parts) == 3 and 0 <= int(parts[1]) < len(SECTION_NAMES):
        await tg.edit(chat, mid, REPORT_ASK, _report_buttons(mask ^ (1 << int(parts[1]))))
        return
    if action != "go":
        return
    if not mask:
        await tg.edit(chat, mid, REPORT_ASK + "\n\nВыберите хотя бы один раздел.", _report_buttons(mask))
        return
    try:
        hit(db, [(5, ("tgreport", str(u.id)))])
    except ApiError:
        await tg.edit(chat, mid, "Слишком много отчётов подряд. Повторите через несколько минут.")
        return
    from app.services import bank_report_pdf, capital_report  # here: heavy imports, used only by this command

    chosen = [key for i, (key, _) in enumerate(SECTION_NAMES) if mask >> i & 1]
    data = capital_report.bank_report(db, u, ",".join(chosen))
    pdf = bank_report_pdf.render(data)
    await tg.send_document(chat, f"report-{data['generatedOn']}.pdf", pdf, "Финансовый отчёт.")
    await tg.edit(chat, mid, "Отчёт отправлен файлом.")


def _limit_text(db: Session, u: User) -> str:
    """The same sentence as the assistant's chip «Сколько можно тратить сегодня?»: one source of the number."""
    try:
        return limit_sentence(db, u)
    except Exception:  # noqa: BLE001 (a failed limit must not hide the result of the import)
        log.exception("telegram: the limit could not be computed")
        return "Лимит сейчас не посчитан: откройте сайт."
