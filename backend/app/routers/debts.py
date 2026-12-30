"""Loans and the debt load."""
from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.inputs import Month, PathId
from app.core.security import current_user
from app.models import User
from app.schemas import (
    CertificateDoneOut,
    CertificateIn,
    DtiPaymentOut,
    DtiPointOut,
    LoanCloseIn,
    LoanPrepayIn,
    LoanPrepayOut,
    LoansOut,
)
from app.services import debts, forecasts

router = APIRouter(tags=["planning"])


@router.get("/obligations/dti-history", response_model=list[DtiPointOut])
def dti_history(months: int = 12, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Debt-to-income per completed month (services/dti: payments from the operations over the income earned in the
    month). Months without usable income get dti=null with the reason; above 100 % → "check"."""
    return debts.dti_history(db, u, months)


@router.get("/obligations/dti-payments", response_model=list[DtiPaymentOut])
def dti_payments(month: Month, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Operations counted as debt payments in a month, so the user can spot and re-type a wrong one."""
    return debts.dti_payments(db, u, month)


@router.get("/loans", response_model=LoansOut)
def loans_list(u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Loans and instalments with the debt left, the planned and early parts of their payments, and the payments that
    fit several loans and wait for the user's pick (POST /obligations/{id}/payments links one)."""
    return debts.list_loans(db, u)


@router.post("/loans/certificate", response_model=CertificateDoneOut)
def apply_certificate(body: CertificateIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Save the debts the person confirmed from a bank's certificate (the preview of POST /imports/preview). The file
    is not sent again and not kept."""
    return debts.apply_certificate(db, u, body)


@router.post("/loans/{ob_id}/prepay", response_model=LoanPrepayOut)
def loan_prepay(ob_id: PathId, body: LoanPrepayIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """«What if I repay early»: the schedule without and with it (services/loans.prepay). Nothing is saved."""
    gap = None
    if body.on is not None:
        after, gap = forecasts.prepay_gap(db, u, ob_id, body.amount, date.fromisoformat(body.on), body.mode)
        body = body.model_copy(update={"afterPayments": after})
    out = debts.loan_prepay(db, u, ob_id, body)
    out.gap = gap
    return out


@router.post("/loans/{ob_id}/close", response_model=LoansOut)
def loan_close(ob_id: PathId, body: LoanCloseIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """The person closes a loan or an instalment by hand (the debt is 0 from the day, no payments after its month)."""
    return debts.close_loan(db, u, ob_id, body)


@router.post("/loans/{ob_id}/reopen", response_model=LoansOut)
def loan_reopen(ob_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Takes a manual closing back: the loan pays again, its debt left is unknown until typed."""
    return debts.reopen_loan(db, u, ob_id)
