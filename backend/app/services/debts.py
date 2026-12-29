"""Loans and the debt load: balances, early repayment, the debt certificate, debt-to-income by month."""
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import as_of
from app.core.errors import ApiError
from app.core.money import to_major, to_minor
from app.domain.months import add_months, month_key
from app.models import Obligation, Transaction, User
from app.schemas import (
    CertificateDoneOut,
    CertificateIn,
    DtiPaymentOut,
    DtiPointOut,
    LoanCloseIn,
    LoanNext,
    LoanOut,
    LoanPaymentOut,
    LoanPrepayIn,
    LoanPrepayOut,
    LoanScheduleRow,
    LoansOut,
    UnassignedLoanPaymentOut,
)
from app.services import debt_certificate, fx, matching
from app.services import dti as dti_svc
from app.services import loans as loans_svc
from app.services import plan_money as pm
from app.services.accounts import tx_date
from app.services.plan_items import own


def dti_history(db: Session, u: User, months: int) -> list[DtiPointOut]:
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


def dti_payments(db: Session, u: User, month: str) -> list[DtiPaymentOut]:
    m = dti_svc.month(db, u, month)
    return [DtiPaymentOut(id=str(p.id), date=p.on.isoformat(), merchant=p.merchant, amount=to_major(p.amount))
            for p in m.payments]


def list_loans(db: Session, u: User) -> LoansOut:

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


def apply_certificate(db: Session, u: User, body: CertificateIn) -> CertificateDoneOut:
    updated, created, closed = debt_certificate.apply(db, u, body.issuedOn, body.items, body.closedLoans)
    db.commit()
    return CertificateDoneOut(updated=updated, created=created, closed=closed)


def _loan(db: Session, u: User, ob_id: int) -> Obligation:
    o = own(db, Obligation, ob_id, u, "Обязательство")
    if o.kind not in loans_svc.LOAN_KINDS:
        raise ApiError(404, "Кредит не найден")
    return o


def close_loan(db: Session, u: User, ob_id: int, body: LoanCloseIn) -> LoansOut:
    """The person closes a loan or an instalment by hand: the debt is 0 from the day, the payments stop after its month."""
    o = _loan(db, u, ob_id)
    day = date.fromisoformat(body.on) if body.on else as_of(u)
    if day > as_of(u):
        raise ApiError(422, "Дата закрытия ещё не наступила")
    debt_certificate.close(o, day)
    matching.sync(db, u)
    db.commit()
    return list_loans(db, u)


def reopen_loan(db: Session, u: User, ob_id: int) -> LoansOut:
    """Takes the closing back: the loan pays again and its debt is unknown until the person types it."""
    o = _loan(db, u, ob_id)
    o.ends_at, o.debt_left_minor, o.debt_left_on = None, None, None
    matching.sync(db, u)
    db.commit()
    return list_loans(db, u)


def loan_prepay(db: Session, u: User, ob_id: int, body: LoanPrepayIn) -> LoanPrepayOut:

    o = own(db, Obligation, ob_id, u, "Обязательство")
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
