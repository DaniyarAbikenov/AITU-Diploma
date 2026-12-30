"""The support chat. A person (signed in or not) writes in a conversation; the bot first offers ready answers as
buttons, never makes up an answer. When the person says that is all, it asks for an e-mail and the whole conversation
waits in the admin for a human answer. Texts are plain, without disclaimers.

The visitor's token is random and only its hash is stored. A conversation of a signed-in person is also tied to
`user_id`, so it is erased with their data."""
import hashlib
import re
import secrets
from datetime import datetime, timezone

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core import lang, messages_support
from app.core import messages as catalog
from app.core.errors import ApiError
from app.models import SupportMessage, SupportThread, User
from app.services import mail

MAX_TEXT = 1000  # as InModel allows
MAX_MESSAGES = 200  # one conversation cannot grow without end
DONE_WORDS = {"это всё", "это все", "всё", "все", "всё спасибо", "это всё спасибо", "больше ничего", "больше нечего добавить",
              "нечего добавить", "на этом всё", "на этом все", "готово", "всё это", "всё, это всё", "все это"}
EMAIL = re.compile(r"[^\s@<>,;\"']+@[^\s@<>,;\"']+\.[^\s@<>,;\"']+")
OTHER, HELPED, NOT_HELPED, DONE = "other", "helped", "not_helped", "done"

# key -> (button, answer, words that bring the question up)
FAQ: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "upload": ("Как загрузить выписку",
               "Откройте «Операции» и нажмите «Загрузить выписку». Нужен PDF из приложения банка, до 10 МБ. Если период большой, "
               "загрузите выписку по частям, например по месяцам. Повторная загрузка не задваивает операции.",
               ("загруз", "выписк", "pdf", "импорт", "файл")),
    "missing_ops": ("Пропали операции после загрузки",
                    "Часть строк могла отфильтроваться как повтор уже загруженных операций. После загрузки выписки покажем, сколько "
                    "строк пропущено и почему. Если загрузили не тот файл или не на тот счёт, откройте список загрузок и отмените эту.",
                    ("пропал", "не хватает операц", "нет операц", "половин", "не все операц", "исчез")),
    "balance": ("Не совпадает остаток",
                "Остаток считается по выпискам и введённым вручную операциям. Проверьте, что загружены все счета и что период "
                "выписок идёт без пропусков: пропуск между выписками сдвигает остаток. Начальный остаток счёта можно поправить вручную.",
                ("остаток", "баланс", "не сходит", "не совпада", "сумма")),
    "bank": ("Моего банка нет в списке",
             "Сейчас читаются выписки Kaspi Gold и депозита, Kaspi Pay, Halyk, Freedom, ForteBank, Евразийского банка и депозитов "
             "Банка ЦентрКредит. Остальные операции можно добавить вручную. Напишите, какой банк нужен, и мы запишем это.",
             ("банк", "другой банк", "не поддерж", "не определя")),
    "forecast": ("Как работает прогноз на 90 дней",
                 "Прогноз берёт ваши платежи, доходы и привычные траты по выпискам и считает остаток по дням вперёд. Чем длиннее "
                 "история в выписках, тем точнее он следует вашей жизни. Для шанса нехватки нужно не меньше 90 дней истории.",
                 ("прогноз", "90 дн", "шанс", "вероятност")),
    "limit": ("Откуда число «можно тратить в день»",
              "Это свободные деньги, поделённые на дни до ближайшей нехватки или конца периода. Из них вычтены платежи и "
              "повседневные траты в тот день, когда они наступают. Под числом есть кнопка «Откуда это число» с расчётом.",
              ("в день", "лимит", "можно тратить", "свободные деньги")),
    "delete": ("Как удалить свои данные",
               "Профиль, раздел с данными: можно удалить только данные или аккаунт целиком. Если не получается, напишите нам.",
               ("удалить", "удаление", "стереть", "аккаунт")),
    "login": ("Не могу войти",
              "Проверьте email и раскладку клавиатуры. Если забыли пароль, нажмите «Забыли пароль?» на странице входа: "
              "пришлём ссылку для нового. Не помогло, напишите нам email, с которым регистрировались.",
              ("войти", "вход", "пароль", "заблокир", "не пускает", "логин")),
}


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def faq_text(key: str) -> tuple[str, str]:
    """The button and the answer of a ready question in the language of the person."""
    own = messages_support.FAQ.get(lang.current(), {}).get(key)
    return (own[0], own[1]) if own else (FAQ[key][0], FAQ[key][1])


def faq_list() -> list[dict]:
    return [{"key": k, "title": faq_text(k)[0]} for k in FAQ]


def match(text: str, limit: int = 3) -> list[str]:
    """The questions whose key words appear in the text, the best first."""
    low = text.lower()
    more = {k: v[2] for k, v in messages_support.FAQ.get(lang.current(), {}).items()}
    scored = [(sum(1 for w in (*words, *more.get(k, ())) if w in low), k) for k, (_, _, words) in FAQ.items()]
    return [k for n, k in sorted(scored, key=lambda x: -x[0]) if n][:limit]


def is_done(text: str) -> bool:
    return text.strip().lower().strip(" .!,") in DONE_WORDS | messages_support.DONE_WORDS


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _clean(text: str) -> str:
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", (text or "")).strip()
    if not text:
        raise ApiError(422, "Напишите сообщение")
    return text[:MAX_TEXT]


def get_thread(db: Session, token: str) -> SupportThread:
    row = db.scalar(select(SupportThread).where(SupportThread.token_hash == token_hash(token or "")))
    if row is None:
        raise ApiError(404, "Разговор не найден")
    return row


def start_thread(db: Session, user: User | None, page: str | None) -> tuple[SupportThread, str]:
    token = secrets.token_urlsafe(24)
    row = SupportThread(user_id=user.id if user else None, token_hash=token_hash(token),
                        page=re.sub(r"[?#].*|/\d+", "", page or "")[:200] or None, status="chatting", lang=lang.current())
    db.add(row)
    db.flush()
    return row, token


def add(db: Session, t: SupportThread, role: str, text: str, faq_key: str | None = None, author_id: int | None = None) -> SupportMessage:
    if role == "bot":
        text = catalog.tr(text)
    m = SupportMessage(thread_id=t.id, role=role, text=text[:MAX_TEXT], faq_key=faq_key, author_id=author_id)
    db.add(m)
    t.updated_at = _now()
    db.flush()
    return m


def messages(db: Session, t: SupportThread) -> list[SupportMessage]:
    return list(db.scalars(select(SupportMessage).where(SupportMessage.thread_id == t.id).order_by(SupportMessage.id)))


def _suggestions(keys: list[str]) -> list[dict]:
    return [{"key": k, "title": faq_text(k)[0]} for k in keys] + [{"key": OTHER, "title": catalog.tr("Другое")}]


def _ask_email(db: Session, t: SupportThread, user: User | None) -> dict:
    t.status = "awaiting_email"
    add(db, t, "bot", "Спасибо. Напишите ваш email, и мы ответим вам, как только разберёмся.")
    guess = user.email if user and not user.email.endswith(".invalid") else None
    return {"askEmail": True, "emailGuess": guess, "suggestions": []}


def handle(db: Session, t: SupportThread, user: User | None, text: str | None, action: str | None, faq_key: str | None) -> dict:
    """One step of the conversation. Returns what the interface needs besides the messages: buttons to show, whether to
    ask for the e-mail. The caller commits."""
    if t.status == "closed" and t.closed_at is not None:
        t.status, t.closed_at = "chatting", None  # a person who writes again reopens it
    if len(messages(db, t)) >= MAX_MESSAGES:
        raise ApiError(429, "В этом разговоре слишком много сообщений. Оставьте email, и мы ответим.")
    extra: dict = {"suggestions": [], "askEmail": False}
    if t.status == "awaiting_email" and text and not action:
        found = EMAIL.fullmatch(text.strip())
        add(db, t, "user", _clean(text))
        if not found or len(text.strip()) > 254:
            add(db, t, "bot", "Не похоже на адрес. Напишите email так: name@example.com")
            return {**extra, "askEmail": True}
        t.email, t.status, t.staff_unread = text.strip().lower(), "open", t.staff_unread + 1
        add(db, t, "bot", f"Готово, обращение отправлено. Ответ придёт на {t.email}.")
        return {**extra, "sent": True}

    if action == HELPED:
        add(db, t, "user", catalog.tr("Помогло"))
        add(db, t, "bot", "Рады, что получилось. Если появится что-то ещё, пишите.")
        t.status = "solved" if not t.email else t.status
        return extra
    if action == NOT_HELPED:
        add(db, t, "user", catalog.tr("Не помогло, продолжу писать"))
        add(db, t, "bot", "Расскажите, что именно не получилось.")
        return extra
    if action == DONE:
        add(db, t, "user", catalog.tr("Это всё"))
        return _ask_email(db, t, user)
    if action == OTHER:
        add(db, t, "user", catalog.tr("Другое"))
        add(db, t, "bot", "Опишите подробнее, что случилось.")
        return extra
    if faq_key:
        if faq_key not in FAQ:
            raise ApiError(422, "Такого вопроса нет")
        add(db, t, "user", faq_text(faq_key)[0], faq_key)
        add(db, t, "bot", faq_text(faq_key)[1], faq_key)
        return {**extra, "followUp": True}

    text = _clean(text or "")
    if t.status == "solved":
        t.status = "chatting"
    add(db, t, "user", text)
    t.staff_unread += 1
    if is_done(text):
        t.staff_unread -= 1
        return _ask_email(db, t, user)
    if t.email:  # already left an e-mail: this goes to the same request
        t.status = "open"
        add(db, t, "bot", "Добавили к вашему обращению. Ответим на email, который вы оставили.")
        return extra
    found = match(text)
    if found:
        add(db, t, "bot", "Возможно, вам подойдёт один из этих ответов. Выберите его или продолжайте писать.")
        return {**extra, "suggestions": _suggestions(found)}
    add(db, t, "bot", "Записали. Расскажите, что ещё важно, или напишите «это всё».")
    return {**extra, "canFinish": True}


def public_messages(db: Session, t: SupportThread) -> list[dict]:
    return [{"id": m.id, "role": m.role, "text": m.text, "at": m.created_at.isoformat()} for m in messages(db, t)]


def notify_staff(db: Session, t: SupportThread) -> None:
    """A letter to every active administrator when a request is sent to staff (the e-mail was just left)."""
    for a in db.scalars(select(User).where(User.role == "admin", User.is_active.is_(True), User.deleted_at.is_(None))):
        try:
            mail.enqueue(db, a.email, "support_new", params={"name": a.name, "text": f"{t.email}: " + _first_user_text(db, t)[:300],
                                                            "link": f"{_app_url()}/navigator/admin"}, lang=a.language, user_id=None)
        except mail.MailError:
            continue


def reply(db: Session, t: SupportThread, staff: User, text: str) -> SupportMessage:
    """The administrator's answer: kept in the conversation and sent to the person's e-mail."""
    if not t.email:
        raise ApiError(422, "У обращения нет email: ответить некуда")
    m = add(db, t, "staff", _clean(text), author_id=staff.id)
    t.status, t.staff_unread = "answered", 0
    try:
        mail.enqueue(db, t.email, "support_reply", params={"text": m.text, "name": staff.name}, lang=t.lang, user_id=None)
    except mail.MailError:
        pass
    return m


def forget(db: Session, user: User) -> None:
    """Deletes the conversations of a person who erased their data."""
    ids = list(db.scalars(select(SupportThread.id).where(SupportThread.user_id == user.id)))
    if ids:
        db.execute(delete(SupportMessage).where(SupportMessage.thread_id.in_(ids)))
        db.execute(delete(SupportThread).where(SupportThread.id.in_(ids)))


def _first_user_text(db: Session, t: SupportThread) -> str:
    m = db.scalar(select(SupportMessage).where(SupportMessage.thread_id == t.id, SupportMessage.role == "user")
                  .order_by(SupportMessage.id))
    return m.text if m else ""


def _app_url() -> str:
    from app.core.config import settings
    return settings.app_url or ""
