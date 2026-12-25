"""Numbers a person agreed to share for the forecast model (services/research_share.py).

The table holds no user, email, amount, date of an operation, merchant or description: only a random key that the
person's own row keeps (`users.research_key`), so that withdrawing the consent can delete the rows. A test checks
the columns."""
from datetime import datetime

from sqlalchemy import JSON, DateTime, Float, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import utcnow


class ResearchRow(Base):
    __tablename__ = "research_rows"
    __table_args__ = (UniqueConstraint("research_key", "month", name="uq_research_key_month"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    research_key: Mapped[str] = mapped_column(String(32), index=True)
    month: Mapped[str] = mapped_column(String(7))  # "2026-11"
    income_band: Mapped[str] = mapped_column(String(16))
    spend_pct: Mapped[int | None] = mapped_column(Integer, nullable=True)  # spending to income, steps of 5
    shares: Mapped[dict] = mapped_column(JSON)  # {category: percent of spending, steps of 5}
    err30: Mapped[float | None] = mapped_column(Float, nullable=True)  # relative miss of the 30-day forecast, 0.01 steps
    err60: Mapped[float | None] = mapped_column(Float, nullable=True)
    err90: Mapped[float | None] = mapped_column(Float, nullable=True)
    banks: Mapped[int] = mapped_column(Integer, default=1)  # 1, 2 or 3 (3 = three or more)
    history_months: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
