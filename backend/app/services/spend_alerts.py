"""Two kinds of notice about spending, both read from data the app already has and stored nowhere:

- limits (`budget`): the monthly limit the person set on a category, a place or a group in «С чего начать экономить»
  (`SpendTarget`). It is named once when the month's spending reaches NEAR_SHARE of it and once more when it passes it.
  The spent figure is the one that screen shows (services/savings_start), so the two never disagree.
- an unusual expense (`unusual`): an operation of the last RECENT_DAYS days that is larger than every expense of its
  category in the 90 days before it and at least FACTOR times their median, and not smaller than MIN_MINOR. Needs
  MIN_HISTORY earlier expenses of the category. An operation the person marked as a one-off (`Transaction.unplanned`)
  is expected by their word and is not named. Structural categories (income, transfers, credit, housing, other) are
  not compared: their sums are not a habit.

Nothing here moves money or changes a number of the daily limit."""
from collections import Counter
from datetime import timedelta
from statistics import median

from app.core.money import to_major
from app.domain.categorization import STRUCTURAL
from app.insights.snapshot import Snapshot
from app.services import categories, savings_start

NEAR_SHARE = 0.8
RECENT_DAYS = 3
HISTORY_DAYS = 90
MIN_HISTORY = 6
FACTOR = 3
STRONG_FACTOR = 10
MIN_MINOR = 1_000_000  # 10 000 ₸


def budgets(s: Snapshot) -> list[dict]:
    """Limits at or over NEAR_SHARE of the month: {kind, ref, name, limit, spent, over, month} in major units."""
    db, user = s.db, s.user
    targets = savings_start._targets(db, user.id)
    if not targets:
        return []
    aliases = savings_start._aliases(db, user.id)
    month_ops = savings_start._ops(s, s.as_of.replace(day=1), s.as_of)
    places = savings_start._collect(month_ops, aliases)
    by_cat = Counter()
    for t, _, v in month_ops:
        by_cat[t.category_id] += v
    groups = {str(g.id): g for g in savings_start._groups(db, user.id)}
    names = categories.names(db, user.id)
    month = s.as_of.strftime("%Y-%m")
    out = []
    for t in targets:
        if t.limit_minor <= 0:
            continue
        if t.kind == "category":
            spent, name = by_cat.get(t.ref, 0), names.get(t.ref, t.ref)
        elif t.kind == "place":
            p = places.get(t.ref)
            spent = p["total"] if p else 0
            name = (p["label"] or p["names"].most_common(1)[0][0]) if p else t.ref
        else:
            g = groups.get(t.ref)
            if g is None:
                continue
            spent = sum(p["total"] for k, p in places.items() if set(p["keys"]) & set(g.keys))
            name = g.label
        if spent < t.limit_minor * NEAR_SHARE:
            continue
        out.append({"kind": t.kind, "ref": t.ref, "name": name, "limit": to_major(t.limit_minor),
                    "spent": to_major(spent), "over": spent > t.limit_minor, "month": month})
    return out


def unusual(s: Snapshot) -> list[dict]:
    """Recent expenses far above the person's habit in their category, largest first."""
    recent_from = s.as_of - timedelta(days=RECENT_DAYS - 1)
    rows = []  # (transaction, day, spent in tenge minor)
    for t in s.transactions:
        if t.voided or t.unplanned or s.is_own_transfer(t) or t.category_id in STRUCTURAL:
            continue
        v = s.spent(t)
        if v is None or v <= 0:
            continue
        rows.append((t, s.day(t), v))
    names = categories.names(s.db, s.user.id)
    out = []
    for t, d, v in rows:
        if not recent_from <= d <= s.as_of or v < MIN_MINOR:
            continue
        past = [x for u, e, x in rows
                if u.category_id == t.category_id and u.id != t.id and d - timedelta(days=HISTORY_DAYS) <= e < d]
        if len(past) < MIN_HISTORY:
            continue
        typical = median(past)
        if v <= max(past) or v < FACTOR * typical:
            continue
        out.append({"id": t.id, "merchant": t.merchant.strip(), "category": names.get(t.category_id, t.category_id),
                    "amount": to_major(v), "typical": to_major(int(typical)), "day": d.isoformat(),
                    "strong": v >= STRONG_FACTOR * typical})
    return sorted(out, key=lambda x: -x["amount"])
