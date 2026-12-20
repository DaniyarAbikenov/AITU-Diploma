"""Saved results: scenarios, forecasts, the index, cards."""
from datetime import date, datetime

from sqlalchemy import JSON, BigInteger, Date, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import utcnow


class SavedScenario(Base):
    __tablename__ = "scenarios"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    shocks: Mapped[list] = mapped_column(JSON)
    created_at: Mapped[date] = mapped_column(Date)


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
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
