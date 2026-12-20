"""Journals and the mail queue."""
from datetime import datetime

from sqlalchemy import JSON, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import utcnow


class AuditLog(Base):
    """The journal: actions of users (core/activity.py) and of staff (reading someone's data, passwords, roles,
    variables...). Kept when the person concerned deletes their data; holds no request bodies, amounts or texts."""
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    actor_id: Mapped[int | None] = mapped_column(Integer, index=True, nullable=True)
    actor_role: Mapped[str] = mapped_column(String(12))
    action: Mapped[str] = mapped_column(String(60))
    subject_id: Mapped[int | None] = mapped_column(Integer, index=True, nullable=True)
    detail: Mapped[str | None] = mapped_column(String(400), nullable=True)
    impersonator_id: Mapped[int | None] = mapped_column(Integer, index=True, nullable=True)  # the admin behind actor_id


class ErrorLog(Base):
    """An error with what the administrator needs to find the cause (core/errorlog.py): the traceback, the endpoint, the
    person's numeric id, the context. Never the body of a request, a header, a cookie, a password, a token or the text
    of a statement; messages pass through `scrub`. Kept `errors.keep_days` days. Not erased with a person's data: the
    only personal thing in it is the numeric id, like in the journal."""
    __tablename__ = "error_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    request_id: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    source: Mapped[str] = mapped_column(String(12), default="backend")  # backend | frontend | mail
    level: Mapped[str] = mapped_column(String(8), default="error")  # error: 5xx, an unexpected failure; warn: a refused request
    status: Mapped[int | None] = mapped_column(Integer, index=True, nullable=True)
    error_type: Mapped[str] = mapped_column(String(120), default="")
    message: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    route: Mapped[str | None] = mapped_column(String(200), index=True, nullable=True)  # without ids: /api/v1/goals/{id}
    method: Mapped[str | None] = mapped_column(String(8), nullable=True)
    path: Mapped[str | None] = mapped_column(String(300), nullable=True)
    query: Mapped[str | None] = mapped_column(String(400), nullable=True)  # values of secret keys are hidden
    actor_id: Mapped[int | None] = mapped_column(Integer, index=True, nullable=True)
    actor_role: Mapped[str | None] = mapped_column(String(12), nullable=True)
    impersonator_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fingerprint: Mapped[str] = mapped_column(String(40), index=True, default="")  # the same failure in the same place
    stack: Mapped[str | None] = mapped_column(Text, nullable=True)
    context: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class EmailOutbox(Base):
    """A queue of e-mails (services/mail.py). `params` are the values of the template; they are wiped when the letter is
    sent or skipped, so a link with a token does not stay here. Erased with the person's data (`user_id`)."""
    __tablename__ = "email_outbox"
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    user_id: Mapped[int | None] = mapped_column(Integer, index=True, nullable=True)
    to_email: Mapped[str] = mapped_column(String(254))
    template: Mapped[str] = mapped_column(String(40))
    lang: Mapped[str] = mapped_column(String(2), default="ru")
    params: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(10), default="pending", index=True)  # pending | sent | failed | skipped
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_try_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error: Mapped[str | None] = mapped_column(String(300), nullable=True)
