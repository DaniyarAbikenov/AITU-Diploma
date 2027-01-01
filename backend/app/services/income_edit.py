"""Income sources: create, edit, a payout that is late, the operations that are its receipts."""
from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import as_of
from app.core.errors import ApiError
from app.core.inputs import parse_id
from app.core.money import to_major, to_minor
from app.domain.months import add_months, month_key
from app.domain.safe_to_spend import monthly_date
from app.domain.workdays import paid_on
from app.models import IncomeLink, IncomeSource, Transaction, User
from app.schemas import (
    IncomeReceiptOut,
    IncomeSourceIn,
    IncomeSourceOut,
    IncomeSourcePatch,
    LateAnswerIn,
    LinkCandidatesOut,
    Ok,
    PickReceiptIn,
)
from app.services import fx, income_links, matching
from app.services.accounts import tx_amount, tx_date
from app.services.plan_items import apply_decision, check_months, checked_season, monthly_amounts, own, preview_item

MONTHS_AHEAD = 24  # as plan_items.monthly_amounts


def _other_day(day: int | None, main: int) -> int | None:
    """A second day of a range: the same as the main one says nothing."""
    return None if day == main else day


def inc_out(i: IncomeSource, db: Session | None = None, u: User | None = None) -> IncomeSourceOut:
    out = IncomeSourceOut(id=str(i.id), name=i.name, amount=to_major(i.amount_minor), dayOfMonth=i.day_of_month, dayFrom=i.day_from,
                          confirmed=i.confirmed, rejected=i.rejected, detected=i.detected, kind=i.kind or "salary",
                          currency=i.currency or "KZT", startsAt=i.starts_at, endsAt=i.ends_at, season=i.season,
                          rate=1 if db is None else fx.factor(db, i.currency or "KZT") or 0,
                          amountMin=None if i.amount_min_minor is None else to_major(i.amount_min_minor),
                          amountMax=None if i.amount_max_minor is None else to_major(i.amount_max_minor))
    if i.varies:
        out.monthly = monthly_amounts(i, month_key(as_of(u)) if u is not None else month_key(as_of()),
                               lambda m: round(i.amount_minor * i.factor(m) / 100) * 100)
    if i.before_day_off:
        first = as_of(u).replace(day=1)
        for k in range(MONTHS_AHEAD):
            m = add_months(first, k)
            due = monthly_date(m.year, m.month, i.day_of_month)
            if (on := paid_on(due)) != due:
                out.paidOn[month_key(m)] = on.isoformat()
    if db is not None and u is not None:
        out.receipts = [_receipt(r) for r in income_links.receipts(db, u, i.id)]
    return out


def _receipt(r: income_links.Receipt) -> IncomeReceiptOut:
    t = r.transaction
    return IncomeReceiptOut(transactionId=str(t.id), date=tx_date(t).isoformat(), amount=to_major(tx_amount(t)),
                            currency=t.currency, merchant=t.merchant, period=r.link.period.isoformat())


def _check_range(i: IncomeSource) -> None:
    lo, hi = i.amount_min_minor, i.amount_max_minor
    if lo is not None and hi is not None and lo > hi:
        raise ApiError(422, "Нижняя граница дохода больше верхней")


def list_income_sources(db: Session, u: User) -> list[IncomeSourceOut]:
    rows = db.scalars(select(IncomeSource).where(IncomeSource.user_id == u.id).order_by(IncomeSource.day_of_month, IncomeSource.id))
    return [inc_out(i, db, u) for i in rows]


def add_income(db: Session, u: User, body: IncomeSourceIn) -> IncomeSourceOut:
    fx.require_rate(db, body.currency)
    i = IncomeSource(user_id=u.id, name=body.name.strip(), amount_minor=to_minor(body.amount), day_of_month=body.dayOfMonth, currency=body.currency,
                     day_from=_other_day(body.dayFrom, body.dayOfMonth),
                     amount_min_minor=None if body.amountMin is None else to_minor(body.amountMin),
                     amount_max_minor=None if body.amountMax is None else to_minor(body.amountMax), confirmed=True,
                     kind=body.kind)
    i.starts_at, i.ends_at, i.season = body.startsAt, body.endsAt, checked_season(None, body.season)
    check_months(i.starts_at, i.ends_at, "Последняя дата дохода раньше первой")
    _check_range(i)
    db.add(i)
    db.commit()
    return inc_out(i, db, u)


def update_income(db: Session, u: User, inc_id: int, body: IncomeSourcePatch) -> IncomeSourceOut:
    i = own(db, IncomeSource, inc_id, u, "Источник дохода")
    sent = body.model_fields_set
    if body.name:
        i.name = body.name.strip()
    if body.amount is not None:
        i.amount_minor = to_minor(body.amount)
    if body.dayOfMonth is not None:
        i.day_of_month = body.dayOfMonth
    if "dayFrom" in sent or body.dayOfMonth is not None:
        i.day_from = _other_day(body.dayFrom if "dayFrom" in sent else i.day_from, i.day_of_month)
    if body.kind:
        i.kind = body.kind
    if body.currency:
        fx.require_rate(db, body.currency)
        i.currency = body.currency
    if "amountMin" in sent:
        i.amount_min_minor = None if body.amountMin is None else to_minor(body.amountMin)
    if "amountMax" in sent:
        i.amount_max_minor = None if body.amountMax is None else to_minor(body.amountMax)
    if "startsAt" in sent:
        i.starts_at = body.startsAt
    if "endsAt" in sent:
        i.ends_at = body.endsAt
    if "startsAt" in sent or "endsAt" in sent:
        check_months(i.starts_at, i.ends_at, "Последняя дата дохода раньше первой")
    if "season" in sent:
        i.season = checked_season(None, body.season)
    _check_range(i)
    apply_decision(i, body)
    db.commit()
    return inc_out(i, db, u)


def answer_late(db: Session, u: User, inc_id: int, body: LateAnswerIn) -> IncomeSourceOut:
    i = own(db, IncomeSource, inc_id, u, "Источник дохода")
    today, period = as_of(u), date.fromisoformat(body.period)
    if not i.confirmed or i.rejected or not 0 <= (today - period).days <= income_links.MAX_SHIFT_DAYS \
            or period != monthly_date(period.year, period.month, i.day_of_month):
        raise ApiError(422, "Это не дата этого дохода за последний месяц")
    if body.answer == "delayed":
        until = date.fromisoformat(body.until) if body.until else None
        if until is None or not 1 <= (until - today).days <= income_links.MAX_SHIFT_DAYS:
            raise ApiError(422, "Выберите новую дату: с завтрашнего дня и не дальше месяца")
        i.late_period, i.late_until = period, until
    else:
        last = month_key(add_months(period.replace(day=1), -1))
        if i.starts_at and i.starts_at > last:  # it never paid
            i.rejected, i.confirmed = True, False
        else:
            i.ends_at = last
    db.commit()
    return inc_out(i, db, u)


def delete_income(db: Session, u: User, inc_id: int) -> Ok:
    i = own(db, IncomeSource, inc_id, u, "Источник дохода")
    db.execute(delete(IncomeLink).where(IncomeLink.income_id == i.id))
    db.delete(i)
    db.commit()
    return Ok()


def receipt_candidates(db: Session, u: User, inc_id: int, q: str | None, limit: int, offset: int) -> LinkCandidatesOut:
    i = own(db, IncomeSource, inc_id, u, "Источник дохода")
    key = matching.search_key(q or "")
    rows = [t for t in income_links.candidates(db, u) if matching.matches(key, matching.normalize(t.merchant))]
    rows.sort(key=lambda t: (tx_date(t), t.id), reverse=True)
    links = income_links.receipts(db, u)
    taken = {r.transaction.id: r.income.name for r in links if r.income.id != i.id}
    mine = frozenset(r.transaction.id for r in links if r.income.id == i.id)
    return LinkCandidatesOut(total=len(rows), items=[preview_item(t, taken, mine) for t in rows[offset:offset + limit]])


def pick_receipt(db: Session, u: User, inc_id: int, body: PickReceiptIn) -> IncomeSourceOut:
    i = own(db, IncomeSource, inc_id, u, "Источник дохода")
    if i.rejected:
        raise ApiError(409, "Доход отклонён")
    n = parse_id(body.transactionId)
    t = db.get(Transaction, n) if n else None
    if t is None or t.user_id != u.id:
        raise ApiError(404, "Операция не найдена")
    if all(x.id != t.id for x in income_links.candidates(db, u)):
        raise ApiError(422, "Эту операцию нельзя привязать: это не доход, свой перевод или отменённая операция")
    try:
        income_links.link(db, u, i, t, None if body.period is None else date.fromisoformat(body.period))
    except ValueError as e:
        raise ApiError(422, str(e)) from e
    db.commit()
    return inc_out(i, db, u)


def unlink_receipt(db: Session, u: User, inc_id: int, tx_id: int) -> IncomeSourceOut:
    i = own(db, IncomeSource, inc_id, u, "Источник дохода")
    gone = db.execute(delete(IncomeLink).where(IncomeLink.income_id == i.id, IncomeLink.transaction_id == tx_id)).rowcount
    if not gone:
        raise ApiError(404, "Связь не найдена")
    db.commit()
    return inc_out(i, db, u)
