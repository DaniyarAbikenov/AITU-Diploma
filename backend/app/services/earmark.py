"""Money set aside for a named payment (an income-tax instalment, tuition) and lying on the user's own account.

The person puts it on a savings account or a deposit and says «this is for that payment» (`PlannedPayment.reserved_*`).
Such money is spoken for: it must not also count as the calm reserve (`Snapshot.reserve_days`) or the cushion in
months (stress/service.base_of), whose expenses already hold a twelfth of the payment. The forecast and the radar keep
the payment in full and the money on the account, so it is counted once there.

A payment with a sinking fund counts the set-aside money as saved for the month's pace (not when the fund is linked to
that very account). On a spendable account the money is protected from the daily limit and the payment is reduced by
it (`Snapshot.protected_minor`, `sts_one_off`), so the money is counted once. Not counted: a paid or cancelled payment
and an account that is not usable. The sum on one account never exceeds its available balance; payments are served by due date.
"""
from dataclasses import dataclass

from app.models import PlannedPayment


@dataclass(frozen=True)
class Earmark:
    planned_id: int
    name: str
    account_id: int
    amount_minor: int  # what really counts today: the typed part (or the whole left), capped by the balance


def compute(s) -> list[Earmark]:
    from app.services import sinking

    usable = {a.id: a for a in s.usable_accounts}
    room = {}
    out: list[Earmark] = []
    for p in sorted(s.planned, key=lambda x: (x.due_on, x.id)):
        a = usable.get(p.reserved_account_id) if p.reserved_account_id else None
        if a is None or p.direction != "expense":
            continue
        fund = sinking.fund_of(s.db, p)
        if fund is not None and fund.account_id == a.id:  # the fund already reads this account: not twice
            continue
        left = s.planned_left_minor(p)
        want = left if p.reserved_minor is None else min(left, p.reserved_minor)
        if want <= 0:
            continue
        free = room.setdefault(a.id, max(0, s.available_kzt_minor(a)))
        take = min(want, free)
        if take <= 0:
            continue
        room[a.id] = free - take
        out.append(Earmark(p.id, p.name, a.id, take))
    return out
