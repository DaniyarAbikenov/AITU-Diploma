"""Operations, the statements they came from, transfers and corrections."""
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import utcnow


class TransferRequest(Base):
    """One row per transfer command: the unique key makes a concurrent repeat impossible."""
    __tablename__ = "transfer_requests"
    __table_args__ = (UniqueConstraint("user_id", "request_id", name="uq_transfer_request"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    request_id: Mapped[str] = mapped_column(String(40))
    body_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ImportBatch(Base):
    __tablename__ = "import_batches"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    bank: Mapped[str] = mapped_column(String(80))
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"), nullable=True, index=True)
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
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (UniqueConstraint("user_id", "dedup_key", name="uq_tx_dedup"),
                      Index("ix_transactions_user_booked", "user_id", "booked_on"))  # one person's operations by date
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    # NULL = the operation has no account: its account was deleted and the user kept the history (see
    # DELETE /accounts/{id}). Such an operation is history only: it is in no balance, and a person can attach it later.
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"), nullable=True, index=True)
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("import_batches.id"), nullable=True, index=True)
    booked_on: Mapped[date] = mapped_column(Date, index=True)
    amount_minor: Mapped[int] = mapped_column(BigInteger)  # negative = expense
    currency: Mapped[str] = mapped_column(String(3), default="KZT")
    merchant: Mapped[str] = mapped_column(String(200))
    category_id: Mapped[str] = mapped_column(ForeignKey("categories.id"), index=True)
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


class ManualDuplicateDismissal(Base):
    """The person's answer «нет, это разные траты» to the question whether a manual expense and an imported operation
    are one spending (services/manual_match.py): the pair is not offered again."""
    __tablename__ = "manual_duplicate_dismissals"
    __table_args__ = (UniqueConstraint("user_id", "manual_id", "imported_id", name="uq_manual_dup_dismissal"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    manual_id: Mapped[int] = mapped_column(Integer)
    imported_id: Mapped[int] = mapped_column(Integer)


class SavingsMask(Base):
    """Operations whose description matches are top-ups of savings and count as spending."""
    __tablename__ = "savings_masks"
    __table_args__ = (UniqueConstraint("user_id", "pattern_key", name="uq_savings_mask"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    pattern: Mapped[str] = mapped_column(String(200))
    pattern_key: Mapped[str] = mapped_column(String(400))


class TransactionEdit(Base):
    """Audit of user corrections: what changed, before and after. Imported originals are never overwritten."""
    __tablename__ = "transaction_edits"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    transaction_id: Mapped[int] = mapped_column(Integer, index=True)
    action: Mapped[str] = mapped_column(String(12))  # create | update | void | restore | delete
    before: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    after: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
