"""Two accounts of one person become one: the account the person made in Telegram (e-mail `tg-<id>@telegram.invalid`, no
password) and the account made on the site. The bot offers it when a chat that already has an account is connected to
another one (services/telegram_bot.py): the one-time code from the signed-in site proves the first account, the chat
proves the second.

Only an account with no data of its own is ever removed. The one with data stays and takes every way in of the other:
Telegram, an outside sign-in (Google), passkeys, and the address with the password when it has only a placeholder. Two
accounts that both hold data are not merged (the case is written up in docs/account-merge.md): nothing is deleted
and nothing is moved for them."""
from dataclasses import dataclass

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.core import logs
from app.core.config import DEMO_EMAIL, demo_account_off
from app.core.db import Base
from app.models import AccountShare, PasskeyCredential, TelegramLink, TelegramPending, User, UserIdentity
from app.services import profile
from app.services import telegram_webapp as webapp

# Tables with a user_id that do not make an account «not empty»: the ways in (they are moved), the mail and the chat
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
    """Why two accounts cannot be merged: `both_have_data`, `login_clash` (the same outside provider in both) or `not_allowed`."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


@dataclass
class Plan:
    keep: User
    absorb: User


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


def plan(db: Session, first: User, second: User) -> Plan:
    """Which account stays. The one with data; when both are empty, `first` (the one the person is signed in to).
    Raises MergeRefused when the two must stay as they are."""
    if first.id == second.id or not (_mergeable(first) and _mergeable(second)):
        raise MergeRefused("not_allowed")
    first_data, second_data = holds_data(db, first), holds_data(db, second)
    if first_data and second_data:
        raise MergeRefused("both_have_data")
    keep, absorb = (second, first) if second_data else (first, second)
    mine = set(db.scalars(select(UserIdentity.provider).where(UserIdentity.user_id == keep.id)))
    theirs = set(db.scalars(select(UserIdentity.provider).where(UserIdentity.user_id == absorb.id)))
    if mine & theirs:
        raise MergeRefused("login_clash")
    return Plan(keep=keep, absorb=absorb)


def merge(db: Session, first: User, second: User, chat: int) -> tuple[Plan, int | None]:
    """Merges the two accounts and leaves the chat connected to the survivor. Checked again here, in the same transaction
    as the removal. Returns the plan and the chat the survivor used before, if it was another one. The caller commits."""
    for u in sorted((first, second), key=lambda x: x.id):  # a fixed order: two merges at once do not wait for each other
        db.execute(select(User.id).where(User.id == u.id).with_for_update())
        db.refresh(u)
    p = plan(db, first, second)
    keep, absorb = p.keep, p.absorb
    # what the survivor takes from the other account, read before that account is erased
    email, password, proved = absorb.email, absorb.password_hash, absorb.email_verified_at
    take_address = webapp.has_placeholder(keep.email) and not webapp.has_placeholder(email)
    consent = (absorb.consent_at, absorb.consent_version) if keep.consent_at is None else None
    old = db.scalar(select(TelegramLink).where(TelegramLink.user_id == keep.id))
    old_chat = old.chat_id if old is not None and old.chat_id != chat else None
    # the ways in move first: erasing an account erases them
    db.execute(update(UserIdentity).where(UserIdentity.user_id == absorb.id).values(user_id=keep.id))
    db.execute(update(PasskeyCredential).where(PasskeyCredential.user_id == absorb.id).values(user_id=keep.id))
    db.execute(delete(TelegramPending).where(TelegramPending.user_id.in_([keep.id, absorb.id])))
    db.execute(delete(TelegramLink).where(TelegramLink.user_id.in_([keep.id, absorb.id])))
    db.flush()
    profile.erase(db, absorb)  # nothing but the leftovers of sign-in is in it: the check above made sure
    db.flush()
    db.delete(absorb)
    db.flush()
    if take_address:
        keep.email, keep.password_hash, keep.email_verified_at = email, password, proved
    if consent is not None and consent[0] is not None:
        keep.consent_at, keep.consent_version = consent
    db.add(TelegramLink(user_id=keep.id, chat_id=chat))
    db.flush()
    logs.event("accounts_merged")
    return p, old_chat


def only_way_in_is_telegram(db: Session, u: User) -> bool:
    """True for an account that has a Telegram link but nothing else to sign in with: no address of its own, no outside
    sign-in, no passkey. Disconnecting Telegram there would lock the person (and the data) out."""
    if db.scalar(select(TelegramLink.id).where(TelegramLink.user_id == u.id)) is None:
        return False
    if not webapp.has_placeholder(u.email):
        return False
    return (db.scalar(select(UserIdentity.id).where(UserIdentity.user_id == u.id).limit(1)) is None
            and db.scalar(select(PasskeyCredential.id).where(PasskeyCredential.user_id == u.id).limit(1)) is None)
