"""Data model (see docs/architecture.md section 3). Money columns are integer minor units."""
from datetime import date, datetime, timezone

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
    text,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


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
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    # access: admin | operator | user | observer (see core/roles.py); blocked users cannot sign in
    role: Mapped[str] = mapped_column(String(12), default="user", server_default="user")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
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
    share_category_votes: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())


class Account(Base):
    __tablename__ = "accounts"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    bank: Mapped[str] = mapped_column(String(80))
    name: Mapped[str] = mapped_column(String(120))
    currency: Mapped[str] = mapped_column(String(3), default="KZT")
    balance_minor: Mapped[int] = mapped_column(BigInteger, default=0)
    kind: Mapped[str | None] = mapped_column(String(20), nullable=True)  # current | savings | deposit | cash; NULL = not set
    # availability: money until `frozen_until` is the user's (counts in capital) but not available (not in the liquid
    # pool, Safe-to-Spend or reserve days). frozen_minor = the blocked part; NULL with a date = the whole balance.
    # stable link to bank statements, independent of the display name: "<bank>|*1234" (last digits of the card or
    # account number from the statement header, never the full number) or "<bank>|name:<header name>" when the
    # header has no number. number_mask keeps only the last 4 digits.
    statement_key: Mapped[str | None] = mapped_column(String(160), nullable=True, index=True)
    number_mask: Mapped[str | None] = mapped_column(String(8), nullable=True)
    frozen_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    frozen_minor: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    interest_rate: Mapped[float | None] = mapped_column(Float, nullable=True)  # % a year, for information
    # a credit card: the limit the bank shows inside the balance, in the account currency. It is the bank's money: what
    # the user owns is the balance over it, what is missing under it is a debt (services/accounts.own_minor)
    credit_limit_minor: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    early_withdrawal: Mapped[str | None] = mapped_column(String(20), nullable=True)  # yes | no | lose_interest
    # true for every account now: added by hand or created by an import (imports confirm at once since 2026-12-12)
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # transfers into this savings or deposit account count as spending
    count_topups: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # What a deposit is for is said by two things only: the type «накопительный» (kind "savings") and a goal linked to
    # the account (Goal.account_id); see services/accounts.py. The old flag «для целей» (column accounts.for_goals)
    # is gone from the model; an old database keeps the column, `core/migrate.retire_for_goals` turns its marks into
    # the type or the goal link once.


class StatementLink(Base):
    """The person's own answer to «which account does this statement go to»: the key of a statement (bank and last digits
    of the card, or the header name; never a full number) -> one of their accounts. Kept per user and currency. It wins
    over the automatic match, so one answer is enough for every later statement of the same card."""
    __tablename__ = "statement_links"
    __table_args__ = (UniqueConstraint("user_id", "statement_key", "currency", name="uq_statement_link"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    statement_key: Mapped[str] = mapped_column(String(160))
    currency: Mapped[str] = mapped_column(String(3), default="")
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    batch_id: Mapped[int | None] = mapped_column(Integer, nullable=True)  # the import that made it: undoing it takes it back
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AuthSession(Base):
    """A signed-in session: a token works only while its row is here and not revoked."""
    __tablename__ = "auth_sessions"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    device: Mapped[str | None] = mapped_column(String(120), nullable=True)  # short "Browser · system" label for the list of sessions
    # set when an administrator works in this person's account: the id of that administrator
    impersonator_id: Mapped[int | None] = mapped_column(Integer, nullable=True)


class RateCounter(Base):
    __tablename__ = "rate_counters"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    hits: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class TransferRequest(Base):
    """One row per transfer command: the unique key makes a concurrent repeat impossible."""
    __tablename__ = "transfer_requests"
    __table_args__ = (UniqueConstraint("user_id", "request_id", name="uq_transfer_request"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    request_id: Mapped[str] = mapped_column(String(40))
    body_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AccountCheckpoint(Base):
    """A known balance on a date: entered by the user or taken from a statement header (closing balance).
    The account balance is the latest checkpoint, never a sum of operations (FR-12)."""
    __tablename__ = "account_checkpoints"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    balance_minor: Mapped[int] = mapped_column(BigInteger)
    as_of: Mapped[date] = mapped_column(Date)
    source: Mapped[str] = mapped_column(String(20), default="manual")  # manual | statement
    # the import that brought this balance (statement only): undoing the import takes it away (services/import_undo.py).
    # A plain integer, not a foreign key: deleting an account deletes its checkpoints and imports in any order.
    batch_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class FxRate(Base):
    """Latest official rate per currency: tenge for 1 unit (nationalbank.kz). rate_date is the NBK publication date,
    fetched_at the moment it was received; source 'demo-seed' means no official rate was received yet."""
    __tablename__ = "fx_rates"
    currency: Mapped[str] = mapped_column(String(3), primary_key=True)
    rate: Mapped[float] = mapped_column(Float)
    rate_date: Mapped[date] = mapped_column(Date)
    fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source: Mapped[str] = mapped_column(String(20), default="nbk")


class FxRateHistory(Base):
    """One official rate per currency and publication date, kept for revaluation of foreign-currency accounts."""
    __tablename__ = "fx_rate_history"
    __table_args__ = (UniqueConstraint("currency", "rate_date", name="uq_fx_history"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    currency: Mapped[str] = mapped_column(String(3), index=True)
    rate_date: Mapped[date] = mapped_column(Date)
    rate: Mapped[float] = mapped_column(Float)


class Category(Base):
    """Built-in categories (no owner) and the user's own ones. `cpi_group` links a category to a CPI series,
    `fx_sensitivity` is the share of the category price that follows the exchange rate (expert estimate, see
    docs/decisions.md)."""
    __tablename__ = "categories"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    color: Mapped[str] = mapped_column(String(20))
    cpi_group: Mapped[str | None] = mapped_column(String(40), nullable=True)
    fx_sensitivity: Mapped[float] = mapped_column(Float, default=0.0)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)


class CategoryPref(Base):
    """What one user changed about a category: their own name for it, or that it is not offered in lists."""
    __tablename__ = "category_prefs"
    __table_args__ = (UniqueConstraint("user_id", "category_id", name="uq_category_pref"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    category_id: Mapped[str] = mapped_column(ForeignKey("categories.id"))
    name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    hidden: Mapped[bool] = mapped_column(Boolean, default=False)
    position: Mapped[int | None] = mapped_column(Integer, nullable=True)  # the user's own order in lists; NULL = catalogue order
    # necessary (True) or by choice (False) for the spending strategies; NULL = the default (catalog.ESSENTIAL)
    essential: Mapped[bool | None] = mapped_column(Boolean, nullable=True)


class ImportBatch(Base):
    __tablename__ = "import_batches"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    bank: Mapped[str] = mapped_column(String(80))
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"), nullable=True)
    source: Mapped[str] = mapped_column(String(20), default="synthetic")  # synthetic | pdf
    status: Mapped[str] = mapped_column(String(20), default="done")
    parsed: Mapped[int] = mapped_column(Integer, default=0)
    needs_review: Mapped[int] = mapped_column(Integer, default=0)
    period_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    period_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    # rows of the statement that could not be imported (a bad date or amount) and rows already loaded before
    skipped: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    duplicates: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    warnings: Mapped[list | None] = mapped_column(JSON, nullable=True)  # the import report, at most 50 lines
    # what this import did to its account, so that undoing it puts the account back (services/import_undo.py):
    # {"created": true}, {"key": <statement key before>, "mask": <number mask before>} or {} (nothing changed);
    # NULL = an import made before this was recorded (import_undo.legacy)
    account_before: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (UniqueConstraint("user_id", "dedup_key", name="uq_tx_dedup"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    # NULL = the operation has no account: its account was deleted and the user kept the history (see
    # DELETE /accounts/{id}). Such an operation is history only: it is in no balance, and a person can attach it later.
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"), nullable=True, index=True)
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("import_batches.id"), nullable=True)
    booked_on: Mapped[date] = mapped_column(Date, index=True)
    amount_minor: Mapped[int] = mapped_column(BigInteger)  # negative = expense
    currency: Mapped[str] = mapped_column(String(3), default="KZT")
    merchant: Mapped[str] = mapped_column(String(200))
    category_id: Mapped[str] = mapped_column(ForeignKey("categories.id"))
    category_source: Mapped[str] = mapped_column(String(10), default="rule")  # rule | model | user
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False)
    # why the operation is in the review queue: "unknown" | "ambiguous:<category>,<category>..." (engine/categorization)
    review_reason: Mapped[str | None] = mapped_column(String(120), nullable=True)
    internal: Mapped[bool] = mapped_column(Boolean, default=False)
    # The user's own decision about the operation type. It overrides the imported `internal` flag and the
    # amount sign; the imported original is kept untouched (FR-10, FR-17).
    user_kind: Mapped[str | None] = mapped_column(String(30), nullable=True)
    # import = from a bank statement (only type and category may be changed), manual = entered by the user
    source: Mapped[str] = mapped_column(String(10), default="import", server_default="import")
    # user corrections over an imported operation (NULL = keep the imported value)
    user_amount_minor: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    user_booked_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    user_note: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # cancelled by the user: kept for history, excluded from every calculation
    voided: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # a big one-off expense by the user's word (treatment, repairs): the money is spent, but it is not a habit
    unplanned: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # a big one-off income: True = the user wants all of it in the daily limit, otherwise a part waits for a decision
    windfall_include: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # both legs of a move between the user's own accounts share this id (manual transfer or confirmed pair)
    transfer_group: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    # id of a currency conversion (request number and rate), the same on both of its legs
    deal_ref: Mapped[str | None] = mapped_column(String(80), nullable=True)
    dedup_key: Mapped[str] = mapped_column(String(64))
    # a top-up of savings the user's rules count as spending (derived, app/services/savings.py)
    savings_topup: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    savings_optout: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())  # the user typed it by hand


class SavingsMask(Base):
    """Operations whose description matches are top-ups of savings and count as spending."""
    __tablename__ = "savings_masks"
    __table_args__ = (UniqueConstraint("user_id", "pattern_key", name="uq_savings_mask"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    pattern: Mapped[str] = mapped_column(String(200))
    pattern_key: Mapped[str] = mapped_column(String(400))


class MerchantRule(Base):
    __tablename__ = "merchant_rules"
    __table_args__ = (UniqueConstraint("user_id", "merchant", name="uq_rule"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    merchant: Mapped[str] = mapped_column(String(200))
    category_id: Mapped[str] = mapped_column(ForeignKey("categories.id"))
    kind: Mapped[str | None] = mapped_column(String(30), nullable=True)  # operation type for future imports


class MerchantVote(Base):
    """A person's vote for the category of a merchant: their own data, like a rule (services/merchant_hints.py).
    One row per person and merchant; the shared registry is rebuilt from these rows."""
    __tablename__ = "merchant_votes"
    __table_args__ = (UniqueConstraint("user_id", "key", name="uq_merchant_vote"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    key: Mapped[str] = mapped_column(String(120), index=True)  # merchant_hints.key: normalized, never the raw text
    category_id: Mapped[str] = mapped_column(String(40))
    weight_milli: Mapped[int] = mapped_column(Integer, default=1000)  # 0 = over the daily limit
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class MerchantRegistry(Base):
    """The shared registry: merchant -> category -> how many people (weighted) chose it. No user, amount or date:
    tests/test_merchant_hints.py checks the columns. Written only by merchant_hints.rebuild."""
    __tablename__ = "merchant_registry"
    key: Mapped[str] = mapped_column(String(120), primary_key=True)
    category_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    weight_milli: Mapped[int] = mapped_column(Integer)
    voters: Mapped[int] = mapped_column(Integer)


class MerchantAdminRule(Base):
    """The administrator's decision for a merchant of the shared registry: the default category (decision "set") or
    "the default is right" (decision "keep", category_id = the default then). Shared like the registry: no person, amount
    or date (services/merchant_hints.py, routers/merchant_defaults.py)."""
    __tablename__ = "merchant_admin_rules"
    key: Mapped[str] = mapped_column(String(120), primary_key=True)
    category_id: Mapped[str] = mapped_column(String(40))
    decision: Mapped[str] = mapped_column(String(8), default="set")  # set | keep
    decided_by: Mapped[int | None] = mapped_column(Integer, nullable=True)  # administrator id, no FK: never blocks erasure
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class MerchantHintDismissal(Base):
    """The person's answer to the registry hint for a merchant: «Не то» (accepted = false, the hint is not shown
    again) or «Принять» (accepted = true, category_id = the hinted category: choosing it is not the person's own vote,
    the registry does not feed itself)."""
    __tablename__ = "merchant_hint_dismissals"
    __table_args__ = (UniqueConstraint("user_id", "key", name="uq_hint_dismissal"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    key: Mapped[str] = mapped_column(String(120))
    accepted: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    category_id: Mapped[str | None] = mapped_column(String(40), nullable=True)


def season_factor(season: list | None, month: str) -> float:
    """The multiplier of a calendar month ("YYYY-MM") in a seasonal profile; 1 without one."""
    return 1.0 if not season else float(season[int(month[5:7]) - 1])


class Window:
    """A plan item that lasts from `starts_at` to `ends_at` (YYYY-MM, both included; NULL = open) and may differ by the
    calendar month (`season`: 12 multipliers of the entered amount, January first; NULL = the same every month)."""

    def active_in(self, month: str) -> bool:
        return (self.starts_at is None or month >= self.starts_at) and (self.ends_at is None or month <= self.ends_at)

    def factor(self, month: str) -> float:
        return season_factor(self.season, month)

    def pays_in(self, month: str) -> bool:
        return self.active_in(month) and self.factor(month) > 0

    @property
    def varies(self) -> bool:
        return bool(self.season or self.starts_at or self.ends_at)


class Obligation(Window, Base):
    __tablename__ = "obligations"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(20))  # credit | installment | rent | subscription | utility | tax | education | savings | alimony | private
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    day_of_month: Mapped[int] = mapped_column(Integer)
    ends_at: Mapped[str | None] = mapped_column(String(7), nullable=True)  # YYYY-MM
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    detected: Mapped[bool] = mapped_column(Boolean, default=False)
    rejected: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    category_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    debt_left_minor: Mapped[int | None] = mapped_column(BigInteger, nullable=True)  # remaining loan, if known
    # loans (services/loans.py): the day the debt above was true; payments after it lower the debt left
    debt_left_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    principal_minor: Mapped[int | None] = mapped_column(BigInteger, nullable=True)  # the amount borrowed, if known
    interest_rate: Mapped[float | None] = mapped_column(Float, nullable=True)  # yearly percent, typed by the user
    # from the bank's debt certificate (services/debt_certificate.py): its day, the overdue debt on it (0 = none) and
    # the contract it speaks about, without the person's data («2025-03-14|Кредит на Покупки|300000», «*1234»)
    certificate_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    overdue_minor: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    contract_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)
    late_fee_minor: Mapped[int | None] = mapped_column(BigInteger, nullable=True)  # fixed fine for a missed payment; NULL = not stated
    late_rate_day: Mapped[float | None] = mapped_column(Float, nullable=True)  # penalty, % of the payment per day overdue; NULL = not stated
    # the user's own place of the payment when the money does not cover all (1 first .. 5 last); NULL = by its kind
    limit_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    starts_at: Mapped[str | None] = mapped_column(String(7), nullable=True)  # YYYY-MM; NULL = it was always there
    # utilities only: the parts of the payment, [{"name": str, "amount_minor": int}]; amount_minor is their sum.
    # NULL = one amount without a breakdown (every payment saved before the breakdown existed).
    sub_items: Mapped[list | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    # the currency of every amount of the payment (and of the debt left); tenge unless the payment is in another currency.
    # Calculations read it in tenge at the latest official rate (app/services/fx.py)
    currency: Mapped[str] = mapped_column(String(3), default="KZT", server_default="KZT")
    # the last day of the month the payment may still be made (a day on or before `day_of_month` is in the next month);
    # NULL = on its day. The limit still counts the payment on its day: paying early is better
    pay_until: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # savings only: the user's own account the payment tops up (a housing savings deposit). Money put into it in a
    # month pays the month (services/matching.paid_by_month); it is a move of the owner's money, not spending.
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"), nullable=True, index=True)
    # the amount was guessed from irregular top-ups: the user is asked to check it before confirming
    amount_estimated: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # changes of the amount from a month on; `amount_minor` applies before the first of them
    amounts: Mapped[list["ObligationAmount"]] = relationship(cascade="all, delete-orphan", lazy="selectin",
                                                            order_by="ObligationAmount.valid_from")

    # utilities and the like: 12 multipliers of the amount by calendar month (winter heating); NULL = the same
    season: Mapped[list | None] = mapped_column(JSON(none_as_null=True), nullable=True)

    def step_minor_in(self, month: str) -> int:
        """The entered amount from the changes that apply by a month, without the season."""
        past = [a for a in self.amounts if a.valid_from <= month]
        return max(past, key=lambda a: a.valid_from).amount_minor if past else self.amount_minor

    def amount_minor_in(self, month: str) -> int:
        """The entered amount of a month: the step by then times the season, to a whole unit (a rule or a month
        override may still replace it)."""
        base = self.step_minor_in(month)
        return base if not self.season else round(base * self.factor(month) / 100) * 100


class ObligationAmount(Base):
    """A new amount of an obligation from a month on: earlier months keep what was true for them."""
    __tablename__ = "obligation_amounts"
    __table_args__ = (UniqueConstraint("obligation_id", "valid_from", name="uq_obligation_amount"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    obligation_id: Mapped[int] = mapped_column(ForeignKey("obligations.id"), index=True)
    valid_from: Mapped[str] = mapped_column(String(7))  # YYYY-MM
    amount_minor: Mapped[int] = mapped_column(BigInteger)


class ObligationMatchRule(Base):
    """A mask that links operations to an obligation by their description (app/services/matching.py)."""
    __tablename__ = "obligation_match_rules"
    __table_args__ = (UniqueConstraint("obligation_id", "pattern_key", name="uq_match_rule"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    obligation_id: Mapped[int] = mapped_column(ForeignKey("obligations.id"), index=True)
    pattern: Mapped[str] = mapped_column(String(200))  # as the user typed it
    pattern_key: Mapped[str] = mapped_column(String(400))  # normalized (NFKC may lengthen the text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ObligationLink(Base):
    """An operation that pays an obligation. `rejected` = the user said it is not this payment: kept so that a rule
    never links the pair again."""
    __tablename__ = "obligation_links"
    __table_args__ = (
        UniqueConstraint("obligation_id", "transaction_id", name="uq_obligation_link"),
        # one operation pays one obligation
        Index("uq_obligation_link_live", "transaction_id", unique=True, sqlite_where=text("NOT rejected"),
              postgresql_where=text("NOT rejected")),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    obligation_id: Mapped[int] = mapped_column(ForeignKey("obligations.id"), index=True)
    transaction_id: Mapped[int] = mapped_column(ForeignKey("transactions.id"), index=True)
    rule_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rejected: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # the user picked this very operation: masks neither move nor remove the link
    manual: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ObligationPaidMark(Base):
    """The user's word that the payment of this month is paid, without a linked operation (cash, another account)."""
    __tablename__ = "obligation_paid_marks"
    __table_args__ = (UniqueConstraint("obligation_id", "month", name="uq_paid_mark"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    obligation_id: Mapped[int] = mapped_column(ForeignKey("obligations.id"), index=True)
    month: Mapped[str] = mapped_column(String(7))  # YYYY-MM of the due date
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class IncomeSource(Window, Base):
    __tablename__ = "income_sources"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    day_of_month: Mapped[int] = mapped_column(Integer)
    # money that does not come on one day arrives from `day_from` to `day_of_month` (the plan waits for the later one);
    # a `day_from` after `day_of_month` is in the month before. NULL = one day
    day_from: Mapped[int | None] = mapped_column(Integer, nullable=True)
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    detected: Mapped[bool] = mapped_column(Boolean, default=False)
    rejected: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # a payout that does not last for ever (a stipend until July) or has months without money (NULL = it always pays)
    starts_at: Mapped[str | None] = mapped_column(String(7), nullable=True)
    ends_at: Mapped[str | None] = mapped_column(String(7), nullable=True)
    season: Mapped[list | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    # The amount varies from payout to payout: cautious plans use the lower bound (FR-29).
    amount_min_minor: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    amount_max_minor: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # salary | family_help | rental | alimony | other. Help from relatives is an income only when the user marks it.
    kind: Mapped[str] = mapped_column(String(20), default="salary", server_default="salary")
    # the currency of the amounts (a salary paid in dollars is entered in dollars); calculations read it in tenge
    currency: Mapped[str] = mapped_column(String(3), default="KZT", server_default="KZT")
    # the user's answer about a payout that did not come: the payout of `late_period` is expected on `late_until`
    late_period: Mapped[date | None] = mapped_column(Date, nullable=True)
    late_until: Mapped[date | None] = mapped_column(Date, nullable=True)


class Asset(Base):
    """Property the user owns (real estate, a car, anything else) with a valuation. It counts in capital, never in
    the liquid pool, Safe-to-Spend or the forecast start balance. Liquidity calculations read the lien and the rent."""
    __tablename__ = "assets"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # property | vehicle | other
    name: Mapped[str] = mapped_column(String(200))
    value_minor: Mapped[int] = mapped_column(BigInteger)  # valuation in tenge
    valued_on: Mapped[date] = mapped_column(Date)
    produces_income: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    monthly_income_minor: Mapped[int | None] = mapped_column(BigInteger, nullable=True)  # rent a month
    encumbered: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())  # pledge / mortgage
    debt_minor: Mapped[int | None] = mapped_column(BigInteger, nullable=True)  # what is left to pay on the lien
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class IncomeLink(Base):
    """An income operation the user picked as the arrival of a payout. `period` is the payout date it answers, so
    the overview stops waiting for that payout. One operation answers one payout."""
    __tablename__ = "income_links"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    income_id: Mapped[int] = mapped_column(ForeignKey("income_sources.id"), index=True)
    transaction_id: Mapped[int] = mapped_column(ForeignKey("transactions.id"), unique=True)
    period: Mapped[date] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class PlannedPayment(Base):
    """A planned item that is not a monthly obligation: a one-off or yearly expense or income on a date
    (optionally a window due_on..due_to). Payment is recorded by linking actual operations (settlements)."""
    __tablename__ = "planned_payments"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    direction: Mapped[str] = mapped_column(String(10), default="expense")  # expense | income
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    # the currency of the amount and of its settlements; calculations read it in tenge (app/services/fx.py)
    currency: Mapped[str] = mapped_column(String(3), default="KZT", server_default="KZT")
    due_on: Mapped[date] = mapped_column(Date)
    due_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    repeat: Mapped[str] = mapped_column(String(10), default="once")  # once | yearly
    category_id: Mapped[str | None] = mapped_column(ForeignKey("categories.id"), nullable=True)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"), nullable=True)
    mandatory: Mapped[bool] = mapped_column(Boolean, default=True)
    movable: Mapped[bool] = mapped_column(Boolean, default=False)
    cancelled: Mapped[bool] = mapped_column(Boolean, default=False)
    # None: a sinking fund for yearly mandatory expenses only; True: the person asked for one; False: no fund and no
    # reminders about this payment (services/sinking.eligible, services/nudge_feed)
    fund_on: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    # money already put aside for this expense on one of the user's own savings accounts or deposits
    # (services/earmark.py): kept out of the calm reserve and the cushion; None = nothing is set aside
    reserved_account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"), nullable=True, index=True)
    reserved_minor: Mapped[int | None] = mapped_column(BigInteger, nullable=True)  # None with an account = the whole payment
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class PlannedSettlement(Base):
    """Links an actual operation to a planned item (partial payments allowed). `period` is the due date of the
    occurrence it pays, so a yearly item keeps its history."""
    __tablename__ = "planned_settlements"
    __table_args__ = (UniqueConstraint("planned_id", "transaction_id", name="uq_settlement"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    planned_id: Mapped[int] = mapped_column(ForeignKey("planned_payments.id"), index=True)
    transaction_id: Mapped[int] = mapped_column(ForeignKey("transactions.id"), index=True)
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    period: Mapped[date] = mapped_column(Date)


class TransactionEdit(Base):
    """Audit of user corrections: what changed, before and after. Imported originals are never overwritten."""
    __tablename__ = "transaction_edits"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    transaction_id: Mapped[int] = mapped_column(Integer, index=True)
    action: Mapped[str] = mapped_column(String(12))  # create | update | void | restore | delete
    before: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    after: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AmountRule(Base):
    """A rule that computes the monthly amount of an obligation or a planned item. Editing a rule adds a version
    valid from a month; earlier months keep the version they were computed with (paid facts are never rewritten)."""
    __tablename__ = "amount_rules"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    target_type: Mapped[str] = mapped_column(String(12))  # obligation | planned
    target_id: Mapped[int] = mapped_column(Integer, index=True)
    kind: Mapped[str] = mapped_column(String(20))  # per_day | percent_income | percent_of | fixed_plus | formula
    params: Mapped[dict] = mapped_column(JSON, default=dict)
    expression: Mapped[str] = mapped_column(String(300))
    valid_from: Mapped[str] = mapped_column(String(7))  # YYYY-MM
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AmountOverride(Base):
    """The user's own amount for one month, over the rule."""
    __tablename__ = "amount_overrides"
    __table_args__ = (UniqueConstraint("user_id", "target_type", "target_id", "month", name="uq_override"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    target_type: Mapped[str] = mapped_column(String(12))
    target_id: Mapped[int] = mapped_column(Integer)
    month: Mapped[str] = mapped_column(String(7))
    amount_minor: Mapped[int] = mapped_column(BigInteger)


class DailyNeed(Base):
    """Everyday spending the user plans (food, transport...): per day or per month. covered_by names a payment or a
    planned item that already contains it ("ob_5", "pl_7"), so it is not deducted twice."""
    __tablename__ = "daily_needs"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    period: Mapped[str] = mapped_column(String(5), default="day")  # day | month
    covered_by: Mapped[str | None] = mapped_column(String(20), nullable=True)


class AllocationRule(Base):
    """What the user wants to do with every salary payout, in order. Percents and sums are the user's own."""
    __tablename__ = "allocation_rules"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(80))
    kind: Mapped[str] = mapped_column(String(10))  # tax | reserve | goals
    mode: Mapped[str] = mapped_column(String(10))  # percent | fixed
    value: Mapped[int] = mapped_column(BigInteger)  # basis points for percent, minor units for fixed


class IncomeAllocation(Base):
    """The user's confirmed split of one payout. Nothing is transferred: until the user marks it done, the amounts
    are protected (not offered for spending)."""
    __tablename__ = "income_allocations"
    __table_args__ = (UniqueConstraint("user_id", "transaction_id", name="uq_income_allocation"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    transaction_id: Mapped[int] = mapped_column(Integer)
    items: Mapped[list] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(10))  # confirmed | done | skipped


class Goal(Base):
    __tablename__ = "goals"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    target_minor: Mapped[int] = mapped_column(BigInteger)
    saved_minor: Mapped[int] = mapped_column(BigInteger, default=0)
    monthly_minor: Mapped[int] = mapped_column(BigInteger, default=0)
    deadline: Mapped[str] = mapped_column(String(7))  # YYYY-MM
    # The account where the money of the goal lies (usually a deposit): then the saved amount is that account's
    # balance and `saved_minor` is only the snapshot kept for when the link goes (app/services/goals.py).
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"), nullable=True, index=True)
    # «Зачем эта цель» in the user's own words. Personal: shown only to the user on the goals screen, not in the bank
    # report, to observers, in admin views or the audit log, and not in smart-card texts (docs/design/future-planning.md)
    why: Mapped[str | None] = mapped_column(String(140), nullable=True)
    # a sinking fund («копилка») of a yearly mandatory payment: the payment owns the target and the month
    # (app/services/sinking.py); NULL for an ordinary goal
    planned_id: Mapped[int | None] = mapped_column(ForeignKey("planned_payments.id"), nullable=True, index=True)
    # «Это моя подушка»: the account of this goal stays in the calm reserve (Snapshot.reserve_accounts)
    is_reserve: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())


class GoalContribution(Base):
    """Money put towards a goal: a move between own accounts (`transaction_id`) or the user's word that it is set
    aside. `applied_minor` is what of it is in the goal's saved amount now (app/services/goals.py)."""
    __tablename__ = "goal_contributions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    goal_id: Mapped[int] = mapped_column(ForeignKey("goals.id"), index=True)
    transaction_id: Mapped[int | None] = mapped_column(Integer, nullable=True, unique=True)
    amount_minor: Mapped[int] = mapped_column(BigInteger)  # tenge
    applied_minor: Mapped[int] = mapped_column(BigInteger, default=0)
    on: Mapped[date] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(String(200), nullable=True)


class SavedScenario(Base):
    __tablename__ = "scenarios"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    shocks: Mapped[list] = mapped_column(JSON)
    created_at: Mapped[date] = mapped_column(Date)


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
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class CacheVersion(Base):
    """A counter per reader ("u<id>") and one for shared data ("g"), moved by every change that matters for the memory
    of answers (app/core/respcache.py). Every web worker keeps its own memory; they agree on what is stale through this
    table, so a write seen by one worker drops the answers of all of them."""
    __tablename__ = "cache_versions"
    key: Mapped[str] = mapped_column(String(24), primary_key=True)
    version: Mapped[int] = mapped_column(BigInteger, default=0)


class InsightState(Base):
    """Hidden or snoozed smart insight: `key` = entry + root cause + entity + period; `fingerprint` of the evidence
    values brings it back early when the facts change materially."""
    __tablename__ = "insight_states"
    __table_args__ = (UniqueConstraint("user_id", "key", name="uq_insight_state"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    key: Mapped[str] = mapped_column(String(200))
    state: Mapped[str] = mapped_column(String(10))  # hidden | snoozed
    until: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    fingerprint: Mapped[str] = mapped_column(String(64), default="")


class InsightDismissal(Base):
    __tablename__ = "insight_dismissals"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    key: Mapped[str] = mapped_column(String(80), primary_key=True)


class MacroSeries(Base):
    """Monthly macro series. `source` is 'nbk' / 'bns' for ingested official data and 'demo-seed' for demo values."""
    __tablename__ = "macro_series"
    __table_args__ = (UniqueConstraint("code", "as_of", name="uq_macro"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), index=True)
    as_of: Mapped[date] = mapped_column(Date)
    value: Mapped[float] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(20), default="demo-seed")


class CityPrice(Base):
    __tablename__ = "city_prices"
    id: Mapped[int] = mapped_column(primary_key=True)
    city: Mapped[str] = mapped_column(String(80), index=True)
    item: Mapped[str] = mapped_column(String(80))
    unit: Mapped[str] = mapped_column(String(20))
    price: Mapped[float] = mapped_column(Float)
    change: Mapped[float] = mapped_column(Float)  # share, e.g. 0.12 = +12% y/y
    no_change: Mapped[bool | None] = mapped_column(Boolean, nullable=True)  # nothing comparable a year ago; ignore `change`
    as_of: Mapped[date] = mapped_column(Date)
    source: Mapped[str] = mapped_column(String(20), default="demo-seed")


class ResilienceSnapshot(Base):
    __tablename__ = "resilience_snapshots"
    __table_args__ = (UniqueConstraint("user_id", "month", name="uq_snapshot"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    month: Mapped[str] = mapped_column(String(7))
    score: Mapped[int] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(10), default="computed")  # computed | demo-seed


class ForecastRun(Base):
    """Reproducibility log: every forecast stores model version, parameters and the headline result."""
    __tablename__ = "forecast_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    model_version: Mapped[str] = mapped_column(String(40))
    as_of: Mapped[date] = mapped_column(Date)
    params: Mapped[dict] = mapped_column(JSON)
    result: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AccountShare(Base):
    """An observer may read one account of its owner. Revoked by deleting the row."""
    __tablename__ = "account_shares"
    __table_args__ = (UniqueConstraint("account_id", "observer_id", name="uq_account_share"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    observer_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class UserSubcategory(Base):
    """A subcategory the person added ('u:<id>'), or a system one they hid (services/subcategories.py)."""
    __tablename__ = "user_subcategories"
    __table_args__ = (UniqueConstraint("user_id", "sub_id", name="uq_user_subcategory"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    sub_id: Mapped[str] = mapped_column(String(60))
    category_key: Mapped[str] = mapped_column(String(40))
    label: Mapped[str] = mapped_column(String(24), default="")
    keywords: Mapped[list | None] = mapped_column(JSON, nullable=True)
    hidden: Mapped[bool] = mapped_column(Boolean, default=False)
    created_on: Mapped[date] = mapped_column(Date)


class SubcategoryAnswer(Base):
    """What the person said they buy: level 0 rarely, 1 "I buy", 2 "most of all", -1 "это не так"."""
    __tablename__ = "subcategory_answers"
    __table_args__ = (UniqueConstraint("user_id", "category_key", "sub_id", name="uq_sub_answer"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    category_key: Mapped[str] = mapped_column(String(40))
    sub_id: Mapped[str] = mapped_column(String(60))
    level: Mapped[int] = mapped_column(Integer)
    ticket_minor: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    answered_on: Mapped[date] = mapped_column(Date)


class SubcategorySkip(Base):
    """The survey about a category was closed without an answer: how many times in a row and when last."""
    __tablename__ = "subcategory_skips"
    __table_args__ = (UniqueConstraint("user_id", "category_key", name="uq_sub_skip"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    category_key: Mapped[str] = mapped_column(String(40))
    skipped_on: Mapped[date] = mapped_column(Date)
    count: Mapped[int] = mapped_column(Integer, default=1)


class MerchantSub(Base):
    """The person's own "this place is coffee". Personal: never in the shared registry of merchants."""
    __tablename__ = "merchant_subs"
    __table_args__ = (UniqueConstraint("user_id", "merchant_key", name="uq_merchant_sub"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    merchant_key: Mapped[str] = mapped_column(String(120))
    sub_id: Mapped[str] = mapped_column(String(60))


class TxSub(Base):
    """A mark of one operation. No foreign key to it: `stamp` tells a later operation with a reused id apart."""
    __tablename__ = "tx_subs"
    __table_args__ = (UniqueConstraint("user_id", "tx_id", name="uq_tx_sub"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    tx_id: Mapped[int] = mapped_column(Integer)
    stamp: Mapped[str] = mapped_column(String(260))
    sub_id: Mapped[str] = mapped_column(String(60))


class SystemVariable(Base):
    """A value set by the admin that calculations read (taxes, rates, liquidity, thresholds); every change is a version."""
    __tablename__ = "system_variables"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    category: Mapped[str] = mapped_column(String(40), default="other")
    title_ru: Mapped[str] = mapped_column(String(200), default="")
    unit: Mapped[str | None] = mapped_column(String(30), nullable=True)
    value: Mapped[dict | list | float | int | str | bool | None] = mapped_column(JSON, nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_by: Mapped[int | None] = mapped_column(Integer, nullable=True)


class SystemVariableVersion(Base):
    __tablename__ = "system_variable_versions"
    __table_args__ = (UniqueConstraint("variable_id", "version", name="uq_sysvar_version"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    variable_id: Mapped[int] = mapped_column(ForeignKey("system_variables.id"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    value: Mapped[dict | list | float | int | str | bool | None] = mapped_column(JSON, nullable=True)
    note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    changed_by: Mapped[int | None] = mapped_column(Integer, nullable=True)


class ScenarioEntry(Base):
    """Reference of scenarios and events (opportunity | shock | decision | macro) uploaded by the admin as JSON."""
    __tablename__ = "scenario_entries"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    kind: Mapped[str] = mapped_column(String(20), index=True)
    category: Mapped[str] = mapped_column(String(60), default="")
    title_ru: Mapped[str] = mapped_column(String(200))
    data: Mapped[dict] = mapped_column(JSON)  # the whole validated record
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    version: Mapped[int] = mapped_column(Integer, default=1)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # "admin": uploaded by the admin as JSON (feeds the one-button stress tests); "catalog": the built-in catalogue of
    # scenarios (app/scenario_catalog), shown in the scenarios section and calculated from the user's own parameters
    source: Mapped[str] = mapped_column(String(12), default="admin", server_default="admin")


class AuditLog(Base):
    """The journal: actions of users (core/activity.py) and of staff (reading someone's data, passwords, roles,
    variables...). Kept when the person concerned deletes their data; holds no request bodies, amounts or texts."""
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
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
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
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
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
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
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AssistantEvent(Base):
    """What happened to the messages, for measuring the effect (spec 5): no texts, no names of operations."""
    __tablename__ = "assistant_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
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
    seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    completed: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
