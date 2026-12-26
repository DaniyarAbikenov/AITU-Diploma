"""Support chat and the saved context of failed operations."""
from datetime import datetime

from sqlalchemy import JSON, BigInteger, DateTime, ForeignKey, Integer, LargeBinary, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import utcnow


class SupportThread(Base):
    """One conversation of a person (or of a visitor who is not signed in) with the support chat. The visitor continues
    it with a token; only its hash is kept. status: chatting (the bot is talking), awaiting_email (the person said that
    is all), open (an e-mail is left: waits for staff), solved (the bot's answer helped), closed (staff closed it).
    Erased with the person's data (`user_id`)."""
    __tablename__ = "support_threads"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(Integer, index=True, nullable=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    email: Mapped[str | None] = mapped_column(String(254), nullable=True)
    status: Mapped[str] = mapped_column(String(14), default="chatting", index=True)
    lang: Mapped[str] = mapped_column(String(2), default="ru", server_default="ru")  # the language of the chat: the answer letter is written in it
    page: Mapped[str | None] = mapped_column(String(200), nullable=True)  # the screen the chat was opened on, without ids
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    staff_unread: Mapped[int] = mapped_column(Integer, default=0)  # messages of the person that staff has not seen
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SupportMessage(Base):
    __tablename__ = "support_messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    thread_id: Mapped[int] = mapped_column(ForeignKey("support_threads.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(8))  # user | bot | staff
    text: Mapped[str] = mapped_column(String(2000))
    faq_key: Mapped[str | None] = mapped_column(String(40), nullable=True)
    author_id: Mapped[int | None] = mapped_column(Integer, nullable=True)  # the staff member of a staff message
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class ProblemCapture(Base):
    """What went wrong with an operation, kept so that the administrator can look into it later: for a failed statement
    import the uploaded file itself (encrypted, in `blob`) with the bank, the reason and the numbers of
    the attempt. The file is deleted after `problems.keep_days` days or when the person erases their data; the row stays
    without the file. Reading the file is written to the journal (`download_problem_file`)."""
    __tablename__ = "problem_captures"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    user_id: Mapped[int | None] = mapped_column(Integer, index=True, nullable=True)
    kind: Mapped[str] = mapped_column(String(20), index=True)  # import | preview
    status: Mapped[int | None] = mapped_column(Integer, nullable=True)  # the HTTP status the person saw
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    bank: Mapped[str | None] = mapped_column(String(40), nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    file_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    file_size: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    file_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    blob: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True, deferred=True)  # the file, encrypted; NULL once purged
    context: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)  # what the administrator found
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
