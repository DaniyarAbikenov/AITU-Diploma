"""The user's rules for splitting a payout and the decisions on each payout. Nothing here moves money."""
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.money import to_major
from app.insights.snapshot import Snapshot
from app.models import AllocationRule, IncomeAllocation, Transaction, User
from app.services import analytics
from app.services import money_plan as svc

PROPOSAL_DAYS = 14


def items_out(items: list[dict]) -> list[dict]:
    """`rule` says which of the user's rules put this sum aside (items confirmed earlier may not carry it)."""
    return [{"type": x["type"], "id": x.get("id"), "name": x["name"], "amount": to_major(x["amountMinor"]), "rule": x.get("rule")}
            for x in items]


def _rules(db: Session, u: User) -> list[AllocationRule]:
    return list(db.scalars(select(AllocationRule).where(AllocationRule.user_id == u.id).order_by(AllocationRule.position)))


def _rule(r: AllocationRule) -> dict:
    return {"name": r.name, "kind": r.kind, "mode": r.mode, "value": r.value / 100}


def rules_out(db: Session, u: User) -> list[dict]:
    return [_rule(r) for r in _rules(db, u)]


def replace_rules(db: Session, u: User, rules: list[dict]) -> list[dict]:
    if len(rules) > 20:
        raise ApiError(422, "Не больше 20 правил")
    if sum(r["value"] for r in rules if r["mode"] == "percent") > 100:
        raise ApiError(422, "Сумма процентов больше 100")
    db.execute(delete(AllocationRule).where(AllocationRule.user_id == u.id))
    for i, r in enumerate(rules):
        db.add(AllocationRule(user_id=u.id, position=i, name=r["name"].strip(), kind=r["kind"], mode=r["mode"],
                              value=round(r["value"] * 100)))
    db.commit()
    return rules_out(db, u)


def _rule_text(r: AllocationRule) -> str:
    v = r.value / 100
    return f"«{r.name}»: " + (f"{v:g} % от поступления" if r.mode == "percent" else f"фиксированно {v:,.0f}".replace(",", " ") + " ₸")


def _split(s: Snapshot, rules: list[AllocationRule], amount: int) -> tuple[list[dict], int]:
    left, where = amount, {t["type"] + str(t["id"]): dict(t) for t in svc.targets(s)}
    out: list[dict] = []
    for r in rules:
        want = min(left, amount * r.value // 10_000 if r.mode == "percent" else r.value)
        if r.kind == "tax":
            got = [{"type": "tax", "id": None, "name": r.name, "amountMinor": want}] if want else []
        else:
            kind = "reserve" if r.kind == "reserve" else "goal"
            got = svc.distribute(want, [t for t in where.values() if t["type"] == kind])
            for g in got:
                where[g["type"] + str(g["id"])]["needMinor"] -= g["amountMinor"]
        left -= sum(g["amountMinor"] for g in got)
        out += [{**g, "rule": _rule_text(r)} for g in got]
    return out, left


def income_ops(s: Snapshot) -> list[Transaction]:
    """Payouts of the last two weeks: earned income as services/analytics decides it (the type the user set, else the
    income category), in every currency; a payout in another currency is split in tenge at the rate of its day."""
    return [t for t in s.cashflow_any(s.as_of - timedelta(days=PROPOSAL_DAYS), s.as_of)
            if analytics.is_received_income(t.user_kind, t.category_id, s.tenge(t) or 0)]


def proposals(db: Session, u: User) -> dict:
    s, rules = Snapshot(db, u), _rules(db, u)
    known = {r.transaction_id: r for r in db.scalars(select(IncomeAllocation).where(IncomeAllocation.user_id == u.id))}
    new = []
    for t in income_ops(s) if rules else []:
        if t.id not in known:
            items, left = _split(s, rules, s.tenge(t))
            new.append({"transactionId": str(t.id), "date": s.day(t).isoformat(), "name": t.merchant,
                        "amount": to_major(s.tenge(t)), "items": items_out(items), "left": to_major(left)})
    return {"proposals": new, "confirmed": [{"transactionId": str(r.transaction_id), "items": items_out(r.items)}
                                            for r in known.values() if r.status == "confirmed"]}


def decide(db: Session, u: User, tx_id: int, action: str) -> None:
    s = Snapshot(db, u)
    row = db.scalar(select(IncomeAllocation).where(IncomeAllocation.user_id == u.id,
                                                   IncomeAllocation.transaction_id == tx_id))
    if action == "done":
        if row is None or row.status != "confirmed":
            raise ApiError(404, "Подтверждённое распределение не найдено")
        row.status = "done"
    else:
        t = next((x for x in income_ops(s) if x.id == tx_id), None)
        if t is None:
            raise ApiError(404, "Поступление не найдено")
        if row is not None:
            raise ApiError(409, "По этому поступлению решение уже принято")
        items = _split(s, _rules(db, u), s.tenge(t))[0] if action == "confirm" else []
        db.add(IncomeAllocation(user_id=u.id, transaction_id=tx_id, items=items,
                                status="confirmed" if action == "confirm" else "skipped"))
    db.commit()
