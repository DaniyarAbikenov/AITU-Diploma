"""The plan: obligations, income, planned payments, amount rules, daily needs, sharing of a payout."""
from datetime import date, datetime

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
    UniqueConstraint,
    false,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.models.base import utcnow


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
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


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
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ObligationPaidMark(Base):
    """The user's word that the payment of this month is paid, without a linked operation (cash, another account)."""
    __tablename__ = "obligation_paid_marks"
    __table_args__ = (UniqueConstraint("obligation_id", "month", name="uq_paid_mark"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    obligation_id: Mapped[int] = mapped_column(ForeignKey("obligations.id"), index=True)
    month: Mapped[str] = mapped_column(String(7))  # YYYY-MM of the due date
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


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

    @property
    def before_day_off(self) -> bool:
        """Due on a day off, it comes the working day before (domain/workdays.py): a salary the user has confirmed."""
        return bool(self.confirmed) and (self.kind or "salary") == "salary"


class IncomeLink(Base):
    """An income operation the user picked as the arrival of a payout. `period` is the payout date it answers, so
    the overview stops waiting for that payout. One operation answers one payout."""
    __tablename__ = "income_links"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    income_id: Mapped[int] = mapped_column(ForeignKey("income_sources.id"), index=True)
    transaction_id: Mapped[int] = mapped_column(ForeignKey("transactions.id"), unique=True)
    period: Mapped[date] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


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
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"), nullable=True, index=True)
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
    # income only: the part that comes for sure (0 or None = nothing is promised); the rest of amount is only expected
    min_minor: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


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
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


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


class SalarySplit(Base):
    """«Распределить зарплату»: how the person split one payout (services/salary_split.py). Items without a record
    elsewhere are held back from the daily limit until marked done or until the period of the payout ends."""
    __tablename__ = "salary_splits"
    __table_args__ = (UniqueConstraint("user_id", "payout_on", name="uq_salary_split"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    payout_on: Mapped[date] = mapped_column(Date)
    until: Mapped[date] = mapped_column(Date)  # the last day before the next payout
    items: Mapped[list] = mapped_column(JSON)
    keep: Mapped[bool] = mapped_column(Boolean, default=False)  # open the next payout's window with the same rows
