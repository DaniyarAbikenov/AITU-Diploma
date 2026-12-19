import re
import time
import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, object_session
from starlette.datastructures import UploadFile

from app.core import logs
from app.core.config import as_of, demo_allowed
from app.core.db import get_db
from app.core.errors import ApiError
from app.core.inputs import PathId, parse_id
from app.core.money import to_major, to_minor
from app.core.ratelimit import hit
from app.core.security import current_user
from app.models import (
    Account,
    AccountCheckpoint,
    Category,
    Goal,
    GoalContribution,
    ImportBatch,
    IncomeLink,
    MerchantRule,
    Obligation,
    ObligationLink,
    PlannedSettlement,
    StatementLink,
    Transaction,
    TransactionEdit,
    User,
)
from app.parsers import sandbox, synthetic
from app.schemas import (
    AccountCoverageOut,
    AccountDeleteOut,
    AccountIn,
    AccountOut,
    AccountPatch,
    AccountUsageOut,
    AttachOperationsIn,
    AttachOperationsOut,
    BulkCategorizeIn,
    CategoryHintOut,
    CategoryIn,
    CategoryOrderIn,
    CategoryOut,
    CategoryPatch,
    CheckpointIn,
    CheckpointOut,
    CoverageOut,
    CoverageSpan,
    GoalProposalOut,
    ImportAccountOption,
    ImportItemOut,
    ImportJsonIn,
    ImportPreviewOut,
    ImportReportOut,
    ImportUndoOut,
    MerchantRuleOut,
    MoveOperationsIn,
    Ok,
    RecategorizeIn,
    StatementLinkIn,
    StatementLinkOut,
    TopupPaymentOut,
    TransactionEditOut,
    TransactionIn,
    TransactionOut,
    TxGoalIn,
    TxHintIn,
    TxKindIn,
    TxTotalsOut,
)
from app.services import (
    account_delete,
    analytics,
    coverage,
    debt_certificate,
    import_undo,
    imports,
    matching,
    merchant_hints,
    regular_topup,
    statement_links,
    subcategories,
)
from app.services import accounts as acc_svc
from app.services import categories as categories_svc
from app.services import goals as goals_svc
from app.services.features import gate

router = APIRouter(tags=["data"])
MAX_UPLOAD = 10 * 1024 * 1024
SYNTHETIC_DAYS = 130


def _linked(db: Session, u_id: int, tx_id: int | None = None) -> dict[int, tuple[int, str]]:
    """Operation id -> (id, name) of the payment it is linked to."""
    stmt = (select(ObligationLink.transaction_id, Obligation.id, Obligation.name)
            .join(Obligation, Obligation.id == ObligationLink.obligation_id)
            .join(Transaction, Transaction.id == ObligationLink.transaction_id)
            .where(ObligationLink.user_id == u_id, ObligationLink.rejected.is_(False), Obligation.rejected.is_(False),
                   acc_svc.is_cashflow()))
    if tx_id is not None:
        stmt = stmt.where(ObligationLink.transaction_id == tx_id)
    return {t: (o, name) for t, o, name in db.execute(stmt)}


def _goals(db: Session, u_id: int) -> dict:
    """Operation id or transfer group -> (id, name) of the goal the money went to."""
    stmt = (select(Transaction.id, Transaction.transfer_group, Goal.id, Goal.name)
            .join(GoalContribution, GoalContribution.transaction_id == Transaction.id)
            .join(Goal, Goal.id == GoalContribution.goal_id).where(GoalContribution.user_id == u_id))
    out: dict = {}
    for t, group, goal, name in db.execute(stmt):
        out[t] = (goal, name)
        if group:
            out[group] = (goal, name)
    return out


def _pairs(db: Session, u_id: int, group: str | None = None) -> dict[str, list[tuple[int, int]]]:
    """Transfer group -> (operation id, account id) of its sides."""
    stmt = select(Transaction.transfer_group, Transaction.id, Transaction.account_id).where(
        Transaction.user_id == u_id, Transaction.transfer_group.is_not(None)).order_by(Transaction.id)
    if group is not None:
        stmt = stmt.where(Transaction.transfer_group == group)
    out: dict[str, list[tuple[int, int]]] = {}
    for g, t, a in db.execute(stmt):
        out.setdefault(g, []).append((t, a))
    return out


def _counter(t: Transaction, pairs: dict | None) -> int | None:
    if not t.transfer_group:
        return None
    if pairs is None:
        db = object_session(t)
        pairs = _pairs(db, t.user_id, t.transfer_group) if db is not None else {}
    return next((a for i, a in pairs.get(t.transfer_group, []) if i != t.id and a is not None and a != t.account_id), None)


def review_of(t: Transaction) -> tuple[str | None, list[str]]:
    """The stored reason of a review; operations queued before reasons were kept count as unknown."""
    if not t.needs_review:
        return None, []
    kind, _, rest = (t.review_reason or "unknown").partition(":")
    return ("ambiguous", rest.split(",")) if kind == "ambiguous" and rest else ("unknown", [])


def tx_out(t: Transaction, links: dict[int, tuple[int, str]] | None = None, goals: dict | None = None,
           pairs: dict | None = None, hints: dict | None = None) -> TransactionOut:
    if goals is None:
        db = object_session(t)
        goals = _goals(db, t.user_id) if db is not None else {}
    goal = goals.get(t.id) or goals.get(t.transfer_group)
    if links is None:
        db = object_session(t)
        links = _linked(db, t.user_id, t.id) if db is not None else {}
    ob = links.get(t.id)
    other = _counter(t, pairs)
    corrected = t.source == "import" and (t.user_amount_minor is not None or t.user_booked_on is not None)
    original = {"amount": to_major(t.amount_minor), "date": t.booked_on.isoformat()} if corrected else None
    reason, candidates = review_of(t)
    return TransactionOut(id=str(t.id), date=acc_svc.tx_date(t).isoformat(), amount=to_major(acc_svc.tx_amount(t)),
                          currency=t.currency, merchant=t.merchant, categoryId=t.category_id, accountId=str(t.account_id) if t.account_id else None,
                          needsReview=t.needs_review, reviewReason=reason, reviewCandidates=candidates,
                          internal=t.internal, kind=acc_svc.effective_kind(t),
                          kindSource="user" if t.user_kind else "auto", source=t.source, note=t.user_note,
                          voided=t.voided, unplanned=bool(t.unplanned), original=original, transferGroup=t.transfer_group,
                          counterAccountId=str(other) if other else None,
                          obligationId=str(ob[0]) if ob else None, obligationName=ob[1] if ob else None,
                          goalId=str(goal[0]) if goal else None, goalName=goal[1] if goal else None,
                          hint=CategoryHintOut(categoryId=h.category_id, share=h.share, basis=h.basis)
                          if (h := (hints or {}).get(t.id)) else None)


def _snapshot(t: Transaction) -> dict:
    o = tx_out(t)
    return {"date": o.date, "amount": o.amount, "merchant": o.merchant, "category": o.categoryId, "note": o.note,
            "account": o.accountId, "kind": o.kind, "voided": o.voided, "unplanned": o.unplanned}


def _audit(db: Session, t: Transaction, action: str, before: dict | None) -> None:
    after = None if action == "delete" else _snapshot(t)
    db.add(TransactionEdit(user_id=t.user_id, transaction_id=t.id, action=action, before=before, after=after))


def _own_tx(db: Session, u: User, tx_id: int) -> Transaction:
    t = db.get(Transaction, tx_id)
    if not t or t.user_id != u.id:
        raise ApiError(404, "Операция не найдена")
    return t


def _parse_day(value: str, u: User) -> date:
    d = date.fromisoformat(value)
    if d > as_of(u) + timedelta(days=1):
        raise ApiError(422, "Фактическая операция не может быть в будущем. Для будущих трат используйте план.")
    return d


def _default_category(kind: str | None, amount_minor: int) -> str:
    if kind == "transfer_own":
        return "transfers"
    if (kind or "").startswith("income") or (kind is None and amount_minor > 0):
        return "income"
    return "other"


@router.get("/accounts", response_model=list[AccountOut])
def accounts(u: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Account).where(Account.user_id == u.id).order_by(Account.id)).all()
    return [acc_svc.account_out(db, a) for a in rows]


def _own_account(db: Session, u: User, account_id: int) -> Account:
    a = db.get(Account, account_id)
    if not a or a.user_id != u.id:
        raise ApiError(404, "Счёт не найден")
    return a


@router.post("/accounts", response_model=AccountOut, status_code=201)
def create_account(body: AccountIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """An account the user adds by hand (for example cash). It is confirmed by definition."""
    a = Account(user_id=u.id, bank=body.bank.strip(), name=body.name.strip(), currency=body.currency, kind=body.kind,
                confirmed=True, balance_minor=0,
                count_topups=body.countTopups and body.kind != "savings")  # always counted, the mark says nothing
    _apply_availability(a, body, body.model_fields_set)
    db.add(a)
    db.flush()
    if body.balance is not None:
        on = date.fromisoformat(body.balanceAsOf) if body.balanceAsOf else as_of(u)
        acc_svc.add_checkpoint(db, a, to_minor(body.balance), on, "manual")
    db.commit()
    return acc_svc.account_out(db, a)


def _link_goal(db: Session, u: User, a: Account, goal_id: str | None) -> None:
    """The account's side of the goal link (services/goals.link): its previous goal keeps the last balance as the saved
    amount; the chosen one leaves whatever account it had. Somebody else's goal is not found. Does not commit."""
    goal = None
    if goal_id is not None:
        goal = db.get(Goal, n) if (n := parse_id(goal_id)) else None
        if goal is None or goal.user_id != u.id:
            raise ApiError(404, "Цель не найдена")
    for old in db.scalars(select(Goal).where(Goal.user_id == u.id, Goal.account_id == a.id)):
        if goal is None or old.id != goal.id:
            goals_svc.link(db, old, None, as_of(u))
    db.flush()
    if goal is not None:
        goals_svc.link(db, goal, a, as_of(u))
        db.flush()


@router.patch("/accounts/{account_id}", response_model=AccountOut)
def update_account(account_id: PathId, body: AccountPatch, u: User = Depends(current_user), db: Session = Depends(get_db)):
    a = _own_account(db, u, account_id)
    for field, attr in (("bank", "bank"), ("name", "name"), ("kind", "kind"), ("currency", "currency"),
                        ("confirmed", "confirmed"), ("countTopups", "count_topups")):
        value = getattr(body, field)
        if field == "countTopups" and a.kind == "savings":  # «накопительный» always counts them: the mark is ignored
            continue
        if value is not None:
            setattr(a, attr, value.strip() if isinstance(value, str) and field in ("bank", "name") else value)
    _apply_availability(a, body, body.model_fields_set)
    if "goalId" in body.model_fields_set:
        _link_goal(db, u, a, body.goalId)
    matching.sync(db, u)  # the savings rule of the account may have changed
    db.commit()
    return acc_svc.account_out(db, a)


@router.get("/accounts/{account_id}/usage", response_model=AccountUsageOut)
def account_usage(account_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """What is tied to the account: shown before deleting it."""
    return account_delete.usage(db, _own_account(db, u, account_id))


@router.delete("/accounts/{account_id}", response_model=AccountDeleteOut)
def delete_account(account_id: PathId, operations: str | None = Query(default=None, max_length=10),
                   moveTo: PathId | None = None, confirmCount: int | None = Query(default=None, ge=0, le=10**7),
                   u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Delete an account. With no operations nothing else is needed. With operations `operations` says what to do:
    `detach` (they stay without an account), `move` (to `moveTo`, same currency) or `delete` (they go with the
    account; `confirmCount` must equal their number)."""
    a = _own_account(db, u, account_id)
    # PostgreSQL: one change at a time per account
    db.execute(select(Account.id).where(Account.id == a.id).with_for_update())
    dst = _own_account(db, u, moveTo) if moveTo is not None else None
    out = account_delete.remove(db, u, a, operations, dst, confirmCount)
    db.commit()
    return out


@router.post("/transactions/attach", response_model=AttachOperationsOut)
def attach_operations(body: AttachOperationsIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Give operations that have no account (their account was deleted) to one of the user's accounts."""
    acc = _own_account(db, u, n) if (n := parse_id(body.accountId)) else None
    if acc is None:
        raise ApiError(404, "Счёт не найден")
    stmt = select(Transaction).where(Transaction.user_id == u.id, Transaction.account_id.is_(None))
    if body.ids is not None:
        wanted = [n for i in body.ids if (n := parse_id(i))]
        stmt = stmt.where(Transaction.id.in_(wanted))
    rows = list(db.scalars(stmt))
    if any(t.currency != acc.currency for t in rows):
        raise ApiError(422, "Операции другой валюты нельзя привязать к этому счёту")
    for t in rows:
        before = _snapshot(t)
        t.account_id = acc.id
        db.flush()
        _audit(db, t, "update", before)
    db.flush()
    matching.sync(db, u)
    db.commit()
    return AttachOperationsOut(attached=len(rows))


def _apply_availability(a: Account, body, sent: set[str]) -> None:
    if "frozenUntil" in sent:
        a.frozen_until = date.fromisoformat(body.frozenUntil) if body.frozenUntil else None
    if "frozenAmount" in sent:
        a.frozen_minor = None if body.frozenAmount is None else to_minor(body.frozenAmount)
    if "interestRate" in sent:
        a.interest_rate = body.interestRate
    if "earlyWithdrawal" in sent:
        a.early_withdrawal = body.earlyWithdrawal
    if "creditLimit" in sent:
        a.credit_limit_minor = None if body.creditLimit is None else to_minor(body.creditLimit)


def _cp_out(c: AccountCheckpoint) -> CheckpointOut:
    return CheckpointOut(id=str(c.id), accountId=str(c.account_id), balance=to_major(c.balance_minor),
                         asOf=c.as_of.isoformat(), source=c.source)


@router.get("/accounts/{account_id}/checkpoints", response_model=list[CheckpointOut])
def checkpoints(account_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    a = _own_account(db, u, account_id)
    rows = db.scalars(select(AccountCheckpoint).where(AccountCheckpoint.account_id == a.id)
                      .order_by(AccountCheckpoint.as_of.desc(), AccountCheckpoint.id.desc()))
    return [_cp_out(c) for c in rows]


@router.post("/accounts/{account_id}/checkpoints", response_model=AccountOut, status_code=201)
def add_checkpoint(account_id: PathId, body: CheckpointIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Record a known balance on a date (FR-12). The balance is what the user or the statement header says,
    never a sum of operations. Saving it also confirms the account."""
    a = _own_account(db, u, account_id)
    on = date.fromisoformat(body.asOf)
    if on > as_of(u):
        raise ApiError(422, "Дата остатка не может быть в будущем")
    acc_svc.add_checkpoint(db, a, to_minor(body.balance), on, body.source)
    a.confirmed = True
    db.commit()
    return acc_svc.account_out(db, a)


def _categories_out(db: Session, u: User) -> list[CategoryOut]:
    mine, counts = categories_svc.prefs(db, u.id), categories_svc.used(db, u.id)
    essential = categories_svc.essential_ids(db, u.id)
    out = []
    for c in categories_svc.rows(db, u.id):
        p = mine.get(c.id)
        renamed = p.name if p else None
        out.append(CategoryOut(id=c.id, name=renamed or c.name, color=c.color, custom=c.user_id is not None,
                               hidden=bool(p and p.hidden), system=c.id in categories_svc.SYSTEM,
                               builtinName=c.name if renamed else None, used=counts.get(c.id, 0),
                               essential=c.id in essential, essentialDefault=categories_svc.essential_default(c.id)))
    return out


def _own_category(db: Session, u: User, category_id: str) -> Category:
    c = categories_svc.get(db, u.id, category_id)
    if c is None:
        raise ApiError(404, "Категория не найдена")
    return c


@router.get("/categories", response_model=list[CategoryOut])
def categories(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return _categories_out(db, u)


@router.post("/categories", response_model=CategoryOut, status_code=201)
def create_category(body: CategoryIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    c = categories_svc.create(db, u.id, body.name)
    db.commit()
    return next(x for x in _categories_out(db, u) if x.id == c.id)


@router.put("/categories/order", response_model=list[CategoryOut])
def reorder_categories(body: CategoryOrderIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """The person's own order of categories in lists (ids sent first, the rest after them)."""
    categories_svc.reorder(db, u.id, body.ids)
    db.commit()
    return _categories_out(db, u)


@router.patch("/categories/{category_id}", response_model=CategoryOut)
def update_category(category_id: str, body: CategoryPatch, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Rename, hide or mark necessary / by choice. Operations are not touched: they show the new name."""
    c = _own_category(db, u, category_id)
    categories_svc.change(db, u.id, c, body.model_fields_set, body.name, body.hidden, body.essential)
    db.commit()
    return next(x for x in _categories_out(db, u) if x.id == c.id)


@router.delete("/categories/{category_id}", response_model=Ok)
def delete_category(category_id: str, moveTo: str | None = Query(default=None, max_length=40),
                    u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Delete an own category; its operations, rules and payments move to `moveTo`."""
    categories_svc.remove(db, u.id, _own_category(db, u, category_id), moveTo)
    db.commit()
    return Ok()


@router.get("/transactions/totals", response_model=TxTotalsOut)
def transaction_totals(date_from: date | None = None, date_to: date | None = None, account: PathId | None = None,
                       bank: str | None = Query(default=None, max_length=60), u: User = Depends(current_user),
                       db: Session = Depends(get_db)):
    """Income, spending and own moves of the operations GET /transactions lists with the same filters."""
    t = analytics.totals(db, u, date_from, date_to, account, bank)
    return TxTotalsOut(income=to_major(t.income), expense=to_major(t.expense), own=to_major(t.own),
                       unconverted=t.unpriced, debtExtra=to_major(t.debt_extra))


@router.get("/transactions", response_model=list[TransactionOut])
def transactions(date_from: date | None = None, date_to: date | None = None, category: str | None = None,
                 subcategory: str | None = Query(default=None, max_length=60),
                 account: PathId | None = None, unassigned: bool = False, bank: str | None = None, q: str | None = Query(default=None, max_length=200),
                 limit: int = Query(default=5000, ge=1, le=10000),
                 offset: int = Query(default=0, ge=0, le=10**9), u: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = select(Transaction).where(Transaction.user_id == u.id)
    if bank:
        stmt = stmt.join(Account, Account.id == Transaction.account_id).where(Account.bank == bank)
    if date_from:
        stmt = stmt.where(acc_svc.eff_date >= date_from)
    if date_to:
        stmt = stmt.where(acc_svc.eff_date <= date_to)
    if category:
        stmt = stmt.where(Transaction.category_id == category)
    if account:
        stmt = stmt.where(Transaction.account_id == account)
    if unassigned:  # operations whose account was deleted
        stmt = stmt.where(Transaction.account_id.is_(None))
    stmt = stmt.order_by(acc_svc.eff_date.desc(), Transaction.id.desc())
    if subcategory and not category:
        raise ApiError(422, "Подкатегория выбирается вместе с категорией")
    if q or subcategory:  # both are decided in Python, so the page is cut after them
        found = list(db.scalars(stmt))
        if q:  # a mask, like in the rules of payments: SQL LIKE does not fold Cyrillic case on SQLite
            key = matching.search_key(q)
            found = [t for t in found if matching.matches(key, matching.normalize(t.merchant))]
        if subcategory:  # "none" = the operations of the category whose subcategory is not known
            known = subcategories.of_operations(db, u, category, found)
            found = [t for t in found if known[t.id] == (None if subcategory == "none" else subcategory)]
        rows = found[offset:offset + limit]
    else:
        rows = list(db.scalars(stmt.limit(limit).offset(offset)))
    links = _linked(db, u.id)
    goals = _goals(db, u.id)
    pairs = _pairs(db, u.id)
    hints = merchant_hints.for_transactions(db, u, rows)
    return [tx_out(t, links, goals, pairs, hints) for t in rows]


@router.post("/transactions", response_model=TransactionOut, status_code=201)
def create_transaction(body: TransactionIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """A manual operation (cash, a purchase not imported yet). Negative amount = money out."""
    if body.amount == 0:
        raise ApiError(422, "Сумма операции не может быть нулевой")
    acc = _own_account(db, u, n) if (n := parse_id(body.accountId)) else None
    if acc is None:
        raise ApiError(404, "Счёт не найден")
    amount = to_minor(body.amount)
    category = body.category or _default_category(body.kind, amount)
    categories_svc.check(db, u.id, category)
    t = Transaction(user_id=u.id, account_id=acc.id, booked_on=_parse_day(body.date, u), amount_minor=amount,
                    currency=acc.currency, merchant=body.merchant.strip(), category_id=category, category_source="user",
                    needs_review=False, internal=body.kind == "transfer_own", user_kind=body.kind, source="manual",
                    user_note=(body.note or "").strip() or None, unplanned=body.unplanned, dedup_key="manual-" + uuid.uuid4().hex)
    db.add(t)
    db.flush()
    _audit(db, t, "create", None)
    matching.sync(db, u)
    db.commit()
    return tx_out(t)


@router.patch("/transactions/{tx_id}", response_model=TransactionOut)
def update_transaction(tx_id: PathId, body: RecategorizeIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Manual operations are edited directly. For an imported one the change is stored as a user correction
    (user_amount_minor, user_booked_on, user_note) next to the untouched original, with before/after history."""
    t = _own_tx(db, u, tx_id)
    before = _snapshot(t)
    sent = body.model_fields_set
    if body.category is not None:
        categories_svc.check(db, u.id, body.category)
        if body.category != t.category_id:
            subcategories.forget_marks(db, u, [t.id])
        t.category_id, t.category_source, t.needs_review, t.review_reason = body.category, "user", False, None
        merchant_hints.record(db, u, t)  # the person's choice is their vote for the merchant
    if body.amount is not None:
        if body.amount == 0:
            raise ApiError(422, "Сумма операции не может быть нулевой")
        if t.source == "manual":
            t.amount_minor = to_minor(body.amount)
        else:
            t.user_amount_minor = None if to_minor(body.amount) == t.amount_minor else to_minor(body.amount)
    if body.date is not None:
        d = _parse_day(body.date, u)
        if t.source == "manual":
            t.booked_on = d
        else:
            t.user_booked_on = None if d == t.booked_on else d
    if "note" in sent:
        t.user_note = (body.note or "").strip() or None
    if body.unplanned is not None:
        t.unplanned = body.unplanned
    if t.source == "manual":
        if body.merchant:
            t.merchant = body.merchant.strip()
        if body.accountId:
            target = _own_account(db, u, int(body.accountId)).id
            if target != t.account_id and target == _counter(t, None):
                raise ApiError(422, "На этом счёте другая сторона перевода: счета «откуда» и «куда» должны различаться")
            t.account_id = target
    elif body.merchant and body.merchant.strip() != t.merchant:
        t.user_note = body.merchant.strip()  # the imported description stays; the user's wording goes to the note
    db.flush()
    if _snapshot(t) != before:
        _audit(db, t, "update", before)
    matching.sync(db, u)
    db.commit()
    return tx_out(t)


@router.post("/transactions/{tx_id}/hint", response_model=TransactionOut)
def answer_hint(tx_id: PathId, body: TxHintIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Accept the category most people choose for this merchant, or hide the hint («Не то»). Until accepted, the hint
    changes nothing: the category and every total stay. Accepted, it is the person's own choice (and their vote)."""
    t = _own_tx(db, u, tx_id)
    hint = merchant_hints.for_transactions(db, u, [t]).get(t.id)
    if hint is None:
        raise ApiError(409, "Подсказки для этой операции уже нет")
    if body.accept:
        before = _snapshot(t)
        if hint.category_id != t.category_id:
            subcategories.forget_marks(db, u, [t.id])
        t.category_id, t.category_source, t.needs_review, t.review_reason = hint.category_id, "user", False, None
        _audit(db, t, "update", before)
        merchant_hints.answer(db, u, t, hint)
        merchant_hints.record(db, u, t)  # takes back an earlier vote of the person: the hint is not their own vote
        matching.sync(db, u)
    else:
        merchant_hints.answer(db, u, t, None)
    db.commit()
    return tx_out(t, hints=merchant_hints.for_transactions(db, u, [t]))


@router.delete("/transactions/{tx_id}", response_model=Ok)
def delete_transaction(tx_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Manual operations are deleted. Imported ones cannot be: cancel them with POST /transactions/{id}/void.
    The imported side of a transfer stays and only loses its pair."""
    t = _own_tx(db, u, tx_id)
    if t.source != "manual":
        raise ApiError(409, "Операцию из выписки нельзя удалить, её можно только отменить")
    legs = [t]
    if t.transfer_group:  # a transfer is two linked operations: those entered by hand go together
        sides = list(db.scalars(select(Transaction).where(Transaction.user_id == u.id,
                                                          Transaction.transfer_group == t.transfer_group)))
        legs = [x for x in sides if x.source == "manual"]
        for kept in sides:
            if kept.source != "manual":
                kept.transfer_group = None
    for leg in legs:
        _audit(db, leg, "delete", _snapshot(leg))
        db.execute(delete(PlannedSettlement).where(PlannedSettlement.transaction_id == leg.id))
        db.execute(delete(ObligationLink).where(ObligationLink.transaction_id == leg.id))
        db.execute(delete(IncomeLink).where(IncomeLink.transaction_id == leg.id))
        db.delete(leg)
    db.flush()
    goals_svc.sync(db, u)  # money that went to a goal leaves it with the transfer
    db.commit()
    return Ok()


@router.post("/transactions/{tx_id}/void", response_model=TransactionOut)
def void_transaction(tx_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Cancel an operation: it stays in the history but leaves every total, balance and forecast."""
    t = _own_tx(db, u, tx_id)
    before = _snapshot(t)
    t.voided = True
    _audit(db, t, "void", before)
    matching.sync(db, u)
    db.commit()
    return tx_out(t)


@router.post("/transactions/{tx_id}/restore", response_model=TransactionOut)
def restore_transaction(tx_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    t = _own_tx(db, u, tx_id)
    before = _snapshot(t)
    t.voided = False
    _audit(db, t, "restore", before)
    matching.sync(db, u)
    db.commit()
    return tx_out(t)


@router.get("/transactions/{tx_id}/history", response_model=list[TransactionEditOut])
def transaction_history(tx_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    t = _own_tx(db, u, tx_id)
    rows = db.scalars(select(TransactionEdit).where(TransactionEdit.transaction_id == t.id,
                                                    TransactionEdit.user_id == u.id).order_by(TransactionEdit.id))
    return [TransactionEditOut(action=e.action, before=e.before, after=e.after, at=e.created_at.isoformat()) for e in rows]


@router.put("/transactions/{tx_id}/goal", response_model=TransactionOut)
def set_goal(tx_id: PathId, body: TxGoalIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Put a move between own accounts towards a goal, move it to another one or take it out. One transfer is
    counted once, whichever of its two sides is named."""
    t = _own_tx(db, u, tx_id)
    goal = None
    if body.goalId is not None:
        goal = db.get(Goal, n) if (n := parse_id(body.goalId)) else None
        if goal is None or goal.user_id != u.id:
            raise ApiError(404, "Цель не найдена")
        goals_svc.not_linked(db, goal)
        if t.voided or not goals_svc.own_move(t):
            raise ApiError(422, "В цель можно записать только действующий перевод между своими счетами")
    have = goals_svc.of_transaction(db, t)
    if have is not None:
        goals_svc.withdraw(db, have)
        db.flush()
    if goal is not None:
        side = max(goals_svc.legs(db, t), key=lambda x: x.amount_minor)  # the receiving side
        value = goals_svc.value_minor(db, side)
        if value is None:
            raise ApiError(422, "Нет курса валюты: сумму в тенге посчитать нельзя")
        goals_svc.contribute(db, goal, value, acc_svc.tx_date(side), transaction_id=side.id)
    db.commit()
    return tx_out(t)


@router.patch("/transactions/{tx_id}/kind", response_model=TransactionOut)
def set_kind(tx_id: PathId, body: TxKindIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """The user's decision about the operation type (expense, income, own transfer, transfer to someone else).
    It is stored next to the imported original, which is not changed, and wins over automatic rules (FR-10, FR-17).
    saveRule applies it to every operation of the merchant and to future imports."""
    t = _own_tx(db, u, tx_id)
    before = _snapshot(t)
    t.user_kind = body.kind
    t.savings_optout = body.kind is not None  # a type set by hand wins over the savings rules
    t.needs_review = False
    _audit(db, t, "update", before)
    if body.saveRule:
        for other in db.scalars(select(Transaction).where(Transaction.user_id == u.id, Transaction.merchant == t.merchant)):
            other.user_kind = body.kind
            other.savings_optout = t.savings_optout
        rule = db.scalar(select(MerchantRule).where(MerchantRule.user_id == u.id, MerchantRule.merchant == t.merchant))
        if rule:
            rule.kind = body.kind
        elif body.kind:
            db.add(MerchantRule(user_id=u.id, merchant=t.merchant, category_id=t.category_id, kind=body.kind))
    matching.sync(db, u)
    db.commit()
    return tx_out(t)


@router.post("/transactions/bulk-categorize", response_model=Ok)
def bulk_categorize(body: BulkCategorizeIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Apply a category to every operation of a merchant and remember it as a rule for future imports."""
    categories_svc.check(db, u.id, body.category)
    for t in db.scalars(select(Transaction).where(Transaction.user_id == u.id, Transaction.merchant == body.merchant)):
        if body.category != t.category_id:
            subcategories.forget_marks(db, u, [t.id])
        t.category_id, t.category_source, t.needs_review, t.review_reason = body.category, "user", False, None
        merchant_hints.record(db, u, t)  # one vote per merchant: a repeated choice changes nothing
    rule = db.scalar(select(MerchantRule).where(MerchantRule.user_id == u.id, MerchantRule.merchant == body.merchant))
    if rule:
        rule.category_id = body.category
    else:
        db.add(MerchantRule(user_id=u.id, merchant=body.merchant, category_id=body.category))
    db.commit()
    return Ok()


@router.get("/merchant-rules", response_model=list[MerchantRuleOut])
def rules(u: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(MerchantRule).where(MerchantRule.user_id == u.id).order_by(MerchantRule.id))
    return [MerchantRuleOut(id=str(r.id), merchant=r.merchant, categoryId=r.category_id, kind=r.kind) for r in rows]


@router.delete("/merchant-rules/{rule_id}", response_model=Ok)
def delete_rule(rule_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    r = db.get(MerchantRule, rule_id)
    if not r or r.user_id != u.id:
        raise ApiError(404, "Правило не найдено")
    db.delete(r)
    db.commit()
    return Ok()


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
    return ImportReportOut(notes=notes or [], goalProposal=goal, topupPayment=topup, hinted=hinted, id=str(b.id), status=b.status, parsed=b.parsed, needsReview=b.needs_review, bank=b.bank,
                           period={"from": (b.period_from or as_of(owner)).isoformat(), "to": (b.period_to or as_of(owner)).isoformat()},
                           warnings=warnings or b.warnings or [], skipped=b.skipped or 0, duplicates=b.duplicates or 0,
                           accountId=str(acc.id) if acc else None,
                           accountName=acc.name if acc else None)


async def _parse_upload(request: Request, db: Session, u: User):
    hit(db, [(40, ("upload", str(u.id)))])  # parsing a PDF costs a process: one person cannot keep them all busy
    form = await request.form()
    bank, file = str(form.get("bank", "")), form.get("file")
    if not isinstance(file, UploadFile):
        raise ApiError(422, "Приложите файл выписки в поле file")
    # for the admin's list of failed imports: the bank the person chose, never anything from the file
    request.state.note = f"bank={bank}" if re.fullmatch(r"[A-Za-zА-Яа-яЁё ]{2,30}", bank) else None
    data = await file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise ApiError(413, "Файл больше 10 МБ")
    try:
        return await sandbox.parse(data, bank), form
    except sandbox.Busy:
        raise ApiError(429, "Сейчас разбираются другие выписки. Повторите через минуту.", headers={"Retry-After": "60"}) from None
    except sandbox.ParseTimeout:
        raise ApiError(422, f"Разбор выписки занял больше {sandbox.TIMEOUT} с и был остановлен. Загрузите выписку по частям (например, по месяцам)") from None
    except LookupError as e:
        raise ApiError(422, str(e)) from None
    except NotImplementedError:
        raise ApiError(501, "Разбор PDF-выписок этого банка ещё не реализован. Используйте демо-импорт (JSON).") from None
    except ValueError as e:
        raise ApiError(422, f"Не удалось прочитать выписку: {e}") from None


@router.get("/coverage", response_model=CoverageOut)
def statement_coverage(u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Periods of the imported statements by account: gaps between them, quiet stretches, and whether the history
    is long enough for the forecast's probabilities."""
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


@router.post("/imports/preview", response_model=ImportPreviewOut, dependencies=[Depends(gate("imports"))])
async def preview_import(request: Request, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Parse a PDF without saving anything: which bank and account (number mask from the header), how many operations,
    and which of the user's accounts it would go to. The user confirms or picks another account before importing."""
    parsed, _ = await _parse_upload(request, db, u)
    if parsed.contracts:  # a debt certificate: no account and no operations, the person compares it with the loans
        issued = parsed.issued_on.isoformat()
        return ImportPreviewOut(bank=parsed.bank, accountName=parsed.account_name, currency="KZT", periodFrom=issued,
                                periodTo=issued, operations=0, needsChoice=False, accounts=[], warnings=parsed.warnings,
                                certificate=debt_certificate.preview(db, u, parsed))
    acc, how = imports.match_account(db, u, parsed)
    own = db.scalars(select(Account).where(Account.user_id == u.id).order_by(Account.id)).all()
    dates = [r.booked_on for r in parsed.rows]
    return ImportPreviewOut(
        bank=parsed.bank, accountName=parsed.account_name, numberMask=parsed.account_mask,
        currency=imports.statement_currency(parsed),
        periodFrom=(parsed.period_from or (min(dates) if dates else None) or as_of(u)).isoformat(),
        periodTo=(parsed.period_to or (max(dates) if dates else None) or as_of(u)).isoformat(),
        operations=len(parsed.rows),
        openingBalance=None if parsed.opening_balance_minor is None else to_major(parsed.opening_balance_minor),
        closingBalance=None if parsed.closing_balance_minor is None else to_major(parsed.closing_balance_minor),
        suggestedAccountId=str(acc.id) if acc else None, matchedBy=how,
        needsChoice=how not in ("number", "saved"),
        accounts=[ImportAccountOption(id=str(a.id), bank=a.bank, name=a.name, currency=a.currency,
                                      numberMask=a.number_mask) for a in own],
        warnings=parsed.warnings)


def _link_out(db: Session, link: StatementLink) -> StatementLinkOut:
    acc = db.get(Account, link.account_id)
    bank, _, rest = link.statement_key.partition("|")
    return StatementLinkOut(id=str(link.id), bank=bank, label=rest.removeprefix("name:"), currency=link.currency or None,
                            accountId=str(acc.id), accountName=acc.name)


def _own_link(db: Session, u: User, link_id: int) -> StatementLink:
    link = db.get(StatementLink, link_id)
    if not link or link.user_id != u.id:
        raise ApiError(404, "Привязка не найдена")
    return link


@router.get("/imports/links", response_model=list[StatementLinkOut], dependencies=[Depends(gate("imports"))])
def list_statement_links(u: User = Depends(current_user), db: Session = Depends(get_db)):
    """The accounts the person chose by hand for a statement: later statements with the same card go there alone."""
    rows = db.scalars(select(StatementLink).where(StatementLink.user_id == u.id).order_by(StatementLink.id)).all()
    return [_link_out(db, link) for link in rows if db.get(Account, link.account_id)]


@router.patch("/imports/links/{link_id}", response_model=StatementLinkOut, dependencies=[Depends(gate("imports"))])
def change_statement_link(link_id: PathId, body: StatementLinkIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    link = _own_link(db, u, link_id)
    acc = _own_account(db, u, n) if (n := parse_id(body.accountId)) else None
    if acc is None:
        raise ApiError(404, "Счёт не найден")
    if link.currency and acc.currency != link.currency:
        raise ApiError(422, "Счёт в другой валюте, чем выписка")
    link.account_id = acc.id
    db.commit()
    return _link_out(db, link)


@router.delete("/imports/links/{link_id}", response_model=Ok, dependencies=[Depends(gate("imports"))])
def reset_statement_link(link_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Forget the answer: the next statement is matched by its number again, or asks."""
    db.delete(_own_link(db, u, link_id))
    db.commit()
    return Ok()


@router.post("/accounts/{account_id}/move-operations", response_model=Ok)
def move_operations(account_id: PathId, body: MoveOperationsIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Move every operation, import record and statement link of one account to another of the user's accounts
    (for a statement that went to the wrong account). Balances on dates (checkpoints) stay with the old account."""
    src = _own_account(db, u, account_id)
    dst = _own_account(db, u, n) if (n := parse_id(body.targetAccountId)) else None
    if dst is None:
        raise ApiError(404, "Счёт не найден")
    if dst.id == src.id:
        raise ApiError(422, "Выберите другой счёт")
    if dst.currency != src.currency:  # as deleting an account with a move: a tenge account holds no dollar operations
        raise ApiError(422, "Операции можно перенести только на счёт в той же валюте")
    for t in db.scalars(select(Transaction).where(Transaction.user_id == u.id, Transaction.account_id == src.id)):
        before = _snapshot(t)
        t.account_id = dst.id
        db.flush()
        _audit(db, t, "update", before)
    for b in db.scalars(select(ImportBatch).where(ImportBatch.user_id == u.id, ImportBatch.account_id == src.id)):
        b.account_id = dst.id
    statement_links.retarget(db, src.id, dst.id)
    if src.statement_key and dst.statement_key is None:
        dst.statement_key, dst.number_mask = src.statement_key, src.number_mask
        src.statement_key, src.number_mask = None, None
    db.commit()
    return Ok()


def _own_import(db: Session, u: User, import_id: int) -> ImportBatch:
    b = db.get(ImportBatch, import_id)
    if not b or b.user_id != u.id:
        raise ApiError(404, "Загрузка не найдена")
    return b


def _undo_out(i: import_undo.Impact) -> ImportUndoOut:
    return ImportUndoOut(operations=i.operations, edited=i.edited, linked=i.linked, transfers=i.transfers,
                         checkpoint=i.checkpoint, removesAccount=i.removes_account, legacy=i.legacy)


@router.get("/imports", response_model=list[ImportItemOut])
def list_imports(u: User = Depends(current_user), db: Session = Depends(get_db)):
    """The person's uploaded statements, newest first: one of them can be undone (a statement in the wrong account)."""
    names = {a.id: a.name for a in db.scalars(select(Account).where(Account.user_id == u.id))}
    rows = db.scalars(select(ImportBatch).where(ImportBatch.user_id == u.id)
                      .order_by(ImportBatch.created_at.desc(), ImportBatch.id.desc()).limit(200))
    return [ImportItemOut(id=str(b.id), bank=b.bank, source=b.source,
                          accountId=str(b.account_id) if b.account_id else None, accountName=names.get(b.account_id),
                          periodFrom=b.period_from.isoformat() if b.period_from else None,
                          periodTo=b.period_to.isoformat() if b.period_to else None,
                          parsed=b.parsed or 0, duplicates=b.duplicates or 0,
                          createdAt=b.created_at.isoformat()) for b in rows]


@router.get("/imports/{import_id}/undo", response_model=ImportUndoOut)
def import_undo_preview(import_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """What undoing this import would remove: shown before the person confirms."""
    return _undo_out(import_undo.impact(db, _own_import(db, u, import_id)))


@router.delete("/imports/{import_id}", response_model=ImportUndoOut)
def undo_import(import_id: PathId, confirmCount: int | None = Query(default=None, ge=0, le=10**7),
                u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Undo an import as if the statement was never uploaded (services/import_undo.py, SoT-017). `confirmCount` must
    equal the number of its operations. Then the statement can be uploaded again to the right account."""
    out = import_undo.undo(db, u, _own_import(db, u, import_id), confirmCount)
    db.commit()
    return _undo_out(out)


@router.post("/imports", response_model=ImportReportOut, status_code=201, dependencies=[Depends(gate("imports"))])
async def import_statement(request: Request, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """JSON {"bank": "..."} runs a synthetic demo statement through the real pipeline. multipart (fields `bank`,
    `file`, optional `accountId` = "auto" | "new" | an account id) is the real PDF path: the bank is detected from the
    PDF (Kaspi Gold and deposit, Kaspi Pay, Halyk, Freedom Bank, ForteBank card and deposit, Eurasian Bank, Bank CenterCredit
    and Otbasy Bank deposits); the account is the one the user confirmed in the preview."""
    ctype = request.headers.get("content-type", "")
    if ctype.startswith("multipart/"):
        parsed, form = await _parse_upload(request, db, u)
        if parsed.contracts:
            raise ApiError(422, "Это справка о задолженности, а не выписка: проверьте остатки и подтвердите их")
        began = time.perf_counter()
        try:
            batch = imports.import_statement(db, u, parsed, source="pdf", target=str(form.get("accountId") or "auto"))
        except LookupError as e:
            logs.event("import_failed", reason="account_not_found")
            raise ApiError(404, str(e)) from None
        logs.event("import_done", bank=batch.bank, count=batch.parsed, skipped=batch.skipped, duplicates=batch.duplicates,
                   review=batch.needs_review, duration_ms=round((time.perf_counter() - began) * 1000))
        return report(batch, parsed.warnings, db, parsed.notes)
    if not demo_allowed():  # the JSON form generates made-up operations: never in production
        raise ApiError(404, "Не найдено")
    try:
        bank = ImportJsonIn.model_validate(await request.json()).bank
    except ValueError:
        raise ApiError(422, "Ожидается JSON {\"bank\": \"...\"} или multipart с файлом") from None
    today = as_of(u)
    parsed = synthetic.generate(bank, today - timedelta(days=SYNTHETIC_DAYS), today - timedelta(days=1))
    return report(imports.import_statement(db, u, parsed, source="synthetic"), db=db)
