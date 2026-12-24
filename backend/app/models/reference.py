"""Reference data: rates, macro series, prices, system variables, scenarios."""
from datetime import date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint, true
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import utcnow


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


class PeoplePrice(Base):
    """A price a person saw in their city: an item and a price, no store and no receipt. One row per person, city and item
    (a new entry replaces the old one). Only the owner sees a single row; others see a median of several people
    (services/people_prices.py)."""
    __tablename__ = "people_prices"
    __table_args__ = (UniqueConstraint("user_id", "city_key", "item"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    city_key: Mapped[str] = mapped_column(String(80), index=True)
    item: Mapped[str] = mapped_column(String(80))
    price: Mapped[float] = mapped_column(Float)
    entered_on: Mapped[date] = mapped_column(Date)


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
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_by: Mapped[int | None] = mapped_column(Integer, nullable=True)


class SystemVariableVersion(Base):
    __tablename__ = "system_variable_versions"
    __table_args__ = (UniqueConstraint("variable_id", "version", name="uq_sysvar_version"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    variable_id: Mapped[int] = mapped_column(ForeignKey("system_variables.id"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    value: Mapped[dict | list | float | int | str | bool | None] = mapped_column(JSON, nullable=True)
    note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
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
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # "admin": uploaded by the admin as JSON (feeds the one-button stress tests); "catalog": the built-in catalogue of
    # scenarios (app/scenario_catalog), shown in the scenarios section and calculated from the user's own parameters
    source: Mapped[str] = mapped_column(String(12), default="admin", server_default="admin")
