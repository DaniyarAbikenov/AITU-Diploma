"""Which operations pay a regular payment: masks, candidates, links chosen by hand."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.inputs import parse_id
from app.core.money import to_major
from app.models import (
    Obligation,
    ObligationLink,
    ObligationMatchRule,
    Transaction,
    User,
)
from app.schemas import (
    LinkCandidatesOut,
    MatchPreviewIn,
    MatchPreviewOut,
    MatchRuleIn,
    ObligationOut,
    ObligationPaymentOut,
    Ok,
    PickPaymentIn,
)
from app.services import matching
from app.services.accounts import tx_amount, tx_date
from app.services.obligation_view import match_rules_out, ob_out
from app.services.plan_items import PREVIEW_ITEMS, own, preview_item

MAX_RULES = 30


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


def match_preview(db: Session, u: User, body: MatchPreviewIn) -> MatchPreviewOut:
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
                           items=[preview_item(t, taken) for t in found[:PREVIEW_ITEMS]])


def add_match_rule(db: Session, u: User, ob_id: int, body: MatchRuleIn) -> ObligationOut:
    o = own(db, Obligation, ob_id, u, "Обязательство")
    if len(match_rules_out(db, o)) >= MAX_RULES:
        raise ApiError(422, f"Не больше {MAX_RULES} масок на один платёж")
    db.add(ObligationMatchRule(user_id=u.id, obligation_id=o.id, pattern=body.pattern.strip(),
                               pattern_key=_mask(db, o, body.pattern)))
    matching.sync(db, u)
    db.commit()
    return ob_out(o, db, u)


def update_match_rule(db: Session, u: User, ob_id: int, rule_id: int, body: MatchRuleIn) -> ObligationOut:
    o = own(db, Obligation, ob_id, u, "Обязательство")
    r = _own_rule(db, o, rule_id)
    r.pattern_key, r.pattern = _mask(db, o, body.pattern, r.id), body.pattern.strip()
    matching.sync(db, u)
    db.commit()
    return ob_out(o, db, u)


def delete_match_rule(db: Session, u: User, ob_id: int, rule_id: int) -> ObligationOut:
    o = own(db, Obligation, ob_id, u, "Обязательство")
    db.delete(_own_rule(db, o, rule_id))
    matching.sync(db, u)
    db.commit()
    return ob_out(o, db, u)


def obligation_payments(db: Session, u: User, ob_id: int) -> list[ObligationPaymentOut]:
    o = own(db, Obligation, ob_id, u, "Обязательство")
    masks = dict(db.execute(select(ObligationMatchRule.id, ObligationMatchRule.pattern).where(
        ObligationMatchRule.obligation_id == o.id)).all())
    rows = [p for p in matching.paid_links(db, u, include_rejected=True) if p.obligation.id == o.id]
    rows.sort(key=lambda p: (tx_date(p.transaction), p.transaction.id), reverse=True)
    return [ObligationPaymentOut(transactionId=str(p.transaction.id), date=tx_date(p.transaction).isoformat(),
                                 amount=to_major(tx_amount(p.transaction)), currency=p.transaction.currency,
                                 merchant=p.transaction.merchant, month=p.month, pattern=masks.get(p.link.rule_id),
                                 rejected=p.link.rejected, manual=p.link.manual) for p in rows]


def payment_candidates(db: Session, u: User, ob_id: int, q: str | None, limit: int, offset: int) -> LinkCandidatesOut:
    o = own(db, Obligation, ob_id, u, "Обязательство")
    key = matching.search_key(q or "")
    rows = [t for t in matching.candidates(db, u) if matching.matches(key, matching.normalize(t.merchant))]
    rows.sort(key=lambda t: (tx_date(t), t.id), reverse=True)
    links = matching.paid_links(db, u)
    taken = {p.transaction.id: p.obligation.name for p in links if p.obligation.id != o.id}
    mine = frozenset(p.transaction.id for p in links if p.obligation.id == o.id)
    return LinkCandidatesOut(total=len(rows), items=[preview_item(t, taken, mine) for t in rows[offset:offset + limit]])


def pick_payment(db: Session, u: User, ob_id: int, body: PickPaymentIn) -> ObligationOut:
    o = own(db, Obligation, ob_id, u, "Обязательство")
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


def reject_payment(db: Session, u: User, ob_id: int, tx_id: int) -> Ok:
    o = own(db, Obligation, ob_id, u, "Обязательство")
    matching.unlink(db, u, _link(db, o, tx_id), db.get(Transaction, tx_id))
    db.commit()
    return Ok()


def restore_payment(db: Session, u: User, ob_id: int, tx_id: int) -> Ok:
    o = own(db, Obligation, ob_id, u, "Обязательство")
    x = _link(db, o, tx_id)
    if x.rejected:
        db.delete(x)
        matching.sync(db, u)
        db.commit()
    return Ok()
