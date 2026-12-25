"""The person's profile: how it is shown, edited, exported and erased."""
import re
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import pinned_today
from app.core.db import Base
from app.core.errors import ApiError
from app.core.money import to_major, to_minor
from app.core.security import revoke_sessions
from app.insights.snapshot import Snapshot
from app.models import (
    Account,
    AccountCheckpoint,
    AccountShare,
    AllocationRule,
    AmountOverride,
    AmountRule,
    Asset,
    AssistantEvent,
    AssistantMessage,
    Category,
    CategoryPref,
    Challenge,
    ChatTurn,
    DailyNeed,
    Dream,
    EmailOutbox,
    ForecastRun,
    Goal,
    GoalContribution,
    ImportBatch,
    IncomeAllocation,
    IncomeLink,
    IncomeSource,
    InsightDismissal,
    InsightState,
    McpCall,
    McpToken,
    MerchantAlias,
    MerchantHintDismissal,
    MerchantRule,
    MerchantSub,
    MerchantVote,
    Obligation,
    ObligationAmount,
    ObligationLink,
    ObligationMatchRule,
    ObligationPaidMark,
    PeoplePrice,
    PlannedPayment,
    PlannedSettlement,
    ProgressAward,
    PushSubscription,
    ResilienceSnapshot,
    SavedScenario,
    SavingsMask,
    SavingsSkip,
    SpendGroup,
    SpendTarget,
    StatementLink,
    StoryView,
    SubcategoryAnswer,
    SubcategorySkip,
    SubscriptionDecision,
    TelegramCode,
    TelegramLink,
    TelegramPending,
    TelegramSent,
    Transaction,
    TransactionEdit,
    TransferRequest,
    TxSub,
    User,
    UserSubcategory,
)
from app.schemas import ProfilePatch, UserOut
from app.services import basis, merchant_hints, research_share


def _major(minor: int | None):
    return None if minor is None else to_major(minor)


def user_out(db: Session, u: User) -> UserOut:
    """Plan fields are the effective values: automatic ones when they can be computed, see services/basis.py."""
    snap = Snapshot(db, u)
    return UserOut(id=str(u.id), email=u.email, name=u.name, city=u.city, timezone=u.timezone or "Asia/Almaty",
                   pinnedToday=p.isoformat() if (p := pinned_today(u)) else None,
                   plannedIncome=_major(basis.income(snap)["valueMinor"]), essentialExpenses=_major(snap.essential_minor),
                   workHours=u.work_hours_month, dependents=u.dependents, indexPayments=bool(u.index_payments), indexIncome=bool(u.index_income), role=u.role, mustChangePassword=bool(u.must_change_password),
                   consentAt=u.consent_at.isoformat() if u.consent_at else None, consentVersion=u.consent_version,
                   tourDone=u.tour_seen_at is not None, shareCategoryVotes=bool(u.share_category_votes),
                   phone=u.phone, language=u.language or "ru", avatar=u.avatar)


def onboarded(db: Session, u: User) -> bool:
    return db.scalar(select(Transaction.id).where(Transaction.user_id == u.id).limit(1)) is not None


def update(db: Session, u: User, body: ProfilePatch) -> UserOut:
    sent = body.model_fields_set
    if body.name:
        u.name = body.name.strip()
    if body.city:
        u.city = body.city.strip()
    if body.timezone:
        try:
            ZoneInfo(body.timezone)
        except (ZoneInfoNotFoundError, ValueError):
            raise ApiError(422, f"Неизвестный часовой пояс: {body.timezone}") from None
        u.timezone = body.timezone
    # plan fields: sent null = back to the automatic value, not sent = unchanged
    # a value typed while the automatic one exists overrides it; otherwise it only fills the gap until it can be computed
    snap = Snapshot(db, u)
    if "plannedIncome" in sent:
        v = body.plannedIncome
        u.planned_income_minor = None if v is None else to_minor(v)
        u.planned_income_override = v is not None and bool(snap.confirmed_incomes)
        u.planned_income_set_on = None if v is None else snap.as_of
    if "essentialExpenses" in sent:
        v = body.essentialExpenses
        auto = snap.essential.auto_minor is not None and snap.essential.everyday_known
        u.essential_expenses_minor = None if v is None else to_minor(v)
        u.essential_override = v is not None and auto
        u.essential_set_on = None if v is None else snap.as_of
    if "workHours" in sent:
        u.work_hours_month = body.workHours
    if "dependents" in sent:
        u.dependents = body.dependents
    for field, attr in (("indexPayments", "index_payments"), ("indexIncome", "index_income")):
        if field in sent:
            setattr(u, attr, bool(getattr(body, field)))
    if "phone" in sent:
        phone = (body.phone or "").strip()
        if phone and not re.fullmatch(r"\+?[0-9 ()\-]{6,24}", phone):
            raise ApiError(422, "Телефон: только цифры, пробелы, скобки и дефис, например +7 700 123 45 67")
        u.phone = phone or None
    if body.tourDone and u.tour_seen_at is None:
        u.tour_seen_at = datetime.now(timezone.utc)
    if body.language:
        u.language = body.language
    if "avatar" in sent:
        if body.avatar and not re.fullmatch(r"data:image/(png|jpeg|webp);base64,[A-Za-z0-9+/=]+", body.avatar):
            raise ApiError(422, "Аватар: PNG, JPEG или WebP")
        u.avatar = body.avatar or None
    if body.shareCategoryVotes is not None and body.shareCategoryVotes != u.share_category_votes:
        u.share_category_votes = body.shareCategoryVotes
        if not body.shareCategoryVotes:
            merchant_hints.forget(db, u)  # switched off: the votes leave the shared registry at once
    db.commit()
    return user_out(db, u)


def erase(db: Session, u: User) -> None:
    research_share.forget(db, u, commit=False)  # the shared numbers go too; the rows are tied to the person by a key only
    merchant_hints.forget(db, u)  # before the votes are deleted below: the shared registry is rebuilt without them
    db.execute(delete(AccountShare).where((AccountShare.owner_id == u.id) | (AccountShare.observer_id == u.id)))
    for model in (GoalContribution, ObligationAmount, ObligationPaidMark, SavingsMask, IncomeLink, ObligationLink, ObligationMatchRule, IncomeAllocation, AllocationRule, DailyNeed, AmountRule, AmountOverride, InsightState, ForecastRun,
                  PlannedSettlement, Goal, Dream, PeoplePrice, PlannedPayment, TransactionEdit, Transaction, TransferRequest, ImportBatch,
                  AccountCheckpoint, StatementLink, Account, MerchantRule, Obligation, IncomeSource, Asset, SavedScenario,
                  InsightDismissal, ResilienceSnapshot, ProgressAward, CategoryPref, MerchantVote, MerchantHintDismissal,
                  UserSubcategory, SubcategoryAnswer, SubcategorySkip, MerchantSub, TxSub, Category, Challenge, PushSubscription, MerchantAlias, SpendGroup, SpendTarget, SubscriptionDecision, SavingsSkip,
                  AssistantMessage, AssistantEvent, ChatTurn, McpCall, McpToken, StoryView, EmailOutbox, TelegramPending, TelegramCode, TelegramLink, TelegramSent):
        db.execute(delete(model).where(model.user_id == u.id))
    for table in reversed(Base.metadata.sorted_tables):  # a table added later is erased too, never forgotten
        if "user_id" in table.c and table.name != "auth_sessions":
            db.execute(delete(table).where(table.c.user_id == u.id))
    u.planned_income_minor = u.planned_income_set_on = u.essential_expenses_minor = u.essential_set_on = None
    u.work_hours_month, u.planned_income_override, u.essential_override = None, False, False
    u.insight_settings, u.name, u.city, u.timezone = None, "Пользователь", "", "Asia/Almaty"
    u.phone, u.avatar, u.companion_hidden, u.tour_seen_at = None, None, False, None
    u.notifications_read = None
    revoke_sessions(db, u.id)


# a statement waiting for the answer in Telegram and the hash of a link code are not exported
SECRET_COLUMNS = {"users": {"password_hash"}, "telegram_pending": {"file"}, "telegram_codes": {"code_hash"}}


def _plain(v):
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    return v


def export(db: Session, u: User) -> dict:
    """Every table that has the person's user_id, without the password hash; money in minor units, as stored."""
    out: dict = {"exportedAt": datetime.now(timezone.utc).isoformat(), "format": "zapas-export-1", "tables": {}}
    for table in Base.metadata.sorted_tables:
        if table.name == "users":
            cond = table.c.id == u.id
        elif table.name == "auth_sessions":
            continue
        elif "user_id" in table.c:
            cond = table.c.user_id == u.id
        elif table.name == "account_shares":
            cond = (table.c.owner_id == u.id) | (table.c.observer_id == u.id)
        else:
            continue
        hidden = SECRET_COLUMNS.get(table.name, set())
        rows = db.execute(select(table).where(cond)).mappings().all()
        out["tables"][table.name] = [{k: _plain(v) for k, v in r.items() if k not in hidden} for r in rows]
    out["tables"]["research_rows"] = [research_share.public(r) for r in research_share.rows_of(db, u)]
    return out
