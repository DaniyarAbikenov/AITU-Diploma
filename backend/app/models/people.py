"""People, their sessions, attempt counters and access given to observers."""
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import utcnow


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    city: Mapped[str] = mapped_column(String(80), default="Алматы")
    currency: Mapped[str] = mapped_column(String(3), default="KZT")
    password_hash: Mapped[str] = mapped_column(String(255))
    # Personal plan. NULL means "not provided yet" and is never treated as zero (FR-04, FR-25).
    timezone: Mapped[str] = mapped_column(String(40), default="Asia/Almaty", server_default="Asia/Almaty")
    planned_income_minor: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    essential_expenses_minor: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # a typed value is an override when the automatic one existed at that moment, otherwise only a fallback
    essential_override: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    essential_set_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    planned_income_override: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    planned_income_set_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    work_hours_month: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # people the user supports; the daily limit reads it only while there is no spending history (services/limit_inputs)
    dependents: Mapped[int | None] = mapped_column(Integer, nullable=True)
    index_payments: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())  # forecast: payments (not loans) grow by official inflation
    index_income: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())  # forecast: incomes grow by official inflation
    # smart insights: opt-in of sensitive entries and thresholds (null = defaults of the knowledge base addendum)
    insight_settings: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # the spending strategy the user picked on the limit screen: save | normal | max; NULL = not picked (SoT-015)
    spend_strategy: Mapped[str | None] = mapped_column(String(10), nullable=True)
    # the notification centre (services/notifications.py): ids of the notifications the person has read; an id
    # carries what it says (a payment and its month, an insight's fingerprint), so a changed fact is unread again
    notifications_read: Mapped[list | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # the label of the link that brought the person (core/came_from.py); NULL = came without one
    came_from: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # access: admin | operator | user | observer (see core/roles.py); blocked users cannot sign in
    role: Mapped[str] = mapped_column(String(12), default="user", server_default="user")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    # soft deletion (admin): the row and its data stay, the person cannot sign in and is hidden from the lists; the
    # administrator can restore them. NULL = not deleted. Different from `is_active` (a block that is shown in the list)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    # set for an administrator created from the environment: the password was set by whoever deployed, the person is asked to change it
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # consent to personal data processing: when and to which text version (NULL = not given yet)
    consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    consent_version: Mapped[str | None] = mapped_column(String(20), nullable=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # to 5 minutes
    # profile: contact phone, interface language and a small avatar (data URL, checked on save)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    language: Mapped[str] = mapped_column(String(5), default="ru", server_default="ru")
    avatar: Mapped[str | None] = mapped_column(Text, nullable=True)
    # "My path": the companion character can be hidden (the path itself and the XP stay)
    companion_hidden: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # the guided tour of the interface: when it was finished or skipped (NULL = not shown yet)
    tour_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # the person's category choices help others as anonymous hints (services/merchant_hints.py); off takes them back
    share_category_votes: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # separate consent to share monthly numbers for the forecast model (services/research_share.py): off by default
    research_consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    research_consent_version: Mapped[str | None] = mapped_column(String(20), nullable=True)
    research_revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    research_key: Mapped[str | None] = mapped_column(String(32), nullable=True)  # random, links only the person's rows
    # when the person proved the address by opening the link from a letter (services/email_tokens.py); NULL = not proved.
    # An address that is not proved never links this account to anything else (Telegram, a sign-in with Google).
    # the person finished (or skipped) the first-run steps: kept on the server, so a new device, a new Telegram window or a
    # cleared browser does not start them over. A person with an account or an operation is onboarded without it.
    onboarded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AuthSession(Base):
    """A signed-in session: a token works only while its row is here and not revoked."""
    __tablename__ = "auth_sessions"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    device: Mapped[str | None] = mapped_column(String(120), nullable=True)  # short "Browser · system" label for the list of sessions
    # set when an administrator works in this person's account: the id of that administrator
    impersonator_id: Mapped[int | None] = mapped_column(Integer, nullable=True)


class EmailToken(Base):
    """A one-time link from a letter: «confirm the address» or «reset the password». Only the hash is kept. `email` is the
    address it was sent to: the link works only while the account still has that address."""
    __tablename__ = "email_tokens"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    purpose: Mapped[str] = mapped_column(String(10))  # confirm | reset
    email: Mapped[str] = mapped_column(String(255))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class UserIdentity(Base):
    """A way of signing in that is not the password: the person's account at an outside provider (`google`). `subject` is the
    provider's own stable id of the person (not the address, which can change hands). One account per (provider, subject) and
    one such identity per provider per account. Erased with the person's data."""
    __tablename__ = "user_identities"
    __table_args__ = (UniqueConstraint("provider", "subject"), UniqueConstraint("user_id", "provider"))
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    provider: Mapped[str] = mapped_column(String(20))
    subject: Mapped[str] = mapped_column(String(255))
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)  # what the provider said when it was connected
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class OAuthState(Base):
    """One trip to an outside provider. `kind` start: the person was sent away (`state` is what comes back, the browser holds
    the same value in a cookie); signup: the provider vouched for a new person who still has to give the consent (`state` is
    the one-time ticket). Only hashes of state and ticket are kept. Not tied to a user, so not exported."""
    __tablename__ = "oauth_states"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(8))
    state_hash: Mapped[str] = mapped_column(String(64), unique=True)
    provider: Mapped[str] = mapped_column(String(20))
    nonce: Mapped[str | None] = mapped_column(String(64), nullable=True)
    verifier: Mapped[str | None] = mapped_column(String(128), nullable=True)
    link_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)  # set when a signed-in person connects the provider
    subject: Mapped[str | None] = mapped_column(String(255), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class EmailCode(Base):
    """A short code from a letter that proves an address to someone who has no sign-in yet (the Telegram Mini App) or has no
    real address (a Telegram account adding one). `key` says who asked: `tg:<chat id>` or `me:<user id>`; one live code per key.
    Only the hash is kept; five wrong tries void it. Not tied to a user, so it is not in the person's export."""
    __tablename__ = "email_codes"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(40), unique=True)
    email: Mapped[str] = mapped_column(String(255))
    code_hash: Mapped[str] = mapped_column(String(64))
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class RateCounter(Base):
    __tablename__ = "rate_counters"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    hits: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AccountShare(Base):
    """An observer may read one account of its owner. Revoked by deleting the row."""
    __tablename__ = "account_shares"
    __table_args__ = (UniqueConstraint("account_id", "observer_id", name="uq_account_share"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    observer_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
