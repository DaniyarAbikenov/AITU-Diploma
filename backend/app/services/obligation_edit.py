"""Regular payments of the plan: create, edit, amounts by month, the mark «paid», the history of payments."""
from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import as_of
from app.core.errors import ApiError
from app.core.money import to_major, to_minor
from app.domain.months import add_months, month_key
from app.domain.safe_to_spend import monthly_date
from app.insights.snapshot import Snapshot
from app.models import IncomeSource, Obligation, ObligationAmount, ObligationPaidMark, Transaction, User
from app.schemas import (
    CalendarMonth,
    ObligationAmountIn,
    ObligationIn,
    ObligationOut,
    ObligationPatch,
    ObligationsCalendarOut,
    Ok,
    PaymentHistoryItemOut,
    PaymentHistoryMonthOut,
)
from app.services import categories as categories_svc
from app.services import fx, matching
from app.services import plan_money as pm
from app.services.accounts import eff_date
from app.services.money_plan import covered_days
from app.services.obligation_view import ob_out
from app.services.plan_items import SEASONAL_KINDS, apply_decision, check_months, checked_season, own


def _sub_items(kind: str, items) -> list[dict] | None:
    """The parts of a utility payment as stored. Only utilities have them; an empty list means no breakdown."""
    if not items:
        return None
    if kind != "utility":
        raise ApiError(422, "Состав платежа можно указать только для коммунальных услуг")
    return [{"name": i.name.strip(), "amount_minor": to_minor(i.amount)} for i in items]


def _tidy_debt(o: Obligation) -> None:
    """A rate belongs to a credit and a debt balance to a credit or an installment: other kinds keep neither."""
    if o.kind != "credit":
        o.interest_rate = None
    if o.kind not in ("credit", "installment"):
        o.principal_minor = None
        if o.kind != "private":  # a debt to a person has what is left of it, as typed
            o.debt_left_minor = o.debt_left_on = None
        o.certificate_on = o.overdue_minor = o.contract_ref = None
        o.late_fee_minor = o.late_rate_day = None
    if o.debt_left_minor is None:
        o.debt_left_on = None


def _debt_day(u: User, value: str | None) -> date:
    """The day a typed debt was true: today when not given; not in the future."""
    day = as_of(u) if value is None else date.fromisoformat(value)
    if day > as_of(u):
        raise ApiError(422, "Остаток долга можно указать на сегодня или на прошедший день")
    return day


def list_obligations(db: Session, u: User) -> list[ObligationOut]:
    paid = matching.paid_by_month(db, u)
    return [ob_out(o, db, u, paid) for o in db.scalars(select(Obligation).where(Obligation.user_id == u.id).order_by(Obligation.id))]


def payment_history(db: Session, u: User, months: int) -> list[PaymentHistoryMonthOut]:
    s = Snapshot(db, u)
    start = add_months(s.as_of.replace(day=1), 1 - months)
    covered = covered_days(s, start, s.as_of)  # statements and the recent operations
    covered |= set(db.scalars(select(eff_date).where(Transaction.user_id == u.id, Transaction.voided.is_(False),
                                                     eff_date >= start, eff_date <= s.as_of)))  # older ones too
    out = []
    for k in range(months):
        first = add_months(s.as_of.replace(day=1), -k)
        key = month_key(first)
        days = sum(1 for d in covered if month_key(d) == key)
        items = []
        for o in sorted(s.obligations, key=lambda x: (x.day_of_month, x.id)):
            settled = s.obligation_paid_minor(o, key) or s.obligation_marked(o, key)
            if not o.confirmed or (o.ends_at and key > o.ends_at) or (not o.active_in(key) and not settled):
                continue
            due = monthly_date(first.year, first.month, o.day_of_month)
            amount, paid = s.obligation_month_minor(o, key), s.obligation_paid_minor(o, key)
            left = s.obligation_left_minor(o, key)
            if s.obligation_marked(o, key):
                status = "marked"
            elif paid and not left:
                status = "paid"
            elif due >= s.as_of:
                status = "partial" if paid else "upcoming"
            elif paid:
                status = "partial"
            else:
                status = "unpaid" if days else "unknown"
            items.append(PaymentHistoryItemOut(obligationId=str(o.id), name=o.name, date=due.isoformat(),
                                               amount=to_major(amount), paid=to_major(paid), left=to_major(left), status=status))
        out.append(PaymentHistoryMonthOut(month=key, coveredDays=days, items=items))
    return out


def mark_paid(db: Session, u: User, ob_id: int, month: str) -> ObligationOut:
    o = own(db, Obligation, ob_id, u, "Обязательство")
    if o.rejected:
        raise ApiError(409, "Платёж отклонён")
    if month > month_key(add_months(as_of(u).replace(day=1), 1)):
        raise ApiError(422, "Отметить можно прошлые месяцы, текущий и следующий")
    if month not in matching.marked_months(db, u).get(o.id, ()):
        db.add(ObligationPaidMark(user_id=u.id, obligation_id=o.id, month=month))
        db.commit()
    return ob_out(o, db, u)


def unmark_paid(db: Session, u: User, ob_id: int, month: str) -> ObligationOut:
    o = own(db, Obligation, ob_id, u, "Обязательство")
    db.execute(delete(ObligationPaidMark).where(ObligationPaidMark.obligation_id == o.id, ObligationPaidMark.month == month))
    db.commit()
    return ob_out(o, db, u)


def add_obligation(db: Session, u: User, body: ObligationIn) -> ObligationOut:
    categories_svc.check(db, u.id, body.category)
    check_months(body.startsAt, body.endsAt)
    parts = _sub_items(body.kind, body.subItems)
    season = checked_season(body.kind, body.season)
    fx.require_rate(db, body.currency)
    o = Obligation(season=season, user_id=u.id, name=body.name.strip(), kind=body.kind, amount_minor=to_minor(body.amount), currency=body.currency,
                   day_of_month=body.dayOfMonth, pay_until=body.payUntil, ends_at=body.endsAt, starts_at=body.startsAt, confirmed=True, category_id=body.category,
                   debt_left_minor=None if body.debtLeft is None else to_minor(body.debtLeft),
                   debt_left_on=None if body.debtLeft is None else _debt_day(u, body.debtLeftOn),
                   principal_minor=None if body.principal is None else to_minor(body.principal),
                   interest_rate=body.interestRate, sub_items=parts,
                   late_fee_minor=None if body.lateFee is None else to_minor(body.lateFee), late_rate_day=body.lateRateDay, limit_level=body.limitLevel)
    if parts:
        o.amount_minor = sum(i["amount_minor"] for i in parts)
    _tidy_debt(o)
    db.add(o)
    db.commit()
    return ob_out(o, db, u)


def update_obligation(db: Session, u: User, ob_id: int, body: ObligationPatch) -> ObligationOut:
    o = own(db, Obligation, ob_id, u, "Обязательство")
    sent = body.model_fields_set
    if body.name:
        o.name = body.name.strip()
    if body.kind:
        o.kind = body.kind
    if body.currency:
        fx.require_rate(db, body.currency)
        o.currency = body.currency
    if "subItems" in sent or ("kind" in sent and o.kind != "utility"):
        # the parts are the amount: the total follows them. Another kind than utility drops the breakdown
        parts = _sub_items(o.kind, body.subItems if "subItems" in sent else None)
        o.sub_items = parts
        if parts:
            body.amount = to_major(sum(i["amount_minor"] for i in parts))
            sent = sent | {"amount"}
    # a different amount sent here is a correction for all time; a change from a month goes to /amounts
    if body.amount is not None and to_minor(body.amount) != o.step_minor_in(month_key(as_of(u))):
        o.amount_minor = to_minor(body.amount)
        o.amounts.clear()
    if "amount" in sent:
        o.amount_estimated = False  # the user has looked at the amount
    if body.dayOfMonth is not None:
        o.day_of_month = body.dayOfMonth
    if "payUntil" in sent:
        o.pay_until = body.payUntil  # the same day as `day_of_month`: until that day of the next month
    if "endsAt" in sent:
        o.ends_at = body.endsAt
    if "startsAt" in sent:
        o.starts_at = body.startsAt
    if "endsAt" in sent or "startsAt" in sent:
        check_months(o.starts_at, o.ends_at)
    if "category" in sent:
        categories_svc.check(db, u.id, body.category)
        o.category_id = body.category
    if "season" in sent:
        o.season = checked_season(o.kind, body.season)
    elif o.season and o.kind not in SEASONAL_KINDS:
        o.season = None
    typed = o.debt_left_minor
    if "debtLeft" in sent:
        o.debt_left_minor = None if body.debtLeft is None else to_minor(body.debtLeft)
    if body.debtLeftOn is not None or ("debtLeft" in sent and o.debt_left_minor != typed):  # the same debt keeps its day
        # a new debt is true today unless the day is given; payments after that day lower it (services/loans)
        o.debt_left_on = None if o.debt_left_minor is None else _debt_day(u, body.debtLeftOn)
    if "principal" in sent:
        o.principal_minor = None if body.principal is None else to_minor(body.principal)
    if "interestRate" in sent:
        o.interest_rate = body.interestRate
    if "lateFee" in sent:
        o.late_fee_minor = None if body.lateFee is None else to_minor(body.lateFee)
    if "lateRateDay" in sent:
        o.late_rate_day = body.lateRateDay
    if "limitLevel" in sent:
        o.limit_level = body.limitLevel
    if sent & {"kind", "debtLeft", "debtLeftOn", "principal", "interestRate", "lateFee", "lateRateDay"}:
        _tidy_debt(o)
    apply_decision(o, body)
    matching.sync(db, u)
    db.commit()
    return ob_out(o, db, u)

MAX_AMOUNTS = 60


def set_amount(db: Session, u: User, ob_id: int, month: str, body: ObligationAmountIn) -> ObligationOut:
    o = own(db, Obligation, ob_id, u, "Обязательство")
    row = next((a for a in o.amounts if a.valid_from == month), None)
    if row is None:
        if len(o.amounts) >= MAX_AMOUNTS:
            raise ApiError(422, f"Не больше {MAX_AMOUNTS} изменений суммы у одного платежа")
        o.amounts.append(ObligationAmount(user_id=u.id, valid_from=month, amount_minor=to_minor(body.amount)))
    else:
        row.amount_minor = to_minor(body.amount)
    db.commit()
    return ob_out(o, db, u)


def delete_amount(db: Session, u: User, ob_id: int, month: str) -> ObligationOut:
    o = own(db, Obligation, ob_id, u, "Обязательство")
    row = next((a for a in o.amounts if a.valid_from == month), None)
    if row is None:
        raise ApiError(404, "Изменение суммы не найдено")
    o.amounts.remove(row)
    db.commit()
    return ob_out(o, db, u)


def delete_obligation(db: Session, u: User, ob_id: int) -> Ok:
    o = own(db, Obligation, ob_id, u, "Обязательство")
    matching.drop_obligation(db, o.id)
    db.delete(o)
    matching.sync(db, u)
    db.commit()
    return Ok()


def _monthly_income(db: Session, u: User, confirmed_only: bool = False) -> float:
    stmt = select(IncomeSource).where(IncomeSource.user_id == u.id, IncomeSource.rejected.is_(False))
    if confirmed_only:
        stmt = stmt.where(IncomeSource.confirmed.is_(True))
    month = month_key(as_of(u))
    return sum(pm.inc_minor(db, i, month) for i in db.scalars(stmt)) / 100


def payment_calendar(db: Session, u: User, months: int) -> ObligationsCalendarOut:
    obs = db.scalars(select(Obligation).where(Obligation.user_id == u.id, Obligation.rejected.is_(False))).all()
    first = add_months(as_of(u).replace(day=1), 1)
    out = []
    for i in range(max(1, min(months, 36))):
        key = month_key(add_months(first, i))
        active = [o for o in obs if o.active_in(key)]

        def by(kinds: tuple[str, ...], active=active, key=key) -> float:
            return to_major(sum(pm.ob_minor(db, o, key) for o in active if o.kind in kinds))

        out.append(CalendarMonth(month=key, credit=by(("credit",)), installment=by(("installment",)),
                                 regular=by(("rent", "utility", "subscription", "tax", "education", "savings", "alimony", "private"))))
    return ObligationsCalendarOut(months=out, income=_monthly_income(db, u))
