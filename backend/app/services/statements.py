"""Imported statements: the report, their coverage of the calendar, remembered accounts, undo."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import as_of
from app.core.errors import ApiError
from app.core.inputs import parse_id
from app.core.money import to_major
from app.models import Account, ImportBatch, StatementLink, Transaction, User
from app.repositories.owned import owned
from app.schemas import (
    AccountCoverageOut,
    CoverageOut,
    CoverageSpan,
    GoalProposalOut,
    ImportItemOut,
    ImportReportOut,
    ImportUndoOut,
    Ok,
    StatementLinkIn,
    StatementLinkOut,
    LoanOptionOut,
    LoanQuestionOut,
    TopupPaymentOut,
)
from app.services import coverage, import_undo, loans, matching, merchant_hints, regular_topup
from app.services.account_edit import own_account


def report(b: ImportBatch, warnings: list[str] | None = None, db: Session | None = None,
           notes: list[str] | None = None) -> ImportReportOut:
    owner = db.get(User, b.user_id) if db is not None else None
    acc = db.get(Account, b.account_id) if db is not None and b.account_id else None
    goal = topup = None
    if owner is not None and regular_topup.expects_topup(acc):
        if (g := regular_topup.goal_proposal(db, owner, acc)) is not None:
            goal = GoalProposalOut(**g)
        if (o := regular_topup.pending_payment(db, owner, acc)) is not None:
            topup = TopupPaymentOut(id=str(o.id), name=o.name, amount=to_major(o.amount_minor), dayOfMonth=o.day_of_month,
                                    currency=o.currency or "KZT", estimated=bool(o.amount_estimated))
    hinted = 0
    if owner is not None and b.needs_review:
        waiting = db.scalars(select(Transaction).where(Transaction.batch_id == b.id, Transaction.needs_review.is_(True)))
        hinted = len(merchant_hints.for_transactions(db, owner, list(waiting)))
    questions = []
    if owner is not None and (b.parsed or 0):
        from app.domain.months import month_key
        from app.services import plan_money as pm
        from app.services.accounts import tx_date

        month = month_key(as_of(owner))
        for x in loans.unassigned(db, owner):
            if x.transaction.batch_id != b.id:
                continue
            opts = []
            for o in x.loans:
                left = loans.balance(db, owner, o).value
                opts.append(LoanOptionOut(id=str(o.id), name=o.name, debtLeft=None if left is None else to_major(left),
                                          payment=to_major(loans.due_minor(db, owner, o, month) or pm.ob_minor(db, o, month))))
            questions.append(LoanQuestionOut(transactionId=str(x.transaction.id), date=tx_date(x.transaction).isoformat(),
                                             merchant=x.transaction.merchant or "",
                                             amount=to_major(matching.kzt_minor(db, x.transaction) or 0), loans=opts))
    return ImportReportOut(notes=notes or [], loanQuestions=questions, goalProposal=goal, topupPayment=topup, hinted=hinted, id=str(b.id), status=b.status, parsed=b.parsed, needsReview=b.needs_review, bank=b.bank,
                           period={"from": (b.period_from or as_of(owner)).isoformat(), "to": (b.period_to or as_of(owner)).isoformat()},
                           warnings=warnings or b.warnings or [], skipped=b.skipped or 0, duplicates=b.duplicates or 0,
                           accountId=str(acc.id) if acc else None,
                           accountName=acc.name if acc else None)


def statement_coverage(db: Session, u: User) -> CoverageOut:
    items = coverage.for_user(db, u)
    today = as_of(u)

    def spans(xs):
        return [CoverageSpan(start=x.start.isoformat(), end=x.end.isoformat(), days=x.days) for x in xs]

    days = coverage.history_days(items)
    return CoverageOut(
        accounts=[AccountCoverageOut(accountId=str(c.account.id), bank=c.account.bank, name=c.account.name,
                                     coveredFrom=c.first.isoformat(), coveredTo=c.last.isoformat(),
                                     coveredDays=c.covered_days, daysSinceLast=max(0, (today - c.last).days),
                                     gaps=spans(c.gaps), quiet=spans(c.quiet)) for c in items],
        historyDays=days, needDays=coverage.HISTORY_DAYS, enough=days >= coverage.HISTORY_DAYS)


def _link_out(db: Session, link: StatementLink) -> StatementLinkOut:
    acc = db.get(Account, link.account_id)
    bank, _, rest = link.statement_key.partition("|")
    return StatementLinkOut(id=str(link.id), bank=bank, label=rest.removeprefix("name:"), currency=link.currency or None,
                            accountId=str(acc.id), accountName=acc.name)


def _own_link(db: Session, u: User, link_id: int) -> StatementLink:
    return owned(db, u, StatementLink, link_id, "Привязка не найдена")


def list_statement_links(db: Session, u: User) -> list[StatementLinkOut]:
    rows = db.scalars(select(StatementLink).where(StatementLink.user_id == u.id).order_by(StatementLink.id)).all()
    return [_link_out(db, link) for link in rows if db.get(Account, link.account_id)]


def change_statement_link(db: Session, u: User, link_id: int, body: StatementLinkIn) -> StatementLinkOut:
    link = _own_link(db, u, link_id)
    acc = own_account(db, u, n) if (n := parse_id(body.accountId)) else None
    if acc is None:
        raise ApiError(404, "Счёт не найден")
    if link.currency and acc.currency != link.currency:
        raise ApiError(422, "Счёт в другой валюте, чем выписка")
    link.account_id = acc.id
    db.commit()
    return _link_out(db, link)


def reset_statement_link(db: Session, u: User, link_id: int) -> Ok:
    db.delete(_own_link(db, u, link_id))
    db.commit()
    return Ok()


def _own_import(db: Session, u: User, import_id: int) -> ImportBatch:
    return owned(db, u, ImportBatch, import_id, "Загрузка не найдена")


def _undo_out(i: import_undo.Impact) -> ImportUndoOut:
    return ImportUndoOut(operations=i.operations, edited=i.edited, linked=i.linked, transfers=i.transfers,
                         checkpoint=i.checkpoint, removesAccount=i.removes_account, legacy=i.legacy)


def list_imports(db: Session, u: User) -> list[ImportItemOut]:
    names = {a.id: a.name for a in db.scalars(select(Account).where(Account.user_id == u.id))}
    rows = db.scalars(select(ImportBatch).where(ImportBatch.user_id == u.id)
                      .order_by(ImportBatch.created_at.desc(), ImportBatch.id.desc()).limit(200))
    return [ImportItemOut(id=str(b.id), bank=b.bank, source=b.source,
                          accountId=str(b.account_id) if b.account_id else None, accountName=names.get(b.account_id),
                          periodFrom=b.period_from.isoformat() if b.period_from else None,
                          periodTo=b.period_to.isoformat() if b.period_to else None,
                          parsed=b.parsed or 0, duplicates=b.duplicates or 0,
                          createdAt=b.created_at.isoformat()) for b in rows]


def import_undo_preview(db: Session, u: User, import_id: int) -> ImportUndoOut:
    return _undo_out(import_undo.impact(db, _own_import(db, u, import_id)))


def undo_import(db: Session, u: User, import_id: int, confirmCount: int | None) -> ImportUndoOut:
    out = import_undo.undo(db, u, _own_import(db, u, import_id), confirmCount)
    db.commit()
    return _undo_out(out)
