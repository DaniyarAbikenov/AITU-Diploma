"""The Telegram bot: which chat belongs to which person, the one-time codes that connect them, and the statements that
wait for the person's answer in the chat. All three have `user_id`: they are exported and erased with the person's data."""
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import utcnow


class TelegramLink(Base):
    """A connected chat. One person has one chat and a chat belongs to one person."""
    __tablename__ = "telegram_links"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    linked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class TelegramCode(Base):
    """The code behind «Привязать Telegram»: made on the site, spent in the bot. Only its hash is kept. `chat_id` is the
    chat that pressed Start with it; the person still has to confirm there before anything is connected."""
    __tablename__ = "telegram_codes"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    code_hash: Mapped[str] = mapped_column(String(64), unique=True)
    chat_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class TelegramPending(Base):
    """A statement sent to the bot that waits for the answer «into which account?». The file is the only copy: it is
    deleted when the person answers, cancels or the time runs out (`expires_at`, services/telegram_bot.PENDING_TTL)."""
    __tablename__ = "telegram_pending"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    chat_id: Mapped[int] = mapped_column(BigInteger)
    file: Mapped[bytes] = mapped_column(LargeBinary)
    suggested_account_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
