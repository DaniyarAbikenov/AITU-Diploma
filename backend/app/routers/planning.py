from datetime import date

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import as_of
from app.core.db import get_db
from app.core.errors import ApiError
from app.core.inputs import Month, PathId, parse_id
from app.core.money import to_major, to_minor
from app.core.security import current_user
from app.insights.snapshot import Snapshot
from app.models import (
    Account,
    Goal,
    GoalContribution,
    IncomeLink,
    IncomeSource,
    Obligation,
    ObligationAmount,
    ObligationLink,
    ObligationMatchRule,
    ObligationPaidMark,
    PlannedPayment,
    SavingsMask,
    Transaction,
    User,
)
from app.schemas import (
    CalendarMonth,
    DtiPaymentOut,
    DtiPointOut,
    GoalContributionIn,
    GoalContributionOut,
    GoalFundOut,
    GoalIn,
    GoalPatch,
    GoalOut,
    GoalProjectionOut,
    IncomeReceiptOut,
    IncomeSourceIn,
    IncomeSourceOut,
    IncomeSourcePatch,
    LateAnswerIn,
    LinkCandidatesOut,
    CertificateDoneOut,
    CertificateIn,
    LoanNext,
    LoanOut,
    LoanPrepayIn,
    LoanPrepayOut,
    LoanScheduleRow,
    LoanPaymentOut,
    LoansOut,
    MatchPreviewIn,
    MatchPreviewItem,
    MatchPreviewOut,
    MatchRuleIn,
    MatchRuleOut,
    ObligationAmountIn,
    ObligationIn,
    ObligationOut,
    ObligationPatch,
    ObligationPaymentOut,
    ObligationsCalendarOut,
    Ok,
    PaymentHistoryItemOut,
    PaymentHistoryMonthOut,
    PickPaymentIn,
    PickReceiptIn,
    SavingsMaskIn,
    SavingsMaskOut,
    UnassignedLoanPaymentOut,
)
from app.services import dti as dti_svc
from app.services import debt_certificate
from app.services import loans as loans_svc
from app.services import categories as categories_svc
from app.services import goals as goal_svc
from app.services import fx, income_links, matching, sinking
from app.services import plan_money as pm
from app.services.accounts import eff_amount, eff_date, is_cashflow, tx_amount, tx_date
from app.services.ledger import add_months, month_key
from app.services.money_plan import covered_days
from app.services.safe_to_spend import monthly_date

router = APIRouter(tags=["planning"])


SEASONAL_KINDS = ("rent", "subscription", "utility", "tax", "education", "alimony")


def _monthly(item, month: str, amount) -> dict[str, int | float]:
    """The entered amount of each of the 24 months from `month` of an item that varies; 0 where it has no money."""
    start = int(month[:4]) * 12 + int(month[5:7]) - 1
    keys = (f"{y}-{m + 1:02d}" for y, m in (divmod(start + k, 12) for k in range(24)))
    return {k: to_major(amount(k)) if item.pays_in(k) else 0 for k in keys}


def _season(kind: str | None, season: list[float] | None) -> list[float] | None:
    """A profile as stored: None for "the same every month". `kind` is None for an income."""
    if season is None or all(abs(x - 1) < 1e-9 for x in season):
        return None
    if kind is not None and kind not in SEASONAL_KINDS:
        raise ApiError(422, "У этого платежа фиксированный график: сумма по сезону не задаётся")
    if not any(season):
        raise ApiError(422, "Хотя бы в одном месяце сумма должна быть больше нуля")
    return [round(x, 6) for x in season]


def ob_out(o: Obligation, db: Session | None = None, u: User | None = None,
           paid: dict[int, dict[str, int]] | None = None) -> ObligationOut:
    from app.routers.rules import rule_info
    from app.services import rules as rule_svc

    month = month_key(as_of(u)) if u is not None else month_key(as_of())
    out = ObligationOut(id=str(o.id), name=o.name, kind=o.kind, amount=to_major(o.amount_minor_in(month)),
                         stepAmount=to_major(o.step_minor_in(month)), season=o.season,
                         monthly=_monthly(o, month, o.amount_minor_in) if o.varies else None,
                         baseAmount=to_major(o.amount_minor), startsAt=o.starts_at, dayOfMonth=o.day_of_month, payUntil=o.pay_until,
                         amountHistory=[{"from": a.valid_from, "amount": to_major(a.amount_minor)}
                                        for a in sorted(o.amounts, key=lambda a: a.valid_from)],
                         endsAt=o.ends_at, confirmed=o.confirmed, rejected=o.rejected, detected=o.detected, categoryId=o.category_id,
                         debtLeft=None if o.debt_left_minor is None else to_major(o.debt_left_minor),
                         debtLeftOn=None if o.debt_left_on is None else o.debt_left_on.isoformat(),
                         principal=None if o.principal_minor is None else to_major(o.principal_minor),
                         interestRate=o.interest_rate, currency=o.currency or "KZT",
                         lateFee=None if o.late_fee_minor is None else to_major(o.late_fee_minor), lateRateDay=o.late_rate_day,
                         limitLevel=o.limit_level, rate=1 if db is None else fx.factor(db, o.currency or "KZT") or 0,
                         subItems=None if not o.sub_items else [{"name": i["name"], "amount": to_major(i["amount_minor"])}
                                                                for i in o.sub_items],
                         accountId=None if o.account_id is None else str(o.account_id),
                         amountEstimated=bool(o.amount_estimated))
    if db is not None and u is not None:
        out.rule = rule_info(db, u, "obligation", o.id)
        out.matchRules = _match_rules(db, o)
        out.linkedOperations = db.scalar(
            select(func.count()).select_from(ObligationLink)
            .join(Transaction, Transaction.id == ObligationLink.transaction_id)
            .where(ObligationLink.obligation_id == o.id, ObligationLink.rejected.is_(False), is_cashflow(), eff_amount < 0)) or 0
        for m, v in sorted((matching.paid_by_month(db, u) if paid is None else paid).get(o.id, {}).items()):
            c = rule_svc.compute(db, u, "obligation", o.id, m, as_of(u))
            # what is due in tenge: linked operations are summed in tenge, the payment may be in another currency
            due = fx.kzt(db, o.amount_minor_in(m), o.currency) if c is None or c.amount is None else int(c.amount * 100)
            out.paidByMonth[m], out.leftByMonth[m] = to_major(v), to_major(matching.left_minor(due, v))
        out.markedPaid = sorted(matching.marked_months(db, u).get(o.id, ()))
        out.leftByMonth.update(dict.fromkeys(out.markedPaid, 0))
    return out


def _apply_decision(row, body) -> None:
    """Confirm and reject are exclusive: confirming clears a rejection and the other way round."""
    if body.rejected:
        row.rejected, row.confirmed = True, False
    elif body.confirmed:
        row.confirmed, row.rejected = True, False
    else:
        if body.confirmed is False:
            row.confirmed = False
        if body.rejected is False:
            row.rejected = False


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


def _check_months(starts: str | None, ends: str | None, words: str = "Последний месяц платежа раньше первого") -> None:
    if starts and ends and ends < starts:
        raise ApiError(422, words)


def _own(db: Session, model, item_id: int, user: User, what: str):
    row = db.get(model, item_id)
    if not row or row.user_id != user.id:
        raise ApiError(404, f"{what} не найден(а)")
    return row


# ---- obligations
@router.get("/obligations", response_model=list[ObligationOut])
def obligations(u: User = Depends(current_user), db: Session = Depends(get_db)):
    paid = matching.paid_by_month(db, u)
    return [ob_out(o, db, u, paid) for o in db.scalars(select(Obligation).where(Obligation.user_id == u.id).order_by(Obligation.id))]


@router.get("/obligations/payment-history", response_model=list[PaymentHistoryMonthOut])
def payment_history(months: int = Query(default=6, ge=1, le=24), u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Confirmed payments of the current and the previous months, newest first: what was paid and what was not found."""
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


@router.put("/obligations/{ob_id}/paid-months/{month}", response_model=ObligationOut)
def mark_paid(ob_id: PathId, month: Month, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """The user's word that this month's payment is paid. Nothing is booked; the limit stops subtracting it."""
    o = _own(db, Obligation, ob_id, u, "Обязательство")
    if o.rejected:
        raise ApiError(409, "Платёж отклонён")
    if month > month_key(add_months(as_of(u).replace(day=1), 1)):
        raise ApiError(422, "Отметить можно прошлые месяцы, текущий и следующий")
    if month not in matching.marked_months(db, u).get(o.id, ()):
        db.add(ObligationPaidMark(user_id=u.id, obligation_id=o.id, month=month))
        db.commit()
    return ob_out(o, db, u)


@router.delete("/obligations/{ob_id}/paid-months/{month}", response_model=ObligationOut)
def unmark_paid(ob_id: PathId, month: Month, u: User = Depends(current_user), db: Session = Depends(get_db)):
    o = _own(db, Obligation, ob_id, u, "Обязательство")
    db.execute(delete(ObligationPaidMark).where(ObligationPaidMark.obligation_id == o.id, ObligationPaidMark.month == month))
    db.commit()
    return ob_out(o, db, u)


@router.post("/obligations", response_model=ObligationOut, status_code=201)
def add_obligation(body: ObligationIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    categories_svc.check(db, u.id, body.category)
    _check_months(body.startsAt, body.endsAt)
    parts = _sub_items(body.kind, body.subItems)
    season = _season(body.kind, body.season)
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


@router.patch("/obligations/{ob_id}", response_model=ObligationOut)
def update_obligation(ob_id: PathId, body: ObligationPatch, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Edit a regular payment (day 29–31 means the last day in shorter months) and/or confirm or reject it."""
    o = _own(db, Obligation, ob_id, u, "Обязательство")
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
        _check_months(o.starts_at, o.ends_at)
    if "category" in sent:
        categories_svc.check(db, u.id, body.category)
        o.category_id = body.category
    if "season" in sent:
        o.season = _season(o.kind, body.season)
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
    _apply_decision(o, body)
    matching.sync(db, u)
    db.commit()
    return ob_out(o, db, u)


MAX_AMOUNTS = 60


@router.put("/obligations/{ob_id}/amounts/{month}", response_model=ObligationOut)
def set_amount(ob_id: PathId, month: Month, body: ObligationAmountIn, u: User = Depends(current_user),
               db: Session = Depends(get_db)):
    """The amount from this month on. Earlier months keep their amount, so their history stays true."""
    o = _own(db, Obligation, ob_id, u, "Обязательство")
    row = next((a for a in o.amounts if a.valid_from == month), None)
    if row is None:
        if len(o.amounts) >= MAX_AMOUNTS:
            raise ApiError(422, f"Не больше {MAX_AMOUNTS} изменений суммы у одного платежа")
        o.amounts.append(ObligationAmount(user_id=u.id, valid_from=month, amount_minor=to_minor(body.amount)))
    else:
        row.amount_minor = to_minor(body.amount)
    db.commit()
    return ob_out(o, db, u)


@router.delete("/obligations/{ob_id}/amounts/{month}", response_model=ObligationOut)
def delete_amount(ob_id: PathId, month: Month, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Take a change back: the previous amount applies again from that month."""
    o = _own(db, Obligation, ob_id, u, "Обязательство")
    row = next((a for a in o.amounts if a.valid_from == month), None)
    if row is None:
        raise ApiError(404, "Изменение суммы не найдено")
    o.amounts.remove(row)
    db.commit()
    return ob_out(o, db, u)


@router.delete("/obligations/{ob_id}", response_model=Ok)
def delete_obligation(ob_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    o = _own(db, Obligation, ob_id, u, "Обязательство")
    matching.drop_obligation(db, o.id)
    db.delete(o)
    matching.sync(db, u)
    db.commit()
    return Ok()


# ---- masks: which operations pay an obligation
MAX_RULES = 30
PREVIEW_ITEMS = 50


def _match_rules(db: Session, o: Obligation) -> list[MatchRuleOut]:
    counts = dict(db.execute(select(ObligationLink.rule_id, func.count()).where(
        ObligationLink.obligation_id == o.id, ObligationLink.rejected.is_(False)).group_by(ObligationLink.rule_id)).all())
    rows = db.scalars(select(ObligationMatchRule).where(ObligationMatchRule.obligation_id == o.id)
                      .order_by(ObligationMatchRule.id))
    return [MatchRuleOut(id=str(r.id), pattern=r.pattern, operations=counts.get(r.id, 0)) for r in rows]


def _own_rule(db: Session, o: Obligation, rule_id: int) -> ObligationMatchRule:
    r = db.get(ObligationMatchRule, rule_id)
    if r is None or r.obligation_id != o.id:
        raise ApiError(404, "Правило не найдено")
    return r


def _mask(db: Session, o: Obligation, pattern: str, rule_id: int | None = None) -> str:
    try:
        key = matching.mask_key(pattern)
    except ValueError as e:
        raise ApiError(422, str(e)) from None
    same = db.scalar(select(ObligationMatchRule).where(ObligationMatchRule.obligation_id == o.id,
                                                       ObligationMatchRule.pattern_key == key))
    if same is not None and same.id != rule_id:
        raise ApiError(409, "Такая маска у этого платежа уже есть")
    return key


@router.post("/obligations/match-preview", response_model=MatchPreviewOut)
def match_preview(body: MatchPreviewIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Search by a mask without saving: which operations it would link and which of them belong to another payment."""
    try:
        key = matching.mask_key(body.pattern)
    except ValueError as e:
        return MatchPreviewOut(error=str(e))

    def fits(t: Transaction) -> bool:
        return matching.matches(key, matching.normalize(t.merchant))

    found = sorted((t for t in matching.candidates(db, u) if fits(t)), key=lambda t: (tx_date(t), t.id), reverse=True)
    total_text = sum(fits(t) for t in db.scalars(select(Transaction).where(Transaction.user_id == u.id)))
    taken = {p.transaction.id: p.obligation.name for p in matching.paid_links(db, u)
             if str(p.obligation.id) != body.obligationId}
    return MatchPreviewOut(total=len(found), skipped=total_text - len(found),
                           items=[_item(t, taken) for t in found[:PREVIEW_ITEMS]])


def _item(t: Transaction, taken: dict[int, str], mine: frozenset[int] = frozenset()) -> MatchPreviewItem:
    return MatchPreviewItem(transactionId=str(t.id), date=tx_date(t).isoformat(), amount=to_major(tx_amount(t)),
                            currency=t.currency, merchant=t.merchant, linkedTo=taken.get(t.id), linked=t.id in mine)


@router.post("/obligations/{ob_id}/match-rules", response_model=ObligationOut, status_code=201)
def add_match_rule(ob_id: PathId, body: MatchRuleIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Add a mask: it is applied to every existing operation at once and to the future imports."""
    o = _own(db, Obligation, ob_id, u, "Обязательство")
    if len(_match_rules(db, o)) >= MAX_RULES:
        raise ApiError(422, f"Не больше {MAX_RULES} масок на один платёж")
    db.add(ObligationMatchRule(user_id=u.id, obligation_id=o.id, pattern=body.pattern.strip(),
                               pattern_key=_mask(db, o, body.pattern)))
    matching.sync(db, u)
    db.commit()
    return ob_out(o, db, u)


@router.patch("/obligations/{ob_id}/match-rules/{rule_id}", response_model=ObligationOut)
def update_match_rule(ob_id: PathId, rule_id: PathId, body: MatchRuleIn, u: User = Depends(current_user),
                      db: Session = Depends(get_db)):
    o = _own(db, Obligation, ob_id, u, "Обязательство")
    r = _own_rule(db, o, rule_id)
    r.pattern_key, r.pattern = _mask(db, o, body.pattern, r.id), body.pattern.strip()
    matching.sync(db, u)
    db.commit()
    return ob_out(o, db, u)


@router.delete("/obligations/{ob_id}/match-rules/{rule_id}", response_model=ObligationOut)
def delete_match_rule(ob_id: PathId, rule_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Removes the mask and the links it made; the operations stay."""
    o = _own(db, Obligation, ob_id, u, "Обязательство")
    db.delete(_own_rule(db, o, rule_id))
    matching.sync(db, u)
    db.commit()
    return ob_out(o, db, u)


@router.get("/obligations/{ob_id}/payments", response_model=list[ObligationPaymentOut])
def obligation_payments(ob_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Operations linked to the payment, newest first; rejected ones are marked."""
    o = _own(db, Obligation, ob_id, u, "Обязательство")
    masks = dict(db.execute(select(ObligationMatchRule.id, ObligationMatchRule.pattern).where(
        ObligationMatchRule.obligation_id == o.id)).all())
    rows = [p for p in matching.paid_links(db, u, include_rejected=True) if p.obligation.id == o.id]
    rows.sort(key=lambda p: (tx_date(p.transaction), p.transaction.id), reverse=True)
    return [ObligationPaymentOut(transactionId=str(p.transaction.id), date=tx_date(p.transaction).isoformat(),
                                 amount=to_major(tx_amount(p.transaction)), currency=p.transaction.currency,
                                 merchant=p.transaction.merchant, month=p.month, pattern=masks.get(p.link.rule_id),
                                 rejected=p.link.rejected, manual=p.link.manual) for p in rows]


@router.get("/obligations/{ob_id}/payment-candidates", response_model=LinkCandidatesOut)
def payment_candidates(ob_id: PathId, q: str | None = Query(default=None, max_length=200),
                       limit: int = Query(default=20, ge=1, le=100), offset: int = Query(default=0, ge=0, le=10**9),
                       u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Past operations the user can pick as payments, newest first; `q` is a mask without the length limit."""
    o = _own(db, Obligation, ob_id, u, "Обязательство")
    key = matching.search_key(q or "")
    rows = [t for t in matching.candidates(db, u) if matching.matches(key, matching.normalize(t.merchant))]
    rows.sort(key=lambda t: (tx_date(t), t.id), reverse=True)
    links = matching.paid_links(db, u)
    taken = {p.transaction.id: p.obligation.name for p in links if p.obligation.id != o.id}
    mine = frozenset(p.transaction.id for p in links if p.obligation.id == o.id)
    return LinkCandidatesOut(total=len(rows), items=[_item(t, taken, mine) for t in rows[offset:offset + limit]])


@router.post("/obligations/{ob_id}/payments", response_model=ObligationOut, status_code=201)
def pick_payment(ob_id: PathId, body: PickPaymentIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Link one existing operation by hand; nothing new is booked. A link to another payment moves here."""
    o = _own(db, Obligation, ob_id, u, "Обязательство")
    if o.rejected:
        raise ApiError(409, "Платёж отклонён")
    n = parse_id(body.transactionId)
    t = db.get(Transaction, n) if n else None
    if t is None or t.user_id != u.id:
        raise ApiError(404, "Операция не найдена")
    if all(x.id != t.id for x in matching.candidates(db, u)):
        raise ApiError(422, "Эту операцию нельзя привязать: поступление, свой перевод, отменённая или уже в плановой статье")
    matching.pick(db, u, o, t)
    db.commit()
    return ob_out(o, db, u)


def _link(db: Session, o: Obligation, tx_id: int) -> ObligationLink:
    x = db.scalar(select(ObligationLink).where(ObligationLink.obligation_id == o.id, ObligationLink.transaction_id == tx_id))
    if x is None:
        raise ApiError(404, "Привязка не найдена")
    return x


@router.post("/obligations/{ob_id}/payments/{tx_id}/reject", response_model=Ok)
def reject_payment(ob_id: PathId, tx_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Not this payment: the pair is never linked by a rule again."""
    o = _own(db, Obligation, ob_id, u, "Обязательство")
    matching.unlink(db, u, _link(db, o, tx_id), db.get(Transaction, tx_id))
    db.commit()
    return Ok()


@router.post("/obligations/{ob_id}/payments/{tx_id}/restore", response_model=Ok)
def restore_payment(ob_id: PathId, tx_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Forget the rejection: the rules decide again."""
    o = _own(db, Obligation, ob_id, u, "Обязательство")
    x = _link(db, o, tx_id)
    if x.rejected:
        db.delete(x)
        matching.sync(db, u)
        db.commit()
    return Ok()


def _monthly_income(db: Session, u: User, confirmed_only: bool = False) -> float:
    stmt = select(IncomeSource).where(IncomeSource.user_id == u.id, IncomeSource.rejected.is_(False))
    if confirmed_only:
        stmt = stmt.where(IncomeSource.confirmed.is_(True))
    month = month_key(as_of(u))
    return sum(pm.inc_minor(db, i, month) for i in db.scalars(stmt)) / 100


@router.get("/obligations/calendar", response_model=ObligationsCalendarOut)
def calendar(months: int = 12, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Planned payments for the next `months` months, starting with the month after today."""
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


@router.get("/obligations/dti-history", response_model=list[DtiPointOut])
def dti_history(months: int = 12, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Debt-to-income per completed month (services/dti: payments from the operations over the income earned in the
    month). Months without usable income get dti=null with the reason; above 100 % → "check"."""
    cur = as_of(u).replace(day=1)
    keys = [month_key(add_months(cur, -k)) for k in range(max(1, min(months, 36)), 0, -1)]
    out = []
    for m in dti_svc.months(db, u, keys).values():
        if not m.has_data:
            continue  # no data at all: a gap, not a 0 %
        out.append(DtiPointOut(month=m.key, dti=m.ratio, debt=to_major(m.debt), extra=to_major(m.extra),
                               income=to_major(m.income),
                               expectedIncome=None if m.expected is None else to_major(m.expected),
                               payments=len(m.payments), status=m.status,
                               level=None if m.ratio is None else dti_svc.level(m.ratio),
                               okBelow=dti_svc.OK_BELOW, riskFrom=dti_svc.RISK_FROM))
    return out


@router.get("/obligations/dti-payments", response_model=list[DtiPaymentOut])
def dti_payments(month: Month, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Operations counted as debt payments in a month, so the user can spot and re-type a wrong one."""
    m = dti_svc.month(db, u, month)
    return [DtiPaymentOut(id=str(p.id), date=p.on.isoformat(), merchant=p.merchant, amount=to_major(p.amount))
            for p in m.payments]


# ---- loans and instalments (services/loans)
@router.get("/loans", response_model=LoansOut)
def loans_list(u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Loans and instalments with the debt left, the planned and early parts of their payments, and the payments that
    fit several loans and wait for the user's pick (POST /obligations/{id}/payments links one)."""
    from app.services import plan_money as pm

    month = month_key(as_of(u))
    parts = loans_svc.allocate(db, u)
    tx = {t.id: t for t in db.scalars(select(Transaction).where(
        Transaction.id.in_([p.transaction_id for p in parts]))).all()} if parts else {}
    obs = db.scalars(select(Obligation).where(Obligation.user_id == u.id, Obligation.rejected.is_(False),
                                              Obligation.kind.in_(loans_svc.LOAN_KINDS)).order_by(Obligation.id)).all()
    items, total, known, extra_month = [], 0, 0, 0
    for o in obs:
        b = loans_svc.balance(db, u, o, parts)
        mine = sorted((p for p in parts if p.obligation_id == o.id), key=lambda p: (p.on, p.transaction_id), reverse=True)
        pay = loans_svc.due_minor(db, u, o, month) or pm.ob_minor(db, o, month)
        closes = None
        if b.value is not None and (n := loans_svc.months_to_close(b.value, pay, o.interest_rate if o.kind == "credit" else 0)) is not None:
            # this month's payment still to come counts as the first of them
            start = as_of(u).replace(day=1) if not any(p.month == month and p.planned for p in mine) else add_months(as_of(u).replace(day=1), 1)
            closes = None if n == 0 else month_key(add_months(start, n - 1))
        rate = o.interest_rate if o.kind == "credit" else 0
        paid_now = any(p.month == month and p.planned for p in mine)
        first = as_of(u).replace(day=1) if not paid_now else add_months(as_of(u).replace(day=1), 1)
        rows = loans_svc.schedule(b.value, pay, rate, first, o.day_of_month) if b.value else []
        due_on = rows[0].on if rows else loans_svc.schedule(10**12, max(pay, 1), 0, first, o.day_of_month, 1)[0].on
        nxt = LoanNext(date=due_on.isoformat(), amount=to_major(rows[0].payment if rows else pay),
                       overdue=due_on < as_of(u)) if pay and not (b.value is not None and b.value <= 0) else None
        this_month = sum(p.extra for p in mine if month_key(p.on) == month)
        extra_month += this_month
        if b.value is not None:
            total, known = total + b.value, known + 1
        items.append(LoanOut(
            id=str(o.id), name=o.name, kind=o.kind, confirmed=o.confirmed, payment=to_major(pay), dayOfMonth=o.day_of_month,
            principal=None if o.principal_minor is None else to_major(fx.kzt(db, o.principal_minor, o.currency)),
            interestRate=o.interest_rate, debtTyped=None if b.checkpoint is None else to_major(b.checkpoint),
            debtTypedOn=None if b.checkpoint_on is None else b.checkpoint_on.isoformat(),
            debtLeft=None if b.value is None else to_major(b.value), debtEstimated=b.estimated,
            certificateOn=o.certificate_on.isoformat() if o.certificate_on else None,
            overdue=None if o.overdue_minor is None else to_major(fx.kzt(db, o.overdue_minor, o.currency)),
            plannedPaid=to_major(b.planned_paid), extraPaid=to_major(b.extra_paid), interest=to_major(b.interest),
            extraThisMonth=to_major(this_month), extraTotal=to_major(sum(p.extra for p in mine)), endsAt=o.ends_at,
            closesAt=closes, next=nxt, lateFee=None if o.late_fee_minor is None else to_major(o.late_fee_minor),
            lateRateDay=o.late_rate_day,
            lateExample=None if (ex := loans_svc.late_example(pay, o.late_fee_minor, o.late_rate_day)) is None else to_major(round(ex / 100) * 100),
            schedule=[LoanScheduleRow(n=r.n, month=month_key(r.on), date=r.on.isoformat(), payment=to_major(r.payment),
                                      interest=to_major(r.interest), principal=to_major(r.principal), left=to_major(r.left))
                      for r in rows],
            scheduleInterest=to_major(round(sum(r.interest for r in rows) / 100) * 100) if rows else None,
            payments=[LoanPaymentOut(transactionId=str(p.transaction_id), date=p.on.isoformat(),
                                     merchant=(tx[p.transaction_id].merchant or "") if p.transaction_id in tx else "",
                                     month=p.month, paid=to_major(p.paid), planned=to_major(p.planned),
                                     extra=to_major(p.extra)) for p in mine[:24]]))
    waiting = [UnassignedLoanPaymentOut(transactionId=str(x.transaction.id), date=tx_date(x.transaction).isoformat(),
                                        merchant=x.transaction.merchant or "",
                                        amount=to_major(matching.kzt_minor(db, x.transaction) or 0),
                                        loans=[str(o.id) for o in x.loans])
               for x in sorted(loans_svc.unassigned(db, u), key=lambda x: (tx_date(x.transaction), x.transaction.id), reverse=True)]
    return LoansOut(items=items, debtLeft=to_major(total) if known else None, known=known,
                    extraThisMonth=to_major(extra_month), unassigned=waiting)


@router.post("/loans/certificate", response_model=CertificateDoneOut)
def apply_certificate(body: CertificateIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Save the debts the person confirmed from a bank's certificate (the preview of POST /imports/preview). The file
    is not sent again and not kept."""
    updated, created = debt_certificate.apply(db, u, body.issuedOn, body.items)
    db.commit()
    return CertificateDoneOut(updated=updated, created=created)


@router.post("/loans/{ob_id}/prepay", response_model=LoanPrepayOut)
def loan_prepay(ob_id: PathId, body: LoanPrepayIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """«What if I repay early»: the schedule without and with it (services/loans.prepay). Nothing is saved."""
    from app.services import plan_money as pm

    o = _own(db, Obligation, ob_id, u, "Обязательство")
    if o.kind not in loans_svc.LOAN_KINDS:
        raise ApiError(404, "Кредит не найден")
    b = loans_svc.balance(db, u, o)
    if b.value is None:
        raise ApiError(422, "Укажите остаток долга, тогда можно считать досрочное погашение")
    month = month_key(as_of(u))
    pay = loans_svc.due_minor(db, u, o, month) or pm.ob_minor(db, o, month)
    r = loans_svc.prepay(b.value, pay, o.interest_rate if o.kind == "credit" else 0, body.afterPayments,
                         to_minor(body.amount), body.mode)
    return LoanPrepayOut(debtAtRepayment=to_major(r.left_at), paid=to_major(r.paid), paymentBefore=to_major(r.payment_before),
                         paymentAfter=to_major(r.payment_after), monthsBefore=r.months_before, monthsAfter=r.months_after,
                         interestBefore=to_major(r.interest_before), interestAfter=to_major(r.interest_after),
                         interestSaved=to_major(round(max(0, r.interest_before - r.interest_after) / 100) * 100))


# ---- savings top-ups counted as spending
def _savings_masks(db: Session, u: User) -> list[SavingsMaskOut]:
    counted = [matching.normalize(m) for m in db.scalars(
        select(Transaction.merchant).where(Transaction.user_id == u.id, Transaction.savings_topup.is_(True)))]
    rows = db.scalars(select(SavingsMask).where(SavingsMask.user_id == u.id).order_by(SavingsMask.id))
    return [SavingsMaskOut(id=str(r.id), pattern=r.pattern,
                           operations=sum(matching.matches(r.pattern_key, m) for m in counted)) for r in rows]


@router.get("/savings-masks", response_model=list[SavingsMaskOut])
def savings_masks(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return _savings_masks(db, u)


@router.post("/savings-masks", response_model=list[SavingsMaskOut], status_code=201)
def add_savings_mask(body: SavingsMaskIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Outgoing operations whose description matches are top-ups of savings and count as spending."""
    try:
        key = matching.mask_key(body.pattern)
    except ValueError as e:
        raise ApiError(422, str(e)) from e
    rows = list(db.scalars(select(SavingsMask).where(SavingsMask.user_id == u.id)))
    if any(r.pattern_key == key for r in rows):
        raise ApiError(409, "Такая маска уже есть")
    if len(rows) >= 20:
        raise ApiError(422, "Не больше 20 масок")
    db.add(SavingsMask(user_id=u.id, pattern=body.pattern.strip(), pattern_key=key))
    matching.sync(db, u)
    db.commit()
    return _savings_masks(db, u)


@router.delete("/savings-masks/{mask_id}", response_model=list[SavingsMaskOut])
def delete_savings_mask(mask_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(_own(db, SavingsMask, mask_id, u, "Маска"))
    matching.sync(db, u)
    db.commit()
    return _savings_masks(db, u)


# ---- income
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
        out.monthly = _monthly(i, month_key(as_of(u)) if u is not None else month_key(as_of()),
                               lambda m: round(i.amount_minor * i.factor(m) / 100) * 100)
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


@router.get("/income-sources", response_model=list[IncomeSourceOut])
def income_sources(u: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(IncomeSource).where(IncomeSource.user_id == u.id).order_by(IncomeSource.day_of_month, IncomeSource.id))
    return [inc_out(i, db, u) for i in rows]


@router.post("/income-sources", response_model=IncomeSourceOut, status_code=201)
def add_income(body: IncomeSourceIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """A payout the user enters (for example the second salary payment of the month). Confirmed by definition."""
    fx.require_rate(db, body.currency)
    i = IncomeSource(user_id=u.id, name=body.name.strip(), amount_minor=to_minor(body.amount), day_of_month=body.dayOfMonth, currency=body.currency,
                     day_from=_other_day(body.dayFrom, body.dayOfMonth),
                     amount_min_minor=None if body.amountMin is None else to_minor(body.amountMin),
                     amount_max_minor=None if body.amountMax is None else to_minor(body.amountMax), confirmed=True,
                     kind=body.kind)
    i.starts_at, i.ends_at, i.season = body.startsAt, body.endsAt, _season(None, body.season)
    _check_months(i.starts_at, i.ends_at, "Последняя выплата раньше первой")
    _check_range(i)
    db.add(i)
    db.commit()
    return inc_out(i, db, u)


@router.patch("/income-sources/{inc_id}", response_model=IncomeSourceOut)
def update_income(inc_id: PathId, body: IncomeSourcePatch, u: User = Depends(current_user), db: Session = Depends(get_db)):
    i = _own(db, IncomeSource, inc_id, u, "Источник дохода")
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
        _check_months(i.starts_at, i.ends_at, "Последняя выплата раньше первой")
    if "season" in sent:
        i.season = _season(None, body.season)
    _check_range(i)
    _apply_decision(i, body)
    db.commit()
    return inc_out(i, db, u)


@router.post("/income-sources/{inc_id}/late", response_model=IncomeSourceOut)
def answer_late(inc_id: PathId, body: LateAnswerIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """The answer to «the payout did not come»: only the user takes an income out of the limit, never the app."""
    i = _own(db, IncomeSource, inc_id, u, "Источник дохода")
    today, period = as_of(u), date.fromisoformat(body.period)
    if not i.confirmed or i.rejected or not 0 <= (today - period).days <= income_links.MAX_SHIFT_DAYS \
            or period != monthly_date(period.year, period.month, i.day_of_month):
        raise ApiError(422, "Это не дата выплаты этого дохода за последний месяц")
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


@router.delete("/income-sources/{inc_id}", response_model=Ok)
def delete_income(inc_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    i = _own(db, IncomeSource, inc_id, u, "Источник дохода")
    db.execute(delete(IncomeLink).where(IncomeLink.income_id == i.id))
    db.delete(i)
    db.commit()
    return Ok()


@router.get("/income-sources/{inc_id}/receipt-candidates", response_model=LinkCandidatesOut)
def receipt_candidates(inc_id: PathId, q: str | None = Query(default=None, max_length=200),
                       limit: int = Query(default=20, ge=1, le=100), offset: int = Query(default=0, ge=0, le=10**9),
                       u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Income operations the user can pick as this payout, newest first; `q` is a mask without the length limit."""
    i = _own(db, IncomeSource, inc_id, u, "Источник дохода")
    key = matching.search_key(q or "")
    rows = [t for t in income_links.candidates(db, u) if matching.matches(key, matching.normalize(t.merchant))]
    rows.sort(key=lambda t: (tx_date(t), t.id), reverse=True)
    links = income_links.receipts(db, u)
    taken = {r.transaction.id: r.income.name for r in links if r.income.id != i.id}
    mine = frozenset(r.transaction.id for r in links if r.income.id == i.id)
    return LinkCandidatesOut(total=len(rows), items=[_item(t, taken, mine) for t in rows[offset:offset + limit]])


@router.post("/income-sources/{inc_id}/receipts", response_model=IncomeSourceOut, status_code=201)
def pick_receipt(inc_id: PathId, body: PickReceiptIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """This existing operation is that payout; nothing new is booked. A link to another payout moves here."""
    i = _own(db, IncomeSource, inc_id, u, "Источник дохода")
    if i.rejected:
        raise ApiError(409, "Доход отклонён")
    n = parse_id(body.transactionId)
    t = db.get(Transaction, n) if n else None
    if t is None or t.user_id != u.id:
        raise ApiError(404, "Операция не найдена")
    if all(x.id != t.id for x in income_links.candidates(db, u)):
        raise ApiError(422, "Эту операцию нельзя привязать: это не поступление, свой перевод или отменённая операция")
    try:
        income_links.link(db, u, i, t, None if body.period is None else date.fromisoformat(body.period))
    except ValueError as e:
        raise ApiError(422, str(e)) from e
    db.commit()
    return inc_out(i, db, u)


@router.delete("/income-sources/{inc_id}/receipts/{tx_id}", response_model=IncomeSourceOut)
def unlink_receipt(inc_id: PathId, tx_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    i = _own(db, IncomeSource, inc_id, u, "Источник дохода")
    gone = db.execute(delete(IncomeLink).where(IncomeLink.income_id == i.id, IncomeLink.transaction_id == tx_id)).rowcount
    if not gone:
        raise ApiError(404, "Связь не найдена")
    db.commit()
    return inc_out(i, db, u)


# ---- goals
def _contribution(db: Session, c: GoalContribution) -> GoalContributionOut:
    out = GoalContributionOut(id=str(c.id), date=c.on.isoformat(), amount=to_major(c.applied_minor), note=c.note)
    t = db.get(Transaction, c.transaction_id) if c.transaction_id else None
    if t is not None:
        out.transactionId = str(t.id)
        for x in goal_svc.legs(db, t):
            if x.amount_minor < 0:
                out.fromAccountId = str(x.account_id)
            else:
                out.toAccountId = str(x.account_id)
    return out


def projection_out(g: Goal, o: "goal_svc.Outlook") -> GoalProjectionOut:
    return GoalProjectionOut(goalId=str(g.id), etaMonth=o.eta_month, requiredMonthly=to_major(o.required_minor),
                             onTrack=o.on_track, pace=o.pace, paceMonthly=to_major(o.pace_minor),
                             actualMonthly=to_major(o.actual_minor) if o.actual_minor is not None else None,
                             actualMonths=o.actual_months, plannedMonthly=to_major(o.planned_minor),
                             monthsLeft=o.months_left, left=to_major(o.left_minor), reached=o.reached)


def _why(value: str | None) -> str | None:
    return (value or "").strip() or None


def own_reader(request: Request, u: User) -> bool:
    """The person reads their own data: not staff with X-View-As and not an admin signed in as them."""
    who = getattr(request.state, "principal", None)
    actor = getattr(request.state, "actor", None) or {}
    return who is not None and who.id == u.id and not actor.get("imp")


def goal_out(db: Session, g: Goal, u: User, personal: bool = False) -> GoalOut:
    """`personal`: the goal's «зачем» is shown only to its owner (own_reader), never to staff."""
    today = as_of(u)
    lk = goal_svc.linked(db, g, today)
    o = goal_svc.outlook(db, g, today, lk=lk)  # the one owner of saved, pace, date and monthly amount (SoT-013)
    saved = o.saved_minor
    rows = list(db.scalars(select(GoalContribution).where(GoalContribution.goal_id == g.id)
                           .order_by(GoalContribution.on.desc(), GoalContribution.id.desc())))
    month = month_key(today)
    this_month = lk.month_minor if lk is not None else sum(c.applied_minor for c in rows if month_key(c.on) == month)
    out = GoalOut(id=str(g.id), name=g.name, target=to_major(g.target_minor), saved=to_major(saved),
                  monthly=to_major(g.monthly_minor), deadline=g.deadline,
                  projection=projection_out(g, o),
                  contributions=[_contribution(db, c) for c in rows], savedThisMonth=to_major(this_month),
                  why=g.why if personal else None, isReserve=bool(g.is_reserve))
    if g.planned_id is not None and (p := db.get(PlannedPayment, g.planned_id)) is not None:
        c = sinking.contribution(g.target_minor, max(0, saved - this_month), today, p.due_on)  # as the limit reads it
        out.plannedId = str(p.id)
        out.fund = GoalFundOut(due=p.due_on.isoformat(), status=c.status, contribution=to_major(c.monthly_minor),
                               monthsLeft=c.months_left)
    if lk is not None:
        a = lk.account
        out.linked, out.accountId, out.accountName, out.accountKind = True, str(a.id), a.name, a.kind
        out.accountCurrency = a.currency
        out.accountBalanceAsOf = lk.as_of if lk.balance_minor is not None else None
    return out


def _goal_account(db: Session, u: User, value: str | None):
    if value is None:
        return None
    a = db.get(Account, n) if (n := parse_id(value)) else None
    if a is None or a.user_id != u.id:
        raise ApiError(404, "Счёт не найден")
    return a


@router.get("/goals", response_model=list[GoalOut])
def goals(request: Request, u: User = Depends(current_user), db: Session = Depends(get_db)):
    mine = own_reader(request, u)
    return [goal_out(db, g, u, mine) for g in db.scalars(select(Goal).where(Goal.user_id == u.id).order_by(Goal.id))]


@router.post("/goals", response_model=Ok, status_code=201)
def add_goal(body: GoalIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    acc = _goal_account(db, u, body.accountId)
    g = Goal(user_id=u.id, name=body.name, target_minor=to_minor(body.target), saved_minor=to_minor(body.saved),
             monthly_minor=to_minor(body.monthly), deadline=body.deadline, why=_why(body.why),
             is_reserve=body.isReserve)
    db.add(g)
    db.flush()
    if acc is not None:
        goal_svc.link(db, g, acc, as_of(u))
        matching.sync(db, u)  # money into a goal's deposit is never spending; into a savings account it stays spending
    db.commit()
    return Ok()


@router.patch("/goals/{goal_id}", response_model=GoalOut)
def update_goal(request: Request, goal_id: PathId, body: GoalPatch, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Change a goal. `accountId` links it to an account (its balance becomes the saved amount); null unlinks it and
    keeps the last known balance as the saved amount."""
    g = _own(db, Goal, goal_id, u, "Цель")
    sent = body.model_fields_set
    if g.planned_id is not None and any(getattr(body, f) is not None for f in ("target", "monthly", "deadline")):
        raise ApiError(409, "Сумма, срок и взнос копилки меняются вместе с платежом в «Платежах и доходах»")
    if "accountId" in sent:
        goal_svc.link(db, g, _goal_account(db, u, body.accountId), as_of(u))
        db.flush()
        matching.sync(db, u)  # the savings rule of the account may have changed with the link
    if body.name is not None:
        g.name = body.name.strip() or g.name
    if body.target is not None:
        g.target_minor = to_minor(body.target)
    if body.monthly is not None:
        g.monthly_minor = to_minor(body.monthly)
    if body.deadline is not None:
        g.deadline = body.deadline
    if "why" in sent:
        g.why = _why(body.why)
    if body.isReserve is not None:
        g.is_reserve = body.isReserve
    db.commit()
    return goal_out(db, g, u, own_reader(request, u))


@router.delete("/goals/{goal_id}", response_model=Ok)
def delete_goal(goal_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    g = _own(db, Goal, goal_id, u, "Цель")
    if g.planned_id is not None:
        raise ApiError(409, "Копилка удаляется вместе с платежом или когда платёж перестаёт быть годовым и обязательным")
    goal_svc.drop_goal(db, g.id)  # the operations stay
    linked = g.account_id is not None
    db.delete(g)
    if linked:
        db.flush()
        matching.sync(db, u)  # the account is no longer for a goal: its own savings rule applies again
    db.commit()
    return Ok()


@router.post("/goals/{goal_id}/contributions", response_model=GoalOut, status_code=201)
def add_contribution(request: Request, goal_id: PathId, body: GoalContributionIn, u: User = Depends(current_user),
                     db: Session = Depends(get_db)):
    """Money already set aside. A move between accounts is POST /transfers with goalId."""
    g = _own(db, Goal, goal_id, u, "Цель")
    goal_svc.not_linked(db, g)
    on = date.fromisoformat(body.date)
    if on > as_of(u):
        raise ApiError(422, "Вложение не может быть в будущем")
    goal_svc.contribute(db, g, to_minor(body.amount), on, note=(body.note or "").strip() or None)
    db.commit()
    return goal_out(db, g, u, own_reader(request, u))


@router.delete("/goals/{goal_id}/contributions/{contribution_id}", response_model=GoalOut)
def delete_contribution(request: Request, goal_id: PathId, contribution_id: PathId, u: User = Depends(current_user),
                        db: Session = Depends(get_db)):
    """Take the money out of the goal. A transfer behind it stays among the operations."""
    g = _own(db, Goal, goal_id, u, "Цель")
    c = db.get(GoalContribution, contribution_id)
    if c is None or c.goal_id != g.id:
        raise ApiError(404, "Вложение не найдено")
    goal_svc.withdraw(db, c)
    db.commit()
    return goal_out(db, g, u, own_reader(request, u))


_ = date  # (date kept for type-checkers on query params)
