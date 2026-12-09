"""Moves between the user's own accounts: two linked operations that are neither income nor expense (FR-18)."""
import hashlib
import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func, insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import as_of
from app.core.db import get_db
from app.core.errors import ApiError
from app.core.inputs import parse_id
from app.core.money import to_major, to_minor
from app.core.security import current_user
from app.models import Account, Goal, Transaction, TransactionEdit, TransferRequest, User
from app.routers.data import tx_out
from app.schemas import LinkIn, TransactionOut, TransferCandidate, TransferIn, TransferPairIn
from app.services import accounts as acc_svc
from app.services import goals as goals_svc
from app.services import matching
from app.services import fx
from app.services.imports import transfer_candidates

router = APIRouter(tags=["data"])


def _account(db: Session, u: User, account_id: str) -> Account:
    a = db.get(Account, n) if (n := parse_id(account_id)) else None
    if not a or a.user_id != u.id:
        raise ApiError(404, "Счёт не найден")
    return a


def _same_day_minor(db: Session, a: Account, known_on: str | None) -> int:
    """Manual operations entered after the balance was recorded but dated on that very day: the shown balance counts
    only later days, so without this the same money could be transferred again and again."""
    cp = acc_svc.latest_checkpoint(db, a)
    if cp is None or known_on is None:
        return 0
    return int(db.scalar(select(func.coalesce(func.sum(acc_svc.eff_amount), 0)).where(
        Transaction.account_id == a.id, Transaction.source == "manual", Transaction.voided.is_(False),
        acc_svc.eff_date == date.fromisoformat(known_on),
        Transaction.id.in_(select(TransactionEdit.transaction_id).where(
            TransactionEdit.user_id == a.user_id, TransactionEdit.action == "create", TransactionEdit.created_at > cp.created_at)))) or 0)


@router.post("/transfers", response_model=list[TransactionOut], status_code=201)
def create_transfer(body: TransferIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Both legs are written in one commit. The source must hold enough available money (frozen money is not)."""
    group = f"tr-{body.requestId}"
    digest = hashlib.sha256(body.model_dump_json(exclude={"requestId"}).encode()).hexdigest()
    # the first write of the transaction: a concurrent repeat waits here and then finds the row
    try:
        db.execute(insert(TransferRequest).values(user_id=u.id, request_id=body.requestId, body_hash=digest))
        fresh = True
    except IntegrityError:
        db.rollback()
        fresh = False
        known = db.scalar(select(TransferRequest).where(TransferRequest.user_id == u.id, TransferRequest.request_id == body.requestId))
        if known is not None and known.body_hash != digest:
            raise ApiError(409, "Этот запрос уже использован для другого перевода") from None
    done = list(db.scalars(select(Transaction).where(Transaction.user_id == u.id, Transaction.transfer_group == group)
                           .order_by(Transaction.amount_minor)))
    if done:  # the same request repeated (double click, retry after a network error): no second transfer
        return [tx_out(t) for t in done]
    if not fresh:
        raise ApiError(409, "Этот перевод уже был выполнен и удалён")
    src, dst = _account(db, u, body.fromAccountId), _account(db, u, body.toAccountId)
    if src.id == dst.id:
        raise ApiError(422, "Выберите два разных счёта")
    on = date.fromisoformat(body.date)
    if on > as_of(u):
        raise ApiError(422, "Перевод не может быть в будущем. Будущий перевод добавьте как плановую статью.")
    out_minor = to_minor(body.amount)
    if body.toAmount is not None:
        in_minor = to_minor(body.toAmount)
    elif src.currency == dst.currency:
        in_minor = out_minor
    else:  # the official rate of the transfer date; the amount the bank really credited can be typed instead
        in_minor = fx.convert_on(db, out_minor, src.currency, dst.currency, on)
        if not in_minor:
            raise ApiError(422, "Нет курса на эту дату: укажите сумму зачисления")
    # PostgreSQL: one transfer at a time per account (fixed order, no deadlock); SQLite is already under its write lock
    db.execute(select(Account.id).where(Account.id.in_([src.id, dst.id])).order_by(Account.id).with_for_update())
    info = acc_svc.account_out(db, src)
    if (info.balanceKnown and info.availableBalance is not None
            and to_minor(info.availableBalance) + _same_day_minor(db, src, info.balanceAsOf) < out_minor):
        raise ApiError(422, "На счёте-источнике недостаточно доступных средств")
    goal = None
    if body.goalId is not None:
        goal = db.get(Goal, n) if (n := parse_id(body.goalId)) else None
        if goal is None or goal.user_id != u.id:
            raise ApiError(404, "Цель не найдена")
        goals_svc.not_linked(db, goal)
    legs = []
    for acc, amount, name in ((src, -out_minor, f"Перевод на {dst.name}"), (dst, in_minor, f"Перевод с {src.name}")):
        t = Transaction(user_id=u.id, account_id=acc.id, booked_on=on, amount_minor=amount, currency=acc.currency,
                        merchant=name, category_id="transfers", category_source="user", needs_review=False,
                        internal=True, user_kind="transfer_own", source="manual", transfer_group=group,
                        user_note=(body.note or "").strip() or None, dedup_key="manual-" + uuid.uuid4().hex)
        db.add(t)
        legs.append(t)
    matching.sync(db, u)
    db.flush()
    if goal is not None:
        side = legs[1]
        value = goals_svc.value_minor(db, side)
        if value is None:
            raise ApiError(422, "Нет курса валюты: сумму в тенге посчитать нельзя")
        goals_svc.contribute(db, goal, value, on, transaction_id=side.id)
        db.flush()
    for t in legs:
        db.add(TransactionEdit(user_id=u.id, transaction_id=t.id, action="create", before=None,
                               after={"transfer": group, "amount": t.amount_minor / 100, "account": str(t.account_id)}))
    db.commit()
    return [tx_out(t) for t in legs]


@router.get("/transfers/candidates", response_model=list[TransferCandidate])
def candidates(u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Outgoing operations with more than one possible incoming twin: the user confirms which pair is the transfer."""
    return [TransferCandidate(outId=str(o.id), inIds=[str(i.id) for i in ins]) for o, ins in transfer_candidates(db, u)
            if len(ins) > 1]


PAIR_DAYS = 3  # banks book the two sides of one move up to a few days apart


def _other_side(db: Session, t: Transaction, a: Account, amount: int, slack: float = 0.0) -> Transaction | None:
    """The operation on account `a` that can be the other side of `t`: the exact opposite amount (within `slack` for a converted
    one), close in time."""
    day = acc_svc.tx_date(t)
    rows = db.scalars(select(Transaction).where(
        Transaction.user_id == t.user_id, Transaction.account_id == a.id, Transaction.voided.is_(False),
        Transaction.transfer_group.is_(None), acc_svc.eff_amount.between(amount - abs(round(amount * slack)), amount + abs(round(amount * slack))),
        acc_svc.eff_date.between(day - timedelta(days=PAIR_DAYS), day + timedelta(days=PAIR_DAYS))))
    fits = [x for x in rows if x.user_kind in (None, "transfer_own")]
    return min(fits, key=lambda x: (abs((acc_svc.tx_date(x) - day).days), abs(acc_svc.tx_amount(x) - amount), x.id), default=None)


@router.post("/transfers/pair", response_model=list[TransactionOut])
def pair_with_account(body: TransferPairIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Say which account is on the other side of an operation: link the matching operation there, or record it
    by hand when the user asks (no statement for that account)."""
    t = db.get(Transaction, n) if (n := parse_id(body.transactionId)) else None
    if not t or t.user_id != u.id:
        raise ApiError(404, "Операция не найдена")
    if t.account_id is None:
        raise ApiError(409, "У операции нет счёта: сначала привяжите её к счёту")
    other = _account(db, u, body.accountId)
    mine = _account(db, u, str(t.account_id))
    if other.id == mine.id:
        raise ApiError(422, "Выберите два разных счёта")
    # PostgreSQL: one change at a time per account, then look at the operation again
    db.execute(select(Account.id).where(Account.id.in_([mine.id, other.id])).order_by(Account.id).with_for_update())
    db.refresh(t)
    if t.voided:
        raise ApiError(409, "Операция отменена")
    if t.transfer_group:
        raise ApiError(409, "У этой операции уже есть другая сторона перевода")
    value = acc_svc.tx_amount(t)
    if other.currency == t.currency:
        size = abs(value)
    elif body.amount is not None:
        size = to_minor(body.amount)
    else:  # by the official rate of the operation's date
        size = fx.convert_on(db, abs(value), t.currency, other.currency, acc_svc.tx_date(t))
        if not size:
            raise ApiError(422, "Нет курса на эту дату: укажите сумму на другом счёте")
    amount = -size if value > 0 else size
    # a converted amount is not what the bank booked: a statement twin within 3 % of it is the same money
    twin = _other_side(db, t, other, amount, 0.03 if body.amount is None and other.currency != t.currency else 0.0)
    created = twin is None
    if created:
        if not body.createMissing:
            raise ApiError(422, f"На счёте «{other.name}» нет операции на {to_major(size):g} {other.currency} "
                                f"в пределах {PAIR_DAYS} дней. Если выписки по этому счёту нет, отметьте «записать вручную»")
        twin = Transaction(user_id=u.id, account_id=other.id, booked_on=acc_svc.tx_date(t), amount_minor=amount,
                           currency=other.currency, merchant=f"Перевод {'с' if amount > 0 else 'на'} {mine.name}", category_id="transfers", category_source="user",
                           needs_review=False, source="manual", dedup_key="manual-" + uuid.uuid4().hex)
        db.add(twin)
    group = f"link-{uuid.uuid4().hex[:12]}"
    for leg in (t, twin):
        leg.internal, leg.user_kind, leg.needs_review, leg.transfer_group = True, "transfer_own", False, group
        leg.savings_optout = False
    matching.sync(db, u)
    db.flush()
    if created:
        db.add(TransactionEdit(user_id=u.id, transaction_id=twin.id, action="create", before=None,
                               after={"transfer": group, "amount": twin.amount_minor / 100, "account": str(other.id)}))
    db.commit()
    return [tx_out(x) for x in sorted((t, twin), key=lambda x: acc_svc.tx_amount(x))]


@router.post("/transfers/link", response_model=list[TransactionOut])
def link(body: LinkIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Confirm that two operations are one transfer between own accounts (sets both as transfers, links them)."""
    pair = []
    for tid in (body.outId, body.inId):
        t = db.get(Transaction, n) if (n := parse_id(tid)) else None
        if not t or t.user_id != u.id:
            raise ApiError(404, "Операция не найдена")
        pair.append(t)
    o, i = pair
    if o.account_id is None or i.account_id is None:
        raise ApiError(409, "У операции нет счёта: сначала привяжите её к счёту")
    if o.account_id == i.account_id or o.amount_minor >= 0 or i.amount_minor <= 0:
        raise ApiError(422, "Нужны списание с одного счёта и зачисление на другой")
    group = f"link-{uuid.uuid4().hex[:12]}"
    for t in pair:
        t.internal, t.user_kind, t.needs_review, t.transfer_group = True, "transfer_own", False, group
        t.savings_optout = False
    matching.sync(db, u)
    db.commit()
    return [tx_out(t) for t in pair]
