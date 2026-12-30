"""The person's profile: how it is shown, edited, exported and erased."""
import re
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import Boolean, Date, DateTime, Float, Integer, String, Text, delete, select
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
    EmailToken,
    ForecastRun,
    Goal,
    GoalContribution,
    ImportBatch,
    IncomeAllocation,
    IncomeLink,
    IncomeSource,
    InsightDismissal,
    InsightState,
    ManualDuplicateDismissal,
    McpCall,
    McpToken,
    MerchantAlias,
    MerchantHintDismissal,
    MerchantRule,
    MerchantSub,
    MerchantVote,
    OauthCode,
    Obligation,
    ObligationAmount,
    ObligationLink,
    ObligationMatchRule,
    ObligationPaidMark,
    PasskeyChallenge,
    PasskeyCredential,
    PeoplePrice,
    PlannedPayment,
    PlannedSettlement,
    ProblemCapture,
    ProgressAward,
    PushSubscription,
    ResilienceSnapshot,
    SalarySplit,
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
    SupportThread,
    TelegramCode,
    TelegramLink,
    TelegramPending,
    TelegramSent,
    Transaction,
    TransactionEdit,
    TransferRequest,
    TxSub,
    User,
    UserIdentity,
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
                   phone=u.phone, language=u.language or "ru", avatar=u.avatar, emailVerified=u.email_verified_at is not None)


def onboarded(db: Session, u: User) -> bool:
    """The first-run steps are over: the person said so, or they already have an account or an operation (those steps made it)."""
    return (u.onboarded_at is not None
            or db.scalar(select(Transaction.id).where(Transaction.user_id == u.id).limit(1)) is not None
            or db.scalar(select(Account.id).where(Account.user_id == u.id).limit(1)) is not None)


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
    from app.services import problems, support

    support.forget(db, u)
    problems.forget(db, u)  # the saved files of failed imports are deleted from the disk
    research_share.forget(db, u, commit=False)  # the shared numbers go too; the rows are tied to the person by a key only
    merchant_hints.forget(db, u)  # before the votes are deleted below: the shared registry is rebuilt without them
    db.execute(delete(AccountShare).where((AccountShare.owner_id == u.id) | (AccountShare.observer_id == u.id)))
    for model in (GoalContribution, ObligationAmount, ObligationPaidMark, SavingsMask, IncomeLink, ObligationLink, ObligationMatchRule, IncomeAllocation, SalarySplit, AllocationRule, DailyNeed, AmountRule, AmountOverride, InsightState, ForecastRun,
                  PlannedSettlement, Goal, Dream, PeoplePrice, PlannedPayment, TransactionEdit, ManualDuplicateDismissal, Transaction, TransferRequest, ImportBatch,
                  AccountCheckpoint, StatementLink, Account, MerchantRule, Obligation, IncomeSource, Asset, SavedScenario,
                  InsightDismissal, ResilienceSnapshot, ProgressAward, CategoryPref, MerchantVote, MerchantHintDismissal,
                  UserSubcategory, SubcategoryAnswer, SubcategorySkip, MerchantSub, TxSub, Category, Challenge, PushSubscription, MerchantAlias, SpendGroup, SpendTarget, SubscriptionDecision, SavingsSkip,
                  AssistantMessage, AssistantEvent, ChatTurn, McpCall, McpToken, OauthCode, StoryView, EmailOutbox, EmailToken, UserIdentity, TelegramPending, TelegramCode, TelegramLink, TelegramSent, PasskeyCredential, PasskeyChallenge, ProblemCapture, SupportThread):
        db.execute(delete(model).where(model.user_id == u.id))
    for table in reversed(Base.metadata.sorted_tables):  # a table added later is erased too, never forgotten
        if "user_id" in table.c and table.name != "auth_sessions":
            db.execute(delete(table).where(table.c.user_id == u.id))
    u.planned_income_minor = u.planned_income_set_on = u.essential_expenses_minor = u.essential_set_on = None
    u.work_hours_month, u.planned_income_override, u.essential_override = None, False, False
    u.insight_settings, u.name, u.city, u.timezone = None, "Пользователь", "", "Asia/Almaty"
    u.phone, u.avatar, u.companion_hidden, u.tour_seen_at = None, None, False, None
    u.notifications_read = None
    u.onboarded_at = None
    revoke_sessions(db, u.id)


# a statement waiting for the answer in Telegram and the hash of a link code are not exported
SECRET_COLUMNS = {"users": {"password_hash"}, "passkey_credentials": {"credential_id", "public_key"}, "passkey_challenges": {"challenge"}, "telegram_pending": {"file"}, "telegram_codes": {"code_hash"}, "email_tokens": {"token_hash"}}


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


# ---- loading an export into another account -------------------------------------------------------------------------

TRANSFER_FORMAT = "zapas-export-1"
MAX_TRANSFER_ROWS = 400_000
# Tables with a user_id that are not carried over: the sign-in and what is tied to a device or a messenger (sessions, push
# subscriptions, Telegram, MCP tokens), the mail queue and the assistant's chat (they say things to the old account),
# the person's votes in the shared merchant registry, derived caches (forecast runs, insight states: their keys hold old
# ids), the idempotency keys of transfers. tests/test_data_transfer.py makes every new table choose a side.
NOT_TRANSFERRED = {
    "auth_sessions", "support_threads", "problem_captures", "email_outbox", "assistant_events", "assistant_messages", "chat_turns", "mcp_calls", "mcp_tokens",
    "push_subscriptions", "passkey_credentials", "passkey_challenges", "telegram_codes", "telegram_links", "telegram_pending", "telegram_sent", "email_tokens", "user_identities", "merchant_votes",
    "merchant_hint_dismissals", "manual_duplicate_dismissals", "insight_dismissals", "insight_states", "forecast_runs", "transfer_requests",
}
# columns of `users` that stay the new account's own: sign-in, role, consent, the clock, read marks of the old feed
KEPT_OF_USER = {"id", "email", "password_hash", "role", "is_active", "must_change_password", "created_at", "last_seen_at",
                "consent_at", "consent_version", "notifications_read", "share_category_votes", "email_verified_at", "onboarded_at",
                "came_from"}
# a column that holds the id of a row of another table without a foreign key in the schema
EXTRA_REFS = {
    ("account_checkpoints", "batch_id"): "import_batches", ("statement_links", "batch_id"): "import_batches",
    ("transaction_edits", "transaction_id"): "transactions", ("income_allocations", "transaction_id"): "transactions",
    ("goal_contributions", "transaction_id"): "transactions", ("tx_subs", "tx_id"): "transactions",
    ("obligation_links", "rule_id"): "obligation_match_rules",
}
TARGET_TABLES = {"obligation": "obligations", "planned": "planned_payments"}  # amount_rules / amount_overrides by target_type
# a column that holds a category id: the person's own categories get new ids, built-in ones keep theirs
CATEGORY_COLUMNS = {("challenges", "category_id"), ("obligations", "category_id"), ("user_subcategories", "category_key"),
                    ("subcategory_answers", "category_key"), ("subcategory_skips", "category_key")}
TRANSFER_GROUPS = {
    "accounts": {"accounts", "account_checkpoints", "statement_links", "import_batches"},
    "transactions": {"transactions", "transaction_edits", "tx_subs", "merchant_subs", "savings_masks"},
    "payments": {"obligations", "obligation_amounts", "obligation_links", "obligation_match_rules", "obligation_paid_marks",
                 "income_sources", "income_links", "planned_payments", "planned_settlements", "amount_rules",
                 "amount_overrides", "daily_needs", "allocation_rules", "income_allocations", "salary_splits"},
    "goals": {"goals", "goal_contributions", "dreams"},
}


class _Dangling(Exception):
    """A row points at a row that is not in the file: the row is left out."""


def _transfer_tables() -> list:
    """The tables to carry, parents before children."""
    from graphlib import TopologicalSorter

    tables = {t.name: t for t in Base.metadata.sorted_tables if "user_id" in t.c and t.name not in NOT_TRANSFERRED and t.name != "users"}
    deps: dict[str, set[str]] = {n: set() for n in tables}
    for n, t in tables.items():
        for c in t.c:
            for fk in c.foreign_keys:
                if fk.column.table.name in tables and fk.column.table.name != n:
                    deps[n].add(fk.column.table.name)
            if (n, c.name) in EXTRA_REFS:
                deps[n].add(EXTRA_REFS[(n, c.name)])
            if (n, c.name) in CATEGORY_COLUMNS:
                deps[n].add("categories")
    deps["amount_rules"] |= {"obligations", "planned_payments"}
    deps["amount_overrides"] |= {"obligations", "planned_payments"}
    deps["income_allocations"] |= {"goals"}
    deps["salary_splits"] |= {"goals", "planned_payments"}
    deps["daily_needs"] |= {"obligations", "planned_payments"}
    return [tables[n] for n in TopologicalSorter(deps).static_order()]


def _referenced() -> set[str]:
    """Tables whose new ids the other rows need."""
    out = {"categories", "obligations", "planned_payments", "goals"}
    for t in Base.metadata.tables.values():
        for c in t.c:
            out |= {fk.column.table.name for fk in c.foreign_keys}
    return (out | set(EXTRA_REFS.values())) - {"users"}


def _typed(table, row: dict) -> dict:
    """The values of one exported row as the columns want them (dates come as text)."""
    out = {}
    for k, v in row.items():
        c = table.c.get(k)
        if c is None:
            continue
        if isinstance(v, str) and isinstance(c.type, (Date, DateTime)):
            try:
                v = datetime.fromisoformat(v) if isinstance(c.type, DateTime) else date.fromisoformat(v[:10])
            except ValueError:
                raise ApiError(422, "В файле есть дата, которую не удалось прочитать") from None
        elif v is not None and not _fits(c.type, v):
            raise ApiError(422, f"Файл не подходит: в поле «{k}» значение другого вида")
        out[k] = v
    return out


def _fits(kind, v) -> bool:
    """A value of the kind the column holds (SQLite takes anything, PostgreSQL would refuse it half way)."""
    if isinstance(kind, Boolean):
        return isinstance(v, bool)
    if isinstance(kind, Integer):
        return isinstance(v, int) and not isinstance(v, bool)
    if isinstance(kind, Float):
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    if isinstance(kind, (String, Text)):
        return isinstance(v, str)
    return True


def _read_export(body) -> tuple[dict, int | None]:
    """The file, checked: our format, the tables as lists of rows. Returns the tables and the old account's id."""
    if not isinstance(body, dict) or body.get("format") != TRANSFER_FORMAT:
        raise ApiError(422, "Это не файл выгрузки Baiyz или его версия не поддерживается")
    tables = body.get("tables")
    if not isinstance(tables, dict) or not all(isinstance(v, list) and all(isinstance(r, dict) for r in v) for v in tables.values()):
        raise ApiError(422, "Файл повреждён: таблицы записаны неверно")
    if sum(len(v) for v in tables.values()) > MAX_TRANSFER_ROWS:
        raise ApiError(422, "В файле слишком много записей")
    users = tables.get("users") or []
    old = users[0].get("id") if users else None
    return tables, old if isinstance(old, int) else None


def transfer_blocker(db: Session, u: User) -> str | None:
    """Why this account cannot take a file: it already has accounts or operations."""
    if db.scalar(select(Account.id).where(Account.user_id == u.id).limit(1)) is not None \
            or db.scalar(select(Transaction.id).where(Transaction.user_id == u.id).limit(1)) is not None:
        return "В этом аккаунте уже есть счета или операции. Загрузить файл можно только в пустой аккаунт."
    return None


def _group(name: str) -> str:
    return next((g for g, names in TRANSFER_GROUPS.items() if name in names), "other")


def load_export(db: Session, u: User, body, *, commit: bool) -> dict:
    """Put the rows of an export into the (empty) account `u`, with new ids and `u` as the owner. All or nothing: any
    failure rolls the whole thing back. With commit=False it only reports what would be carried and rolls back."""
    import uuid

    from sqlalchemy.exc import SQLAlchemyError

    if why := transfer_blocker(db, u):
        raise ApiError(409, why)
    file, old_uid = _read_export(body)
    tables = _transfer_tables()
    maps: dict[str, dict] = {t.name: {} for t in tables}
    need_map, counts, skipped = _referenced(), {"accounts": 0, "transactions": 0, "payments": 0, "goals": 0, "other": 0}, 0
    try:
        for t in reversed(tables):  # what the first steps of the app left (needs, prefs...) is replaced by the file
            db.execute(delete(t).where(t.c.user_id == u.id))
        for t in tables:
            rows = [r for r in file.get(t.name, []) if (old_uid is None or r.get("user_id") in (None, old_uid))]
            if t.name == "categories":
                for r in rows:
                    old = str(r.get("id"))
                    tail = old.split("-", 1)[1] if old_uid is not None and old.startswith(f"u{old_uid}-") else uuid.uuid4().hex[:10]
                    maps["categories"][old] = f"u{u.id}-{tail}"
            ids, params = [], []
            if t.name == "transactions":
                rows = sorted(rows, key=lambda r: r.get("id") or 0)  # the order the statements were read in
            seen_keys: dict = {}
            for r in rows:
                try:
                    p = _typed(t, r)
                    p["user_id"] = u.id
                    if t.name == "categories":
                        p["id"] = maps["categories"][str(r.get("id"))]
                    for c in t.c:
                        _relink(t, c, p, maps)
                    _relink_json(t.name, p, maps)
                    if t.name == "transactions":
                        _rekey(r, old_uid, p, seen_keys)
                except _Dangling:
                    skipped += 1
                    continue
                single_id = t.c.get("id") is not None and isinstance(t.c.id.type, Integer) and t.c.id.primary_key
                ids.append(r.get("id"))
                if single_id:
                    p.pop("id", None)
                params.append(p)
            if not params:
                continue
            if t.name in need_map and t.c.get("id") is not None and isinstance(t.c.id.type, Integer):
                new = []
                for i in range(0, len(params), 1000):
                    new += [x[0] for x in db.execute(t.insert().returning(t.c.id, sort_by_parameter_order=True), params[i:i + 1000])]
                maps[t.name] = dict(zip(ids, new, strict=True))
            else:
                for i in range(0, len(params), 1000):
                    db.execute(t.insert(), params[i:i + 1000])
            counts[_group(t.name)] += len(params)
        users = file.get("users") or []
        if users:
            for k, v in _typed(User.__table__, users[0]).items():
                if k not in KEPT_OF_USER:
                    setattr(u, k, v)
        db.flush()
    except ApiError:
        _undo(db, u)
        raise
    except (SQLAlchemyError, ValueError, TypeError, KeyError, AttributeError):
        _undo(db, u)
        raise ApiError(422, "Файл не подходит: данные в нём не сходятся между собой") from None
    if commit:
        db.commit()
    else:
        _undo(db, u)
    return {**counts, "skipped": skipped}


def _undo(db: Session, u: User) -> None:
    db.rollback()
    db.refresh(u)  # the request still reads the person (journal, cache) after the answer is made


def _relink(t, c, p: dict, maps: dict) -> None:
    """Replace the old id in column `c` of the row `p` by the new one."""
    name = c.name
    if name not in p or p[name] is None:
        return
    target = EXTRA_REFS.get((t.name, name))
    for fk in c.foreign_keys:
        target = fk.column.table.name
    if t.name in ("amount_rules", "amount_overrides") and name == "target_id":
        target = TARGET_TABLES.get(p.get("target_type"))
        if target is None:
            raise _Dangling
    if target == "users" or target is None and (t.name, name) not in CATEGORY_COLUMNS:
        return
    if target == "categories" or (t.name, name) in CATEGORY_COLUMNS:
        p[name] = maps["categories"].get(p[name], p[name])  # a built-in category keeps its id
        return
    new = maps.get(target, {}).get(p[name])
    if new is None:
        if c.nullable:
            p[name] = None
            return
        raise _Dangling
    p[name] = new


def _rekey(r: dict, old_uid: int | None, p: dict, seen: dict) -> None:
    """The protection against loading a statement twice (`Transaction.dedup_key`) holds the account's id. Recompute it
    for the new ids, with the algorithm of the import (services/imports.dedup_key), so the same statement loaded into
    the new account adds no copies. The statement's own document number is not stored, so a key made from it cannot be
    recomputed: it is found only when the old key is reproduced from what is stored, otherwise it stays as it was."""
    from types import SimpleNamespace

    from app.services.imports import dedup_key

    key, old_acc, new_acc = r.get("dedup_key"), r.get("account_id"), p.get("account_id")
    if old_uid is None or not key or key.startswith("manual-") or old_acc is None or new_acc is None or not isinstance(r.get("booked_on"), str):
        return
    day, amount, merchant = date.fromisoformat(r["booked_on"][:10]), r["amount_minor"], r["merchant"]
    n = seen[(r.get("batch_id"), day, amount, merchant)] = seen.get((r.get("batch_id"), day, amount, merchant), -1) + 1
    for what in {(None, merchant), (r.get("deal_ref"), merchant)}:
        row = SimpleNamespace(ref=what[0], booked_on=day, amount_minor=amount, merchant=merchant)
        for seq in (n, 0, 1, 2, 3):
            if dedup_key(old_uid, old_acc, row, seq) == key:
                p["dedup_key"] = dedup_key(p["user_id"], new_acc, row, seq)
                return


def _relink_json(table: str, p: dict, maps: dict) -> None:
    """Ids that live inside a text or JSON field."""
    import re

    if table == "daily_needs" and p.get("covered_by"):
        m = re.fullmatch(r"(ob|pl)_(\d+)", p["covered_by"])
        new = maps.get("obligations" if m and m[1] == "ob" else "planned_payments", {}).get(int(m[2])) if m else None
        p["covered_by"] = f"{m[1]}_{new}" if new else None
    if table == "income_allocations":
        items = []
        for it in p.get("items") or []:
            if isinstance(it, dict) and it.get("type") == "goal":
                new = maps["goals"].get(int(it["id"])) if str(it.get("id")).isdigit() else None
                if new is None:
                    continue
                it = {**it, "id": str(new)}
            items.append(it)
        p["items"] = items
    if table == "salary_splits":
        items = []
        for it in p.get("items") or []:
            if isinstance(it, dict) and it.get("type") in ("goal", "planned"):
                refs = maps["goals"] if it["type"] == "goal" else maps.get("planned_payments", {})
                new = refs.get(int(it["id"])) if str(it.get("id")).isdigit() else None
                if new is None:
                    continue
                it = {**it, "id": str(new), "key": f"{it['type']}:{new}"}
            items.append(it)
        p["items"] = items
