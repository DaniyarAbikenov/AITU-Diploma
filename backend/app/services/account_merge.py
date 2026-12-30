"""Two accounts of one person become one: the account the person made in Telegram (e-mail `tg-<id>@telegram.invalid`, no
password) and the account made on the site. Only an account with no data of its own is ever removed, and the account that
stays never gets a password, a passkey or an outside sign-in from the one that goes.

Two directions, by where the data is:
- the Telegram account is empty: the bot offers to join it to the site account when the person connects the chat
  (`merge`, services/telegram_bot.py);
- the data is in the Telegram account: its owner adds the address in the Mini App and proves it with a code from the
  letter; the empty account on that address goes (`take_place`, POST /me/email/verify).

Two accounts that both hold data are not merged (the case is written up in docs/account-merge.md)."""
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core import logs
from app.core.config import DEMO_EMAIL, demo_account_off
from app.core.db import Base
from app.models import AccountShare, PasskeyCredential, TelegramLink, TelegramPending, User, UserIdentity
from app.services import profile
from app.services import telegram_webapp as webapp

# Tables with a user_id that do not make an account «not empty»: the ways in, the mail and the chat
# plumbing, sessions, and what is computed from the data again on demand. Every other table counts as data, so a table
# added later makes the account non-empty until someone decides otherwise (tests/test_account_merge.py).
NOT_DATA_TABLES = {
    "auth_sessions", "user_identities", "passkey_credentials", "passkey_challenges", "email_tokens", "email_outbox",
    "telegram_links", "telegram_codes", "telegram_sent", "push_subscriptions", "oauth_codes",
    "forecast_runs", "insight_states", "resilience_snapshots", "story_views",
}
# columns of `users` that hold a choice or a figure of the person: set once means the account is not empty
SETTING_COLUMNS = ("planned_income_minor", "essential_expenses_minor", "work_hours_month", "dependents", "insight_settings",
                   "spend_strategy", "phone", "avatar", "research_consent_at", "research_key")
SETTING_FLAGS = ("essential_override", "planned_income_override", "index_payments", "index_income", "companion_hidden",
                 "share_category_votes")


class MergeRefused(Exception):
    """Why two accounts cannot be merged: `both_have_data`, `chat_has_data` (only the chat's account
    holds data) or `not_allowed`."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def holds_data(db: Session, u: User) -> bool:
    """True when the account has anything of its own beyond a way in: a record in any table, a setting, a share."""
    if any(getattr(u, c) is not None for c in SETTING_COLUMNS) or any(getattr(u, c) for c in SETTING_FLAGS):
        return True
    if db.scalar(select(func.count()).select_from(AccountShare).where((AccountShare.owner_id == u.id) | (AccountShare.observer_id == u.id))):
        return True
    for table in Base.metadata.sorted_tables:
        if "user_id" in table.c and table.name not in NOT_DATA_TABLES:
            if db.scalar(select(table.c.user_id).where(table.c.user_id == u.id).limit(1)) is not None:
                return True
    return False


def _mergeable(u: User) -> bool:
    return u.is_active and u.deleted_at is None and u.role == "user" and u.email != DEMO_EMAIL and not demo_account_off(u.email)


def check(db: Session, site: User, tgu: User) -> None:
    """Raises MergeRefused unless the chat's account `tgu` is empty and may be joined to `site`. Data that
    is already in the chat's account stays there: its owner adds an address to it instead (`take_place`)."""
    if site.id == tgu.id or not (_mergeable(site) and _mergeable(tgu)):
        raise MergeRefused("not_allowed")
    if holds_data(db, tgu):
        raise MergeRefused("both_have_data" if holds_data(db, site) else "chat_has_data")


def _lock(db: Session, *people: User) -> None:
    for u in sorted(people, key=lambda x: x.id):  # a fixed order: two merges at once do not wait for each other
        db.execute(select(User.id).where(User.id == u.id).with_for_update())
        db.refresh(u)


def _remove(db: Session, u: User) -> None:
    profile.erase(db, u)  # nothing but the leftovers of sign-in is in it: the check before made sure
    db.flush()
    db.delete(u)
    db.flush()


def merge(db: Session, site: User, tgu: User, chat: int) -> int | None:
    """Removes the empty account of the chat and connects the chat to the site account. Checked again here, in the same
    transaction as the removal. Returns the chat the site account used before, if it was another one. The caller commits."""
    _lock(db, site, tgu)
    check(db, site, tgu)
    consent = (tgu.consent_at, tgu.consent_version)
    old = db.scalar(select(TelegramLink).where(TelegramLink.user_id == site.id))
    old_chat = old.chat_id if old is not None and old.chat_id != chat else None
    db.execute(delete(TelegramPending).where(TelegramPending.user_id == site.id))
    db.execute(delete(TelegramLink).where(TelegramLink.user_id == site.id))
    _remove(db, tgu)
    if site.consent_at is None and consent[0] is not None:
        site.consent_at, site.consent_version = consent
    db.add(TelegramLink(user_id=site.id, chat_id=chat))
    db.flush()
    logs.event("accounts_merged")
    return old_chat


def gives_way(db: Session, u: User, other: User) -> bool:
    """True when `other` is an empty account whose address `u` may take after proving the mailbox."""
    return u.id != other.id and _mergeable(u) and _mergeable(other) and not holds_data(db, other)


def take_place(db: Session, u: User, other: User) -> bool:
    """The owner of the mailbox has proved it: the empty account on that address is removed, with its password and every way
    in, so that `u` can take the address. False when it is not empty (any more). The caller commits."""
    _lock(db, u, other)
    if not gives_way(db, u, other):
        return False
    _remove(db, other)
    logs.event("accounts_merged")
    return True


def only_way_in_is_telegram(db: Session, u: User) -> bool:
    """True for an account that has a Telegram link but nothing else to sign in with: no address of its own, no outside
    sign-in, no passkey. Disconnecting Telegram there would lock the person (and the data) out."""
    if db.scalar(select(TelegramLink.id).where(TelegramLink.user_id == u.id)) is None:
        return False
    if not webapp.has_placeholder(u.email):
        return False
    return (db.scalar(select(UserIdentity.id).where(UserIdentity.user_id == u.id).limit(1)) is None
            and db.scalar(select(PasskeyCredential.id).where(PasskeyCredential.user_id == u.id).limit(1)) is None)
