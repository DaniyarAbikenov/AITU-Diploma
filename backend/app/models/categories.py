"""Categories, subcategories and what is known about merchants."""
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import utcnow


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
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class MerchantRegistry(Base):
    """The shared registry: merchant -> category -> how many people (weighted) chose it. No user, amount or date:
    tests/test_merchant_hints.py checks the columns. Written only by merchant_hints.rebuild."""
    __tablename__ = "merchant_registry"
    key: Mapped[str] = mapped_column(String(120), primary_key=True)
    category_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    weight_milli: Mapped[int] = mapped_column(Integer)
    voters: Mapped[int] = mapped_column(Integer)


class SellerBase(Base):
    """A reference list of merchants of Kazakhstan and their category, built outside the application from
    OpenStreetMap (© OpenStreetMap contributors, ODbL) and loaded from data/seller_base.csv. Shared like the registry:
    no person, amount or date. Read only by merchant_hints.leader as the last source of a hint; written only by
    services/seller_base.load. Only rows that pass the thresholds of that module are stored."""
    __tablename__ = "seller_base"
    key: Mapped[str] = mapped_column(String(120), primary_key=True)
    category_id: Mapped[str] = mapped_column(String(40))
    share_permille: Mapped[int] = mapped_column(Integer)  # of the places of this name in the category
    records: Mapped[int] = mapped_column(Integer)  # how many places carry the name


class MerchantAdminRule(Base):
    """The administrator's decision for a merchant of the shared registry: the default category (decision "set") or
    "the default is right" (decision "keep", category_id = the default then). Shared like the registry: no person, amount
    or date (services/merchant_hints.py, routers/merchant_defaults.py)."""
    __tablename__ = "merchant_admin_rules"
    key: Mapped[str] = mapped_column(String(120), primary_key=True)
    category_id: Mapped[str] = mapped_column(String(40))
    decision: Mapped[str] = mapped_column(String(8), default="set")  # set | keep
    decided_by: Mapped[int | None] = mapped_column(Integer, nullable=True)  # administrator id, no FK: never blocks erasure
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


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
