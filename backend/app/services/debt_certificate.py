"""A bank's debt certificate against the user's loans (parsers/kaspi_debt.py). Nothing is written from the file
itself: the preview suggests which loan each contract is, the person confirms, and only then the debt left, the day of
the certificate and the overdue sum are saved. The monthly payment and its schedule stay as they were: the
certificate does not state them."""
from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import as_of
from app.core.errors import ApiError
from app.core.inputs import parse_id
from app.core.money import to_major, to_minor
from app.domain.months import month_key
from app.models import Obligation, User
from app.parsers.base import DebtContract, ParsedStatement
from app.services import loans, matching
from app.services import plan_money as pm

DEBT_SHARE = 0.05  # a debt within 5 % of what the app counts is taken for the same loan


def key_of(c: DebtContract) -> str:
    """The identity of a contract between two certificates, without the person's data."""
    if c.signed_on is None:
        return f"no|{c.mask}"
    return f"{c.signed_on.isoformat()}|{c.title.rsplit(' от ', 1)[0]}|{(c.limit_minor or 0) // 100}"


def _loans(db: Session, user: User) -> list[Obligation]:
    """The loans a certificate in tenge can speak about."""
    return list(db.scalars(select(Obligation).where(
        Obligation.user_id == user.id, Obligation.rejected.is_(False), Obligation.kind.in_(loans.LOAN_KINDS),
        Obligation.currency == "KZT").order_by(Obligation.id)).all())


def _close(a: int | None, b: int, share: float) -> bool:
    return a is not None and b > 0 and abs(a - b) <= b * share


def preview(db: Session, user: User, parsed: ParsedStatement) -> dict:
    """The contracts with the suggested loan of each (by the contract seen before, else by the amount borrowed, else
    by the debt left; only when exactly one loan fits), and the loans to compare with."""
    obs = _loans(db, user)
    now = {o.id: loans.balance(db, user, o).value for o in obs}
    taken: set[int] = set()
    found: dict[int, tuple[Obligation, str]] = {}
    tests = (
        ("contract", lambda c, o: o.contract_ref == key_of(c)),
        ("limit", lambda c, o: o.contract_ref is None and c.limit_minor is not None
                               and _close(o.principal_minor, c.limit_minor, 0.005)),
        ("debt", lambda c, o: o.contract_ref is None and _close(now[o.id], c.debt_minor, DEBT_SHARE)),
    )
    for how, fits in tests:
        hits = {i: [o for o in obs if o.id not in taken and fits(c, o)]
                for i, c in enumerate(parsed.contracts) if i not in found}
        for i, mine in hits.items():
            rivals = sum(mine[0] in other for other in hits.values()) if mine else 0
            if len(mine) == 1 and rivals == 1:
                found[i] = (mine[0], how)
                taken.add(mine[0].id)
    month = month_key(as_of(user))
    contracts = []
    for i, c in enumerate(parsed.contracts):
        o, how = found.get(i, (None, None))
        contracts.append({
            "key": key_of(c), "title": c.title, "mask": c.mask,
            "signedOn": c.signed_on.isoformat() if c.signed_on else None,
            "limit": None if c.limit_minor is None else to_major(c.limit_minor),
            "overdue": None if c.overdue_minor is None else to_major(c.overdue_minor),
            "debt": to_major(c.debt_minor), "closed": c.closed,
            "closedOn": c.closed_on.isoformat() if c.closed_on else None,
            "loanId": str(o.id) if o else None, "matchedBy": how})
    seen = {key_of(c) for c in parsed.contracts}
    matched = {o.id for o, _how in found.values()}

    def out(o: Obligation) -> dict:
        return {"id": str(o.id), "name": o.name,
                "payment": to_major(loans.due_minor(db, user, o, month) or pm.ob_minor(db, o, month)),
                "dayOfMonth": o.day_of_month,
                "debtLeft": None if now[o.id] is None else to_major(now[o.id]),
                "debtTypedOn": o.debt_left_on.isoformat() if o.debt_left_on else None}

    return {"issuedOn": parsed.issued_on.isoformat(), "contracts": contracts, "loans": [out(o) for o in obs],
            "missing": [out(o) for o in missing(obs, parsed, seen, matched, month)]}


def missing(obs: list[Obligation], parsed: ParsedStatement, seen: set[str], matched: set[int], month: str) -> list[Obligation]:
    """Loans an earlier certificate named (`contract_ref`) that this certificate does not list: the contract may be
    closed. The app never closes it itself: the person is asked. A loan already ended, or confirmed by an equal or newer
    certificate, is not asked about."""
    return [o for o in obs if o.contract_ref and o.contract_ref not in seen and o.id not in matched
            and o.certificate_on is not None and o.certificate_on < parsed.issued_on
            and (o.ends_at is None or o.ends_at >= month)]


def close(o: Obligation, day: date) -> None:
    """A loan the person says is closed on `day`: no debt left, no payments after that month. The one place that shuts
    a loan (the certificate and the loan window); the caller syncs the links and commits."""
    o.debt_left_minor, o.debt_left_on, o.certificate_on, o.overdue_minor = 0, day, day, None
    month = month_key(day)
    if o.ends_at is None or o.ends_at > month:
        o.ends_at = max(month, o.starts_at or month)


def apply(db: Session, user: User, issued_on: str, items: list, closed_loans: list[str] | None = None) -> tuple[int, int, int]:
    """Save what the person confirmed. All or nothing; the caller commits. Returns (updated, created, closed).
    `closed_loans`: loans the person said are closed (the contract is no longer in the certificate): they end this
    month with no debt left."""
    day = date.fromisoformat(issued_on)
    if day > as_of(user):
        raise ApiError(422, "Дата справки ещё не наступила")
    mine = {o.id: o for o in _loans(db, user)}
    used: set[int] = set()
    updated = created = 0
    for item in items:
        closed = date.fromisoformat(item.closedOn) if item.closedOn else None
        if item.action == "update":
            o = mine.get(parse_id(item.loanId))
            if o is None:
                raise ApiError(404, "Кредит не найден")
            if o.id in used:
                raise ApiError(422, "Один кредит нельзя выбрать для двух договоров")
            updated += 1
        else:
            if not (item.name and item.name.strip() and item.kind and item.payment and item.dayOfMonth):
                raise ApiError(422, "Для нового кредита укажите название, вид, платёж в месяц и день платежа")
            o = Obligation(user_id=user.id, name=item.name.strip(), kind=item.kind, amount_minor=to_minor(item.payment),
                           day_of_month=item.dayOfMonth, confirmed=True, category_id="credit")
            db.add(o)
            created += 1
        o.debt_left_minor = to_minor(item.debt)
        o.debt_left_on = o.certificate_on = day
        o.overdue_minor = None if item.overdue is None else to_minor(item.overdue)
        o.contract_ref = item.key
        if closed is not None and item.debt == 0:
            month = month_key(closed)
            if o.ends_at is None or o.ends_at > month:
                o.ends_at = max(month, o.starts_at or month)
        db.flush()
        used.add(o.id)
    shut = 0
    for raw in closed_loans or []:
        o = mine.get(parse_id(raw))
        if o is None:
            raise ApiError(404, "Кредит не найден")
        if o.id in used:
            raise ApiError(422, "Кредит нельзя обновить по договору и закрыть одновременно")
        close(o, day)
        shut += 1
    if not items and not shut:
        raise ApiError(422, "Нечего сохранять")
    matching.sync(db, user)
    return updated, created, shut
