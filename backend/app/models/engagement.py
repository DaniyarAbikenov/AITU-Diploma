"""The path, challenge, reminders, assistant and «С чего начать экономить»."""
from datetime import date, datetime

from sqlalchemy import JSON, BigInteger, Boolean, Date, DateTime, ForeignKey, Integer, String, UniqueConstraint, false
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import utcnow


class ProgressAward(Base):
    """XP for one station of "My path". `key` is the station id and is unique per user, so repeating the action,
    or two requests at once, can never pay twice. `xp` is what was paid then: changing the table of rewards later
    does not rewrite anyone's history (app/services/path.py)."""
    __tablename__ = "progress_awards"
    __table_args__ = (UniqueConstraint("user_id", "key", name="uq_progress_award"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    key: Mapped[str] = mapped_column(String(40))
    xp: Mapped[int] = mapped_column(Integer)
    awarded_on: Mapped[date] = mapped_column(Date)  # the user's own day (time zone of the profile)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Challenge(Base):
    """The person's weekly challenge: one category and a limit for seven days (services/challenge.py)."""
    __tablename__ = "challenges"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True, index=True)
    category_id: Mapped[str] = mapped_column(String(40))
    limit_minor: Mapped[int] = mapped_column(BigInteger)
    starts_on: Mapped[date] = mapped_column(Date)


class PushSubscription(Base):
    """A browser that asked for reminders: only the address its push service gave (services/push.py)."""
    __tablename__ = "push_subscriptions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    endpoint: Mapped[str] = mapped_column(String(600), unique=True)
    last_sent: Mapped[date | None] = mapped_column(Date, nullable=True)


class AssistantMessage(Base):
    """A message of the savings stream of the notification centre (services/nudge_feed): facts only, the words are
    the client's. `dedupe_key` makes generation idempotent."""
    __tablename__ = "assistant_messages"
    __table_args__ = (UniqueConstraint("user_id", "dedupe_key", name="uq_assistant_key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # payday_plan | milestone | missed | no_income
    dedupe_key: Mapped[str] = mapped_column(String(80))
    level: Mapped[str] = mapped_column(String(10), default="info")
    facts: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(12), default="unread")  # unread|read|acted|dismissed|snoozed|superseded
    snooze_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    planned_id: Mapped[int | None] = mapped_column(Integer, nullable=True)  # no foreign key: the payment may go
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AssistantEvent(Base):
    """What happened to the messages, for measuring the effect (spec 5): no texts, no names of operations."""
    __tablename__ = "assistant_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    type: Mapped[str] = mapped_column(String(20))
    message_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    planned_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    amount_minor: Mapped[int | None] = mapped_column(BigInteger, nullable=True)


class MerchantAlias(Base):
    """«Это одно место»: the person's own grouping of merchant keys (services/savings_start). `group_key` "-" hides
    the merchant from the places. Personal: it never reaches the shared registry."""
    __tablename__ = "merchant_aliases"
    __table_args__ = (UniqueConstraint("user_id", "key", name="uq_merchant_alias"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    key: Mapped[str] = mapped_column(String(120))
    group_key: Mapped[str] = mapped_column(String(120))
    label: Mapped[str | None] = mapped_column(String(80), nullable=True)


class SpendGroup(Base):
    """Several places counted together, e.g. coffee shops."""
    __tablename__ = "spend_groups"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    label: Mapped[str] = mapped_column(String(80))
    keys: Mapped[list] = mapped_column(JSON)


class SpendTarget(Base):
    """A monthly limit on a place, a group of places or a category."""
    __tablename__ = "spend_targets"
    __table_args__ = (UniqueConstraint("user_id", "kind", "ref", name="uq_spend_target"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(10))  # place | group | category
    ref: Mapped[str] = mapped_column(String(120))
    limit_minor: Mapped[int] = mapped_column(BigInteger)
    created_on: Mapped[date] = mapped_column(Date)


class SubscriptionDecision(Base):
    """What the person said about a repeating charge: keep it, cancel it, or it is not a subscription."""
    __tablename__ = "subscription_decisions"
    __table_args__ = (UniqueConstraint("user_id", "key", name="uq_subscription_decision"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    key: Mapped[str] = mapped_column(String(120))
    decision: Mapped[str] = mapped_column(String(10))  # keep | cancel | not
    on: Mapped[date] = mapped_column(Date)


class SavingsSkip(Base):
    """«Не сейчас»: the step goes to the end of today's queue."""
    __tablename__ = "savings_skips"
    __table_args__ = (UniqueConstraint("user_id", "step", name="uq_savings_skip"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    step: Mapped[str] = mapped_column(String(40))
    on: Mapped[date] = mapped_column(Date)


class StoryView(Base):
    """A month story the person opened («Итоги месяца», services/month_story.py): one row per user and month."""
    __tablename__ = "story_views"
    __table_args__ = (UniqueConstraint("user_id", "period", name="uq_story_view"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    period: Mapped[str] = mapped_column(String(7))  # YYYY-MM
    seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    completed: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())


class ChatTurn(Base):
    """One message of the person's chat with the assistant (services/chat_history.py): what they asked, and the answer
    the code let through, with the figures and pages it rests on. The person can clear it; it goes with the account."""
    __tablename__ = "chat_turns"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    role: Mapped[str] = mapped_column(String(10))  # user | assistant
    text: Mapped[str] = mapped_column(String(2000))
    source: Mapped[str | None] = mapped_column(String(10), nullable=True)  # model | template, answers only
    tools: Mapped[list | None] = mapped_column(JSON, nullable=True)
    sources: Mapped[list | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class McpToken(Base):
    """A personal access token for an outside AI client (Claude Desktop and the like) to read the person's figures
    through /api/v1/mcp (services/mcp_tokens.py). Only the hash is kept: the token is shown once, when it is made.
    It works nowhere but on that address, and only for the tools in `scopes`."""
    __tablename__ = "mcp_tokens"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(40))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    prefix: Mapped[str] = mapped_column(String(12))  # the first letters, to tell tokens apart in the list
    scopes: Mapped[list] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class McpCall(Base):
    """The journal of what an outside client asked for: which tool and when, never the question or the answer."""
    __tablename__ = "mcp_calls"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    token_id: Mapped[int] = mapped_column(Integer)
    method: Mapped[str] = mapped_column(String(40))
    tool: Mapped[str | None] = mapped_column(String(40), nullable=True)
    ok: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class OauthClient(Base):
    """An outside AI client that registered itself to connect through the sign-in page (RFC 7591, public client with
    PKCE, no secret). Only the exact addresses it gave may receive a code (services/mcp_oauth.py)."""
    __tablename__ = "oauth_clients"
    id: Mapped[int] = mapped_column(primary_key=True)
    client_id: Mapped[str] = mapped_column(String(48), unique=True)
    name: Mapped[str] = mapped_column(String(60))
    redirect_uris: Mapped[list] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class OauthCode(Base):
    """A one-time code the person's consent made: kept as a hash, ten minutes, spent by the first exchange."""
    __tablename__ = "oauth_codes"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    client_id: Mapped[str] = mapped_column(String(48))
    code_hash: Mapped[str] = mapped_column(String(64), unique=True)
    redirect_uri: Mapped[str] = mapped_column(String(500))
    code_challenge: Mapped[str] = mapped_column(String(128))
    scopes: Mapped[list] = mapped_column(JSON)
    days: Mapped[int] = mapped_column(Integer)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
