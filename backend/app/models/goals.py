"""Goals and contributions to them."""
from datetime import date

from sqlalchemy import BigInteger, Boolean, Date, ForeignKey, Integer, String, false
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class Dream(Base):
    """A dream: one wish of the person made of several goals (stages) in order, with the person's own «зачем».
    Personal like Goal.why: shown only to its owner. The stages are ordinary goals (`Goal.dream_id`, `Goal.stage`)."""
    __tablename__ = "dreams"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    why: Mapped[str | None] = mapped_column(String(140), nullable=True)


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
    # a stage of a dream: the dream and the place among its stages (1, 2, ...); NULL for a goal of its own
    dream_id: Mapped[int | None] = mapped_column(ForeignKey("dreams.id"), nullable=True, index=True)
    stage: Mapped[int | None] = mapped_column(Integer, nullable=True)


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
