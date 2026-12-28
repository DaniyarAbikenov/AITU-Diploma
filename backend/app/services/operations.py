"""Operations: how one is shown, entered, edited, cancelled and linked to a goal. Every change leaves a row in its history."""
import uuid
from datetime import date, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, object_session

from app.core.config import as_of
from app.core.errors import ApiError
from app.core.inputs import parse_id
from app.core.money import to_major, to_minor
from app.models import (
    Account,
    Goal,
    GoalContribution,
    ImportBatch,
    IncomeLink,
    MerchantRule,
    Obligation,
    ObligationLink,
    PlannedSettlement,
    Transaction,
    TransactionEdit,
    User,
)
from app.repositories.owned import owned
from app.schemas import (
    AttachOperationsIn,
    AttachOperationsOut,
    BulkCategorizeIn,
    CategoryHintOut,
    MoveOperationsIn,
    Ok,
    RecategorizeIn,
    TransactionEditOut,
    TransactionIn,
    TransactionOut,
    TxGoalIn,
    TxHintIn,
    TxKindIn,
    TxTotalsOut,
)
from app.services import accounts as acc_svc
from app.services import analytics, matching, merchant_hints, statement_links, subcategories
from app.services import categories as categories_svc
from app.services import goals as goals_svc
from app.services.account_edit import own_account


def links_of(db: Session, u_id: int, tx_id: int | None = None) -> dict[int, tuple[int, str]]:
    """Operation id -> (id, name) of the payment it is linked to."""
    stmt = (select(ObligationLink.transaction_id, Obligation.id, Obligation.name)
            .join(Obligation, Obligation.id == ObligationLink.obligation_id)
            .join(Transaction, Transaction.id == ObligationLink.transaction_id)
            .where(ObligationLink.user_id == u_id, ObligationLink.rejected.is_(False), Obligation.rejected.is_(False),
                   acc_svc.is_cashflow()))
    if tx_id is not None:
        stmt = stmt.where(ObligationLink.transaction_id == tx_id)
    return {t: (o, name) for t, o, name in db.execute(stmt)}


def goals_of(db: Session, u_id: int) -> dict:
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


def pairs_of(db: Session, u_id: int, group: str | None = None) -> dict[str, list[tuple[int, int]]]:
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
        pairs = pairs_of(db, t.user_id, t.transfer_group) if db is not None else {}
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
        goals = goals_of(db, t.user_id) if db is not None else {}
    goal = goals.get(t.id) or goals.get(t.transfer_group)
    if links is None:
        db = object_session(t)
        links = links_of(db, t.user_id, t.id) if db is not None else {}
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


def edit_view(t: Transaction) -> dict:
    o = tx_out(t)
    return {"date": o.date, "amount": o.amount, "merchant": o.merchant, "category": o.categoryId, "note": o.note,
            "account": o.accountId, "kind": o.kind, "voided": o.voided, "unplanned": o.unplanned}


def record_edit(db: Session, t: Transaction, action: str, before: dict | None) -> None:
    after = None if action == "delete" else edit_view(t)
    db.add(TransactionEdit(user_id=t.user_id, transaction_id=t.id, action=action, before=before, after=after))


def own_operation(db: Session, u: User, tx_id: int) -> Transaction:
    return owned(db, u, Transaction, tx_id, "Операция не найдена")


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


def attach_operations(db: Session, u: User, body: AttachOperationsIn) -> AttachOperationsOut:
    acc = own_account(db, u, n) if (n := parse_id(body.accountId)) else None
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
        before = edit_view(t)
        t.account_id = acc.id
        db.flush()
        record_edit(db, t, "update", before)
    db.flush()
    matching.sync(db, u)
    db.commit()
    return AttachOperationsOut(attached=len(rows))


def transaction_totals(db: Session, u: User, date_from: date | None, date_to: date | None, account: int | None,
                       bank: str | None) -> TxTotalsOut:
    t = analytics.totals(db, u, date_from, date_to, account, bank)
    return TxTotalsOut(income=to_major(t.income), expense=to_major(t.expense), own=to_major(t.own),
                       unconverted=t.unpriced, debtExtra=to_major(t.debt_extra))


def list_operations(db: Session, u: User, date_from: date | None, date_to: date | None, category: str | None,
                    subcategory: str | None, account: int | None, unassigned: bool, bank: str | None, q: str | None, limit: int, offset: int,
                    needs_review: bool | None = None, voided: bool | None = None, kind: str | None = None,
                    ids: list[int] | None = None) -> list[TransactionOut]:
    stmt = select(Transaction).where(Transaction.user_id == u.id)
    if needs_review is not None:  # the review queue (True) or what is already decided (False)
        stmt = stmt.where(Transaction.needs_review.is_(needs_review))
    if voided is not None:  # cancelled operations only (True) or without them (False); None = both, as before
        stmt = stmt.where(Transaction.voided.is_(voided))
    if ids is not None:  # chosen operations, e.g. the other leg of a transfer
        stmt = stmt.where(Transaction.id.in_(ids))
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
    if q or subcategory or kind:  # decided in Python, so the page is cut after them
        found = list(db.scalars(stmt))
        if kind:  # the effective kind: the person's word over the import (income, expense, transfer_own...)
            found = [t for t in found if acc_svc.effective_kind(t) == kind]
        if q:  # a mask, like in the rules of payments: SQL LIKE does not fold Cyrillic case on SQLite
            key = matching.search_key(q)
            found = [t for t in found if matching.matches(key, matching.normalize(t.merchant))]
        if subcategory:  # "none" = the operations of the category whose subcategory is not known
            known = subcategories.of_operations(db, u, category, found)
            found = [t for t in found if known[t.id] == (None if subcategory == "none" else subcategory)]
        rows = found[offset:offset + limit]
    else:
        rows = list(db.scalars(stmt.limit(limit).offset(offset)))
    links = links_of(db, u.id)
    goals = goals_of(db, u.id)
    pairs = pairs_of(db, u.id)
    hints = merchant_hints.for_transactions(db, u, rows)
    return [tx_out(t, links, goals, pairs, hints) for t in rows]


def create_transaction(db: Session, u: User, body: TransactionIn) -> TransactionOut:
    if body.amount == 0:
        raise ApiError(422, "Сумма операции не может быть нулевой")
    acc = own_account(db, u, n) if (n := parse_id(body.accountId)) else None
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
    record_edit(db, t, "create", None)
    matching.sync(db, u)
    db.commit()
    return tx_out(t)


def update_transaction(db: Session, u: User, tx_id: int, body: RecategorizeIn) -> TransactionOut:
    t = own_operation(db, u, tx_id)
    before = edit_view(t)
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
            target = own_account(db, u, int(body.accountId)).id
            if target != t.account_id and target == _counter(t, None):
                raise ApiError(422, "На этом счёте другая сторона перевода: счета «откуда» и «куда» должны различаться")
            t.account_id = target
    elif body.merchant and body.merchant.strip() != t.merchant:
        t.user_note = body.merchant.strip()  # the imported description stays; the user's wording goes to the note
    db.flush()
    if edit_view(t) != before:
        record_edit(db, t, "update", before)
    matching.sync(db, u)
    db.commit()
    return tx_out(t)


def answer_hint(db: Session, u: User, tx_id: int, body: TxHintIn) -> TransactionOut:
    t = own_operation(db, u, tx_id)
    hint = merchant_hints.for_transactions(db, u, [t]).get(t.id)
    if hint is None:
        raise ApiError(409, "Подсказки для этой операции уже нет")
    if body.accept:
        before = edit_view(t)
        if hint.category_id != t.category_id:
            subcategories.forget_marks(db, u, [t.id])
        t.category_id, t.category_source, t.needs_review, t.review_reason = hint.category_id, "user", False, None
        record_edit(db, t, "update", before)
        merchant_hints.answer(db, u, t, hint)
        merchant_hints.record(db, u, t)  # takes back an earlier vote of the person: the hint is not their own vote
        matching.sync(db, u)
    else:
        merchant_hints.answer(db, u, t, None)
    db.commit()
    return tx_out(t, hints=merchant_hints.for_transactions(db, u, [t]))


def delete_transaction(db: Session, u: User, tx_id: int) -> Ok:
    t = own_operation(db, u, tx_id)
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
        record_edit(db, leg, "delete", edit_view(leg))
        db.execute(delete(PlannedSettlement).where(PlannedSettlement.transaction_id == leg.id))
        db.execute(delete(ObligationLink).where(ObligationLink.transaction_id == leg.id))
        db.execute(delete(IncomeLink).where(IncomeLink.transaction_id == leg.id))
        db.delete(leg)
    db.flush()
    goals_svc.sync(db, u)  # money that went to a goal leaves it with the transfer
    db.commit()
    return Ok()


def void_transaction(db: Session, u: User, tx_id: int) -> TransactionOut:
    t = own_operation(db, u, tx_id)
    before = edit_view(t)
    t.voided = True
    record_edit(db, t, "void", before)
    matching.sync(db, u)
    db.commit()
    return tx_out(t)


def restore_transaction(db: Session, u: User, tx_id: int) -> TransactionOut:
    t = own_operation(db, u, tx_id)
    before = edit_view(t)
    t.voided = False
    record_edit(db, t, "restore", before)
    matching.sync(db, u)
    db.commit()
    return tx_out(t)


def transaction_history(db: Session, u: User, tx_id: int) -> list[TransactionEditOut]:
    t = own_operation(db, u, tx_id)
    rows = db.scalars(select(TransactionEdit).where(TransactionEdit.transaction_id == t.id,
                                                    TransactionEdit.user_id == u.id).order_by(TransactionEdit.id))
    return [TransactionEditOut(action=e.action, before=e.before, after=e.after, at=e.created_at.isoformat()) for e in rows]


def set_goal(db: Session, u: User, tx_id: int, body: TxGoalIn) -> TransactionOut:
    t = own_operation(db, u, tx_id)
    goal = None
    if body.goalId is not None:
        goal = owned(db, u, Goal, body.goalId, "Цель не найдена")
        goals_svc.not_linked(db, goal)
        if t.voided or not goals_svc.own_move(t):
            raise ApiError(422, "В цель можно записать только действующий перевод между своими счетами")
    have = goals_svc.of_transaction(db, t)
    sign = -1 if have is not None and have.amount_minor < 0 else 1  # a withdrawal stays one in another goal
    if have is not None:
        goals_svc.withdraw(db, have)
        db.flush()
    if goal is not None:
        side = max(goals_svc.legs(db, t), key=lambda x: x.amount_minor)  # the receiving side
        value = goals_svc.value_minor(db, side)
        if value is None:
            raise ApiError(422, "Нет курса валюты: сумму в тенге посчитать нельзя")
        goals_svc.contribute(db, goal, sign * value, acc_svc.tx_date(side), transaction_id=side.id)
    db.commit()
    return tx_out(t)


def set_kind(db: Session, u: User, tx_id: int, body: TxKindIn) -> TransactionOut:
    t = own_operation(db, u, tx_id)
    before = edit_view(t)
    t.user_kind = body.kind
    t.savings_optout = body.kind is not None  # a type set by hand wins over the savings rules
    t.needs_review = False
    record_edit(db, t, "update", before)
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


def bulk_categorize(db: Session, u: User, body: BulkCategorizeIn) -> Ok:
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


def move_operations(db: Session, u: User, account_id: int, body: MoveOperationsIn) -> Ok:
    src = own_account(db, u, account_id)
    dst = own_account(db, u, n) if (n := parse_id(body.targetAccountId)) else None
    if dst is None:
        raise ApiError(404, "Счёт не найден")
    if dst.id == src.id:
        raise ApiError(422, "Выберите другой счёт")
    if dst.currency != src.currency:  # as deleting an account with a move: a tenge account holds no dollar operations
        raise ApiError(422, "Операции можно перенести только на счёт в той же валюте")
    for t in db.scalars(select(Transaction).where(Transaction.user_id == u.id, Transaction.account_id == src.id)):
        before = edit_view(t)
        t.account_id = dst.id
        db.flush()
        record_edit(db, t, "update", before)
    for b in db.scalars(select(ImportBatch).where(ImportBatch.user_id == u.id, ImportBatch.account_id == src.id)):
        b.account_id = dst.id
    statement_links.retarget(db, src.id, dst.id)
    if src.statement_key and dst.statement_key is None:
        dst.statement_key, dst.number_mask = src.statement_key, src.number_mask
        src.statement_key, src.number_mask = None, None
    db.commit()
    return Ok()
