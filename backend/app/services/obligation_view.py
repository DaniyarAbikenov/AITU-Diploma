"""A regular payment as the screens show it: its amount by month, its rule, its masks, what is paid and left."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import as_of
from app.core.money import to_major
from app.models import (
    Obligation,
    ObligationLink,
    ObligationMatchRule,
    Transaction,
    User,
)
from app.schemas import (
    MatchRuleOut,
    ObligationOut,
)
from app.services import fx, matching
from app.services.accounts import eff_amount, is_cashflow
from app.services.ledger import month_key
from app.services.plan_items import monthly_amounts


def ob_out(o: Obligation, db: Session | None = None, u: User | None = None,
           paid: dict[int, dict[str, int]] | None = None) -> ObligationOut:
    from app.services import rules as rule_svc
    from app.services.rules import rule_info

    month = month_key(as_of(u)) if u is not None else month_key(as_of())
    out = ObligationOut(id=str(o.id), name=o.name, kind=o.kind, amount=to_major(o.amount_minor_in(month)),
                         stepAmount=to_major(o.step_minor_in(month)), season=o.season,
                         monthly=monthly_amounts(o, month, o.amount_minor_in) if o.varies else None,
                         baseAmount=to_major(o.amount_minor), startsAt=o.starts_at, dayOfMonth=o.day_of_month,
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
        out.matchRules = match_rules_out(db, o)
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


def match_rules_out(db: Session, o: Obligation) -> list[MatchRuleOut]:
    counts = dict(db.execute(select(ObligationLink.rule_id, func.count()).where(
        ObligationLink.obligation_id == o.id, ObligationLink.rejected.is_(False)).group_by(ObligationLink.rule_id)).all())
    rows = db.scalars(select(ObligationMatchRule).where(ObligationMatchRule.obligation_id == o.id)
                      .order_by(ObligationMatchRule.id))
    return [MatchRuleOut(id=str(r.id), pattern=r.pattern, operations=counts.get(r.id, 0)) for r in rows]
