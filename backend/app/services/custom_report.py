"""«Свой отчёт»: spending, income or the number of operations over a period, grouped by category, recipient or account and
split by month or week. It reads the same operations and the same rules as the month totals (Snapshot.spent, the owner of
«what an operation adds to spending»; analytics.is_received_income for earned income), so a sum here equals the one
on the operations screen for the same days. Own transfers between accounts never count. Nothing is stored.

Rows beyond MAX_ROWS are folded into one «Остальное» row, largest first. Amounts are tenge, whole."""
from collections import defaultdict
from datetime import date, timedelta
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.money import to_major
from app.insights.snapshot import Snapshot
from app.models import Account, User
from app.services import analytics, categories, merchant_hints

MAX_DAYS = 366
MAX_ROWS = 12
Measure = Literal["expense", "income", "count"]
Group = Literal["category", "merchant", "account"]
Split = Literal["month", "week"]


def _bucket(d: date, split: str) -> tuple[str, str]:
    """(sort key, label) of the month or the week (Monday) the day falls in."""
    if split == "month":
        return d.strftime("%Y-%m"), d.strftime("%Y-%m")
    monday = d - timedelta(days=d.weekday())
    return monday.isoformat(), monday.isoformat()


def _all_buckets(start: date, end: date, split: str) -> list[str]:
    out, d = [], start
    while d <= end:
        key = _bucket(d, split)[0]
        if key not in out:
            out.append(key)
        d += timedelta(days=1)
    return out


def build(db: Session, user: User, start: date, end: date, measure: Measure, group: Group, split: Split,
          account_id: int | None = None, min_amount: float | None = None, without_needs: bool = False) -> dict:
    if end < start:
        raise ApiError(422, "Конец периода раньше начала.")
    if (end - start).days + 1 > MAX_DAYS:
        raise ApiError(422, f"Период не длиннее {MAX_DAYS} дней.")
    s = Snapshot(db, user)
    names = categories.names(db, user.id)
    needs = categories.essential_ids(db, user.id) if without_needs else set()
    accounts = {a.id: a.name for a in db.scalars(select(Account).where(Account.user_id == user.id))}
    floor = int(round(min_amount * 100)) if min_amount else 0
    cells: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    labels: dict[str, str] = {}
    for t in s.transactions:
        d = s.day(t)
        if t.voided or not start <= d <= end or s.is_own_transfer(t):
            continue
        if account_id is not None and t.account_id != account_id:
            continue
        if t.category_id in needs:
            continue
        if measure == "income":
            if not analytics.is_received_income(t.user_kind, t.category_id, s.amount(t)):
                continue
            v = s.tenge(t) or 0
        else:
            v = s.spent(t) or 0
            if v <= 0:
                continue
        if v < floor:
            continue
        if group == "category":
            k, name = t.category_id, names.get(t.category_id, t.category_id)
        elif group == "account":
            k = str(t.account_id)
            name = accounts.get(t.account_id, "Без счёта")
        else:
            hint = merchant_hints.key(t.merchant)
            k = hint or f"?{t.merchant.strip().lower()}"
            name = t.merchant.strip() or "Без названия"
        labels.setdefault(k, name)
        cells[k][_bucket(d, split)[0]] += 1 if measure == "count" else v
    buckets = _all_buckets(start, end, split)

    def out(v: int) -> float:
        return float(v) if measure == "count" else to_major(v)

    ranked = sorted(cells.items(), key=lambda kv: -sum(kv[1].values()))
    rows = [{"key": k, "name": labels[k], "values": [out(c.get(b, 0)) for b in buckets], "total": out(sum(c.values()))}
            for k, c in ranked[:MAX_ROWS]]
    rest = ranked[MAX_ROWS:]
    if rest:
        folded = [sum(c.get(b, 0) for _, c in rest) for b in buckets]
        rows.append({"key": "_rest", "name": "Остальное", "values": [out(v) for v in folded], "total": out(sum(folded))})
    totals = [sum(r["values"][i] for r in rows) for i in range(len(buckets))]
    return {"from": start.isoformat(), "to": end.isoformat(), "measure": measure, "group": group, "split": split,
            "buckets": buckets, "rows": rows, "totals": totals, "total": sum(totals), "asOf": s.as_of.isoformat()}
