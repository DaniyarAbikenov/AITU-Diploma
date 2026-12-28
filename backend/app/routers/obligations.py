"""Regular payments and the operations that pay them."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.inputs import Month, PathId
from app.core.security import current_user
from app.models import User
from app.schemas import (
    LinkCandidatesOut,
    MatchPreviewIn,
    MatchPreviewOut,
    MatchRuleIn,
    ObligationAmountIn,
    ObligationCandidateDismissIn,
    ObligationCandidateOut,
    ObligationIn,
    ObligationOut,
    ObligationPatch,
    ObligationPaymentOut,
    ObligationsCalendarOut,
    Ok,
    PaymentHistoryMonthOut,
    PickPaymentIn,
)
from app.services import obligation_candidates, obligation_edit, obligation_links

router = APIRouter(tags=["planning"])


@router.get("/obligations", response_model=list[ObligationOut])
def obligations(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return obligation_edit.list_obligations(db, u)


@router.get("/obligations/candidates", response_model=list[ObligationCandidateOut])
def candidates(u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Expenses that came again a week or a month later for the same amount and are not among the payments: the user
    picks which are regular (POST /obligations) and which are not (POST /obligations/candidates/dismiss)."""
    return obligation_candidates.list_candidates(db, u)


@router.post("/obligations/candidates/dismiss", response_model=Ok)
def dismiss_candidate(body: ObligationCandidateDismissIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    obligation_candidates.dismiss(db, u, body.merchant.strip(), body.currency)
    return Ok()


@router.get("/obligations/payment-history", response_model=list[PaymentHistoryMonthOut])
def payment_history(months: int = Query(default=6, ge=1, le=24), u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Confirmed payments of the current and the previous months, newest first: what was paid and what was not found."""
    return obligation_edit.payment_history(db, u, months)


@router.put("/obligations/{ob_id}/paid-months/{month}", response_model=ObligationOut)
def mark_paid(ob_id: PathId, month: Month, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """The user's word that this month's payment is paid. Nothing is booked; the limit stops subtracting it."""
    return obligation_edit.mark_paid(db, u, ob_id, month)


@router.delete("/obligations/{ob_id}/paid-months/{month}", response_model=ObligationOut)
def unmark_paid(ob_id: PathId, month: Month, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return obligation_edit.unmark_paid(db, u, ob_id, month)


@router.post("/obligations", response_model=ObligationOut, status_code=201)
def add_obligation(body: ObligationIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return obligation_edit.add_obligation(db, u, body)


@router.patch("/obligations/{ob_id}", response_model=ObligationOut)
def update_obligation(ob_id: PathId, body: ObligationPatch, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Edit a regular payment (day 29–31 means the last day in shorter months) and/or confirm or reject it."""
    return obligation_edit.update_obligation(db, u, ob_id, body)


@router.put("/obligations/{ob_id}/amounts/{month}", response_model=ObligationOut)
def set_amount(ob_id: PathId, month: Month, body: ObligationAmountIn, u: User = Depends(current_user),
               db: Session = Depends(get_db)):
    """The amount from this month on. Earlier months keep their amount, so their history stays true."""
    return obligation_edit.set_amount(db, u, ob_id, month, body)


@router.delete("/obligations/{ob_id}/amounts/{month}", response_model=ObligationOut)
def delete_amount(ob_id: PathId, month: Month, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Take a change back: the previous amount applies again from that month."""
    return obligation_edit.delete_amount(db, u, ob_id, month)


@router.delete("/obligations/{ob_id}", response_model=Ok)
def delete_obligation(ob_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return obligation_edit.delete_obligation(db, u, ob_id)


@router.post("/obligations/match-preview", response_model=MatchPreviewOut)
def match_preview(body: MatchPreviewIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Search by a mask without saving: which operations it would link and which of them belong to another payment."""
    return obligation_links.match_preview(db, u, body)


@router.post("/obligations/{ob_id}/match-rules", response_model=ObligationOut, status_code=201)
def add_match_rule(ob_id: PathId, body: MatchRuleIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Add a mask: it is applied to every existing operation at once and to the future imports."""
    return obligation_links.add_match_rule(db, u, ob_id, body)


@router.patch("/obligations/{ob_id}/match-rules/{rule_id}", response_model=ObligationOut)
def update_match_rule(ob_id: PathId, rule_id: PathId, body: MatchRuleIn, u: User = Depends(current_user),
                      db: Session = Depends(get_db)):
    return obligation_links.update_match_rule(db, u, ob_id, rule_id, body)


@router.delete("/obligations/{ob_id}/match-rules/{rule_id}", response_model=ObligationOut)
def delete_match_rule(ob_id: PathId, rule_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Removes the mask and the links it made; the operations stay."""
    return obligation_links.delete_match_rule(db, u, ob_id, rule_id)


@router.get("/obligations/{ob_id}/payments", response_model=list[ObligationPaymentOut])
def obligation_payments(ob_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Operations linked to the payment, newest first; rejected ones are marked."""
    return obligation_links.obligation_payments(db, u, ob_id)


@router.get("/obligations/{ob_id}/payment-candidates", response_model=LinkCandidatesOut)
def payment_candidates(ob_id: PathId, q: str | None = Query(default=None, max_length=200),
                       limit: int = Query(default=20, ge=1, le=100), offset: int = Query(default=0, ge=0, le=10**9),
                       u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Past operations the user can pick as payments, newest first; `q` is a mask without the length limit."""
    return obligation_links.payment_candidates(db, u, ob_id, q, limit, offset)


@router.post("/obligations/{ob_id}/payments", response_model=ObligationOut, status_code=201)
def pick_payment(ob_id: PathId, body: PickPaymentIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Link one existing operation by hand; nothing new is booked. A link to another payment moves here."""
    return obligation_links.pick_payment(db, u, ob_id, body)


@router.post("/obligations/{ob_id}/payments/{tx_id}/reject", response_model=Ok)
def reject_payment(ob_id: PathId, tx_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Not this payment: the pair is never linked by a rule again."""
    return obligation_links.reject_payment(db, u, ob_id, tx_id)


@router.post("/obligations/{ob_id}/payments/{tx_id}/restore", response_model=Ok)
def restore_payment(ob_id: PathId, tx_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Forget the rejection: the rules decide again."""
    return obligation_links.restore_payment(db, u, ob_id, tx_id)


@router.get("/obligations/calendar", response_model=ObligationsCalendarOut)
def calendar(months: int = 12, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Planned payments for the next `months` months, starting with the month after today."""
    return obligation_edit.payment_calendar(db, u, months)
