"""«Могу ли я потратить»: one purchase today against the daily limit, answered by the limit's own arithmetic.

The purchase is a payment of today in `safe_to_spend.compute`, on the same inputs as the limit (`Snapshot._sts`), so the
answer can never disagree with the number on the overview. No second model, no model of language: the verdict is a rule.

  yes  the money still lasts to the next payout and the mode does not get worse (a shortage is not larger, the mode is the same)
  no   the purchase makes a shortage, makes it larger, or moves the mode from normal to needs or survival

`max_today` is the most that can be spent today without a shortage: the lowest balance of the horizon less nothing but
this day's spending, in whole tenge (0 when there is already a shortage)."""
from datetime import timedelta

from app.core.money import to_major
from app.domain import safe_to_spend as sts_svc
from app.insights.snapshot import Snapshot

MODE_RANK = {"normal": 0, "needs": 1, "survival": 2}


def _max_today(st: sts_svc.SafeToSpend) -> int:
    if st.deficit_minor:
        return 0
    low, f = None, st.balance_minor
    for net in st.net:
        f -= net
        low = f if low is None else min(low, f)
    return max(0, low or 0) // 100 * 100


def check(s: Snapshot, amount_minor: int) -> dict | None:
    """None when the limit is not counted (no current account with a known balance)."""
    before = s.sts
    if before is None:
        return None
    spend = sts_svc.Payment(s.as_of, amount_minor, "Трата", "chk_spend")
    after = s._sts(extra=[spend])
    worse = (after.deficit_minor > before.deficit_minor) or MODE_RANK[after.mode] > MODE_RANK[before.mode]
    return {
        "asOf": s.as_of.isoformat(), "amount": to_major(amount_minor), "verdict": "no" if worse else "yes",
        "mode": before.mode, "modeAfter": after.mode,
        "limitBefore": to_major(before.limit_daily_minor), "limitAfter": to_major(after.limit_daily_minor),
        "deficitBefore": to_major(before.deficit_minor), "deficitAfter": to_major(after.deficit_minor),
        "deficitDate": after.first_deficit_day.isoformat() if after.first_deficit_day else None,
        "until": before.until.isoformat(), "days": before.days,
        "maxToday": to_major(_max_today(before)),
    }
