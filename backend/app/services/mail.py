"""Outgoing e-mail. Safe by default: nothing leaves the server until the host and the sender are set in the environment
(`SMTP_HOST`, `SMTP_FROM`, ...) and the administrator turns on `mail.enabled`. While it is off, a letter is written to the
queue as «skipped» and nobody gets it.

A letter is put in the queue (`enqueue`) in the request's transaction, and the loop in main.py sends it in the background
(`process`): a slow or a down mail server never holds a request. A failed letter is tried again later (1, 5, 30 minutes),
then marked failed. The password of the mail account is read from the environment only: it is never stored, logged or shown.
Nothing calls `enqueue` yet but the test (the confirmation of e-mail is a later step); `confirm_email` is ready."""
import logging
import re
import smtplib
import ssl
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import formataddr

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core import errorlog
from app.core import lang as _lang
from app.core.config import settings
from app.models import EmailOutbox
from app.services import mail_templates, sysvars

log = logging.getLogger("app.mail")
SECURITY = ("starttls", "ssl", "none")
ADDRESS = re.compile(r"^[^\s@<>,;\"']+@[^\s@<>,;\"']+\.[^\s@<>,;\"']+$")
RETRY = (timedelta(minutes=1), timedelta(minutes=5), timedelta(minutes=30))  # after the 1st, 2nd, 3rd failure
MAX_ATTEMPTS = len(RETRY) + 1
BATCH = 20
KEEP_DAYS = 30


class MailError(Exception):
    """A short text that is safe to show to the administrator."""


def problems() -> list[str]:
    """What is missing in the environment; empty = the server can send."""
    s, out = settings, []
    if not s.smtp_host:
        out.append("SMTP_HOST не задан")
    if not s.smtp_from or not ADDRESS.match(s.smtp_from):
        out.append("SMTP_FROM не задан или не похож на адрес")
    if s.smtp_security not in SECURITY:
        out.append("SMTP_SECURITY: starttls, ssl или none")
    elif s.smtp_security == "none" and s.production:
        out.append("в продакшене нужен SMTP_SECURITY=starttls или ssl")
    if bool(s.smtp_user) != bool(s.smtp_password):
        out.append("SMTP_USER и SMTP_PASSWORD задаются вместе")
    return out


def configured() -> bool:
    return not problems()


def enabled(db: Session) -> bool:
    return configured() and sysvars.get(db, "mail.enabled", False) is True


def ensure_variables(db: Session) -> None:
    """The switch is off until the administrator turns it on."""
    if sysvars.get(db, "mail.enabled") is None:
        sysvars.put(db, "mail.enabled", False, None, category="other", title_ru="Отправлять письма (нужны SMTP-данные на сервере)")
        db.commit()


def status(db: Session) -> dict:
    counts = dict(db.execute(select(EmailOutbox.status, func.count(EmailOutbox.id)).group_by(EmailOutbox.status)).all())
    return {"configured": configured(), "enabled": enabled(db), "switch": sysvars.get(db, "mail.enabled", False) is True,
            "problems": problems(), "host": settings.smtp_host or None, "port": settings.smtp_port if settings.smtp_host else None,
            "security": settings.smtp_security, "sender": settings.smtp_from or None, "login": bool(settings.smtp_user),
            "queue": {k: counts.get(k, 0) for k in ("pending", "sent", "failed", "skipped")}}


def safe_address(to: str) -> str:
    to = (to or "").strip()
    if len(to) > 254 or not ADDRESS.match(to):
        raise MailError("Некорректный адрес получателя")
    return to


def safe_link(link: str) -> str:
    """A link in a letter leads to this application only."""
    if not settings.app_url or not link.startswith(settings.app_url + "/"):
        raise MailError("Ссылка в письме должна вести на APP_URL")
    return link


def build(to: str, template: str, lang: str, params: dict | None) -> EmailMessage:
    subject, text, html = mail_templates.render(template, lang, params)
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr((settings.smtp_from_name, settings.smtp_from))
    msg["To"] = to
    msg.set_content(text)
    msg.add_alternative(html, subtype="html")
    return msg


def _smtp_send(msg: EmailMessage) -> None:
    s = settings
    ctx = ssl.create_default_context()
    smtp = (smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, timeout=s.smtp_timeout, context=ctx) if s.smtp_security == "ssl"
            else smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=s.smtp_timeout))
    with smtp:
        if s.smtp_security == "starttls":
            smtp.starttls(context=ctx)
        if s.smtp_user:
            smtp.login(s.smtp_user, s.smtp_password)
        smtp.send_message(msg)


def _why(exc: Exception) -> str:
    """A reason for the log and the admin: the type and a scrubbed message, never the password."""
    text = errorlog.scrub(str(exc), 200) or ""
    if settings.smtp_password:
        text = text.replace(settings.smtp_password, "[скрыто]")
    return f"{type(exc).__name__}: {text}".strip(": ")[:300]


def enqueue(db: Session, to: str, template: str, *, lang: str | None = None, params: dict | None = None,
            user_id: int | None = None) -> EmailOutbox:
    """Adds a letter; the caller commits. With the switch off it is stored as skipped and never leaves."""
    to = safe_address(to)
    if to.endswith(".invalid"):  # the placeholder address of a Telegram Mini App account (services/telegram_webapp.py)
        raise MailError("У аккаунта нет почты")
    if template not in mail_templates.TEMPLATES:
        raise MailError(f"Нет шаблона {template}")
    row = EmailOutbox(to_email=to, template=template, lang=lang if lang in mail_templates.LANGS else _lang.current(), user_id=user_id,
                      params=params or None)
    if not enabled(db):
        row.status, row.params = "skipped", None
        row.error = "Почта выключена" if configured() else "Почта не настроена"
    db.add(row)
    return row


def deliver(row: EmailOutbox) -> None:
    """Sends one letter now; raises on failure."""
    _smtp_send(build(row.to_email, row.template, row.lang, row.params))


def process(db: Session, now: datetime | None = None) -> int:
    """Sends what is due. Commits after every letter. Returns the number sent."""
    if not enabled(db):
        return 0
    now = now or datetime.now(timezone.utc)
    rows = db.scalars(select(EmailOutbox).where(
        EmailOutbox.status == "pending", (EmailOutbox.next_try_at.is_(None)) | (EmailOutbox.next_try_at <= now))
        .order_by(EmailOutbox.id).limit(BATCH)).all()
    sent = 0
    for row in rows:
        row.attempts += 1
        try:
            deliver(row)
        except Exception as exc:
            row.error = _why(exc)
            if row.attempts >= MAX_ATTEMPTS:
                row.status, row.params, row.next_try_at = "failed", None, None
                errorlog.record({}, exc, 500, source="mail", error_type=type(exc).__name__,
                                message=f"письмо {row.template} не ушло после {row.attempts} попыток: {row.error}")
            else:
                row.next_try_at = now + RETRY[row.attempts - 1]
            log.warning("mail %s to #%s failed (attempt %s): %s", row.template, row.id, row.attempts, row.error)
        else:
            row.status, row.sent_at, row.error, row.params, row.next_try_at = "sent", now, None, None, None
            sent += 1
        db.commit()
    return sent


def prune(db: Session) -> int:
    n = db.execute(delete(EmailOutbox).where(EmailOutbox.status != "pending",
                                             EmailOutbox.created_at < datetime.now(timezone.utc) - timedelta(days=KEEP_DAYS))).rowcount or 0
    db.commit()
    return n


def send_test(to: str, lang: str = "ru") -> None:
    """A letter straight to the server, not through the queue and not needing the switch: this is how the data is
    checked before the switch is turned on. Raises MailError with a reason for the administrator."""
    to = safe_address(to)
    if (p := problems()):
        raise MailError("; ".join(p))
    try:
        _smtp_send(build(to, "test", lang if lang in mail_templates.LANGS else "ru", None))
    except Exception as exc:
        raise MailError(_why(exc)) from exc
