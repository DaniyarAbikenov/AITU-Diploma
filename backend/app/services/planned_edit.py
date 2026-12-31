"""Planned one-off and yearly items (expenses and incomes): create, edit, payment by actual operations."""
import uuid
from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import as_of
from app.core.errors import ApiError
from app.core.money import to_major, to_minor
from app.models import Account, PlannedPayment, PlannedSettlement, Transaction, TransactionEdit, User
from app.repositories.owned import owned
from app.schemas import Ok, PlannedPaymentIn, PlannedPaymentOut, PlannedPaymentPatch, SettleIn
from app.services import categories as categories_svc
from app.services import fx, matching, sinking
from app.services import planned as planned_svc
from app.services.accounts import tx_amount


def _own(db: Session, u: User, pid: int) -> PlannedPayment:
    return owned(db, u, PlannedPayment, pid, "Плановая статья не найдена")


def _account(db: Session, u: User, account_id: str | None) -> int | None:
    if not account_id:
        return None
    a = owned(db, u, Account, account_id, "Счёт не найден")
    return a.id


def _check_window(p: PlannedPayment) -> None:
    if p.due_to is not None and p.due_to < p.due_on:
        raise ApiError(422, "Конец интервала раньше начала")


def _check_minimum(p: PlannedPayment) -> None:
    if p.min_minor is not None and p.min_minor > p.amount_minor:
        raise ApiError(422, "Сумма, которая точно придёт, больше ожидаемой")


def list_planned(db: Session, u: User) -> list[PlannedPaymentOut]:
    rows = db.scalars(select(PlannedPayment).where(PlannedPayment.user_id == u.id)
                      .order_by(PlannedPayment.due_on, PlannedPayment.id))
    return [planned_svc.out(db, p) for p in rows]


def add_planned(db: Session, u: User, body: PlannedPaymentIn) -> PlannedPaymentOut:
    fx.require_rate(db, body.currency)
    p = PlannedPayment(currency=body.currency, user_id=u.id, name=body.name.strip(), direction=body.direction, amount_minor=to_minor(body.amount),
                       due_on=date.fromisoformat(body.dueOn), due_to=date.fromisoformat(body.dueTo) if body.dueTo else None,
                       repeat=body.repeat, category_id=categories_svc.check(db, u.id, body.category),
                       account_id=_account(db, u, body.accountId), mandatory=body.mandatory, movable=body.movable,
                       reserved_account_id=_account(db, u, body.reservedAccountId),
                       reserved_minor=to_minor(body.reserved) if body.reserved and body.reservedAccountId else None)
    if body.direction == "income":  # an income has no category, priority or money set aside: only what comes for sure
        p.category_id = p.reserved_account_id = p.reserved_minor = None
        p.mandatory, p.movable = False, False
        p.min_minor = to_minor(body.minimum) if body.minimum else None
    _check_window(p)
    _check_minimum(p)
    db.add(p)
    sinking.sync(db, u, as_of(u))  # a yearly mandatory expense gets its sinking fund
    db.commit()
    return planned_svc.out(db, p)


def update_planned(db: Session, u: User, pid: int, body: PlannedPaymentPatch) -> PlannedPaymentOut:
    p = _own(db, u, pid)
    sent = body.model_fields_set
    if body.name:
        p.name = body.name.strip()
    for field, attr in (("direction", "direction"), ("repeat", "repeat"), ("mandatory", "mandatory"),
                        ("movable", "movable"), ("cancelled", "cancelled")):
        value = getattr(body, field)
        if value is not None:
            setattr(p, attr, value)
    if body.currency and body.currency != p.currency:
        if db.scalar(select(PlannedSettlement.id).where(PlannedSettlement.planned_id == p.id)):
            raise ApiError(409, "По этому платежу уже есть оплаты: валюту изменить нельзя")
        fx.require_rate(db, body.currency)
        p.currency = body.currency
    if body.amount is not None:
        p.amount_minor = to_minor(body.amount)
    if body.dueOn is not None:
        new_due = date.fromisoformat(body.dueOn)
        # moving an occurrence keeps what was already paid for it
        db.execute(PlannedSettlement.__table__.update().where(PlannedSettlement.planned_id == p.id,
                                                              PlannedSettlement.period == p.due_on)
                   .values(period=new_due))
        p.due_on = new_due
    if "dueTo" in sent:
        p.due_to = date.fromisoformat(body.dueTo) if body.dueTo else None
    if "category" in sent:
        p.category_id = categories_svc.check(db, u.id, body.category)
    if "accountId" in sent:
        p.account_id = _account(db, u, body.accountId)
    if "reservedAccountId" in sent:
        p.reserved_account_id = _account(db, u, body.reservedAccountId)
        if p.reserved_account_id is None:
            p.reserved_minor = None
    if "reserved" in sent and p.reserved_account_id is not None:
        p.reserved_minor = to_minor(body.reserved) if body.reserved else None
    if "minimum" in sent:
        p.min_minor = to_minor(body.minimum) if body.minimum else None
    if p.direction == "income":
        p.category_id = p.reserved_account_id = p.reserved_minor = None
        p.mandatory, p.movable = False, False
    else:
        p.min_minor = None
    _check_window(p)
    _check_minimum(p)
    sinking.sync(db, u, as_of(u))  # the fund follows the amount and the date; it goes when the item stops being yearly and mandatory
    db.commit()
    return planned_svc.out(db, p)


def delete_planned(db: Session, u: User, pid: int) -> Ok:
    p = _own(db, u, pid)
    db.execute(delete(PlannedSettlement).where(PlannedSettlement.planned_id == p.id))
    sinking.before_delete(db, p)  # its fund stays as an ordinary goal when it holds money
    db.delete(p)
    matching.sync(db, u)
    db.commit()
    return Ok()


def link_settlement(db: Session, u: User, p: PlannedPayment, t: Transaction, amount: int, paid: int) -> None:
    """Link the operation to the current occurrence of the item for `amount` (the item's currency), `paid` being what the
    occurrence already has. A fully paid yearly item moves to its next year. Does not commit."""
    db.add(PlannedSettlement(user_id=u.id, planned_id=p.id, transaction_id=t.id, amount_minor=amount, period=p.due_on))
    db.flush()
    if p.repeat == "yearly" and paid + amount >= planned_svc.amount_of(db, p)[0]:
        sinking.on_paid(db, p)  # the fund paid this occurrence: the next one is saved for from zero
        p.due_on = planned_svc.next_year(p.due_on)  # the next occurrence starts unpaid; history keeps the old period
        if p.due_to:
            p.due_to = planned_svc.next_year(p.due_to)
        sinking.sync(db, u, as_of(u))


def unlink_settlement(db: Session, u: User, pid: int, transaction_id: int) -> PlannedPaymentOut:
    """Take back a link of the current occurrence (a wrong automatic one): the item is unpaid again, the operation
    stays. A paid yearly item has moved on, and its history is not rewritten."""
    p = _own(db, u, pid)
    row = db.scalar(select(PlannedSettlement).where(PlannedSettlement.planned_id == p.id,
                                                    PlannedSettlement.transaction_id == transaction_id,
                                                    PlannedSettlement.user_id == u.id))
    if row is None:
        raise ApiError(404, "Привязка не найдена")
    if row.period != p.due_on:
        raise ApiError(409, "Эта привязка относится к прошлому периоду статьи")
    db.delete(row)
    db.flush()
    matching.sync(db, u)
    db.commit()
    return planned_svc.out(db, p)


def settle(db: Session, u: User, pid: int, body: SettleIn) -> PlannedPaymentOut:
    p = _own(db, u, pid)
    if p.cancelled:
        raise ApiError(409, "Платёж отменён")
    paid = sum(s.amount_minor for s in planned_svc.settlements(db, p))
    left = planned_svc.amount_of(db, p)[0] - paid
    if left <= 0:
        raise ApiError(409, "Платёж уже оплачен")
    if body.transactionId:
        t = owned(db, u, Transaction, body.transactionId, "Операция не найдена")
        if db.scalar(select(PlannedSettlement.id).where(PlannedSettlement.transaction_id == t.id)):
            raise ApiError(409, "Эта операция уже привязана к платежу из плана")
        if body.amount:
            amount = to_minor(body.amount)
        else:
            paid_by_tx = fx.convert_on(db, abs(tx_amount(t)), t.currency, p.currency, t.user_booked_on or t.booked_on)
            if paid_by_tx is None:
                raise ApiError(422, "Нет курса, чтобы пересчитать сумму операции: укажите сумму")
            amount = min(paid_by_tx, left)
    else:
        account_id = _account(db, u, body.accountId) or p.account_id
        if account_id is None:
            raise ApiError(422, "Выберите счёт, с которого прошла оплата")
        amount = to_minor(body.amount) if body.amount else left
        on = date.fromisoformat(body.date) if body.date else as_of(u)
        sign = 1 if p.direction == "income" else -1
        acc = db.get(Account, account_id)
        # the amount is in the item's currency, the operation in the account's
        booked = fx.convert_on(db, amount, p.currency, acc.currency, on)
        if booked is None:
            raise ApiError(422, f"Нет курса для оплаты в {p.currency} со счёта в {acc.currency}")
        t = Transaction(user_id=u.id, account_id=account_id, booked_on=on, amount_minor=sign * booked, currency=acc.currency,
                        merchant=p.name, category_id=p.category_id or ("income" if sign > 0 else "other"),
                        category_source="user", needs_review=False, internal=False,
                        user_kind="income_other" if sign > 0 else "expense", source="manual",
                        dedup_key="manual-" + uuid.uuid4().hex)
        db.add(t)
        db.flush()
        db.add(TransactionEdit(user_id=u.id, transaction_id=t.id, action="create", before=None,
                               after={"date": on.isoformat(), "amount": to_major(sign * booked), "plannedId": str(p.id)}))
    if amount > left:
        raise ApiError(422, f"Сумма больше, чем осталось заплатить ({to_major(left)} {'₸' if p.currency == 'KZT' else p.currency})")
    link_settlement(db, u, p, t, amount, paid)
    matching.sync(db, u)  # an operation that pays a planned item does not pay an obligation as well
    db.commit()
    return planned_svc.out(db, p)
