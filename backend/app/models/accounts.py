"""Accounts with their balances on a date, links of statements to accounts, property."""
from datetime import date, datetime

from sqlalchemy import BigInteger, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint, false
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import utcnow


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
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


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
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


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
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
