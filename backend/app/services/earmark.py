"""Money set aside for a named payment (an income-tax instalment, tuition) and lying on the user's own account.

The person puts it on a savings account or a deposit and says «this is for that payment» (`PlannedPayment.reserved_*`).
Such money is spoken for: it must not also count as the calm reserve (`Snapshot.reserve_days`) or the cushion in
months (stress/service.base_of), whose expenses already hold a twelfth of the payment. What it does elsewhere stays as
it was: the payment is in the calendar of the forecast and of the limit in full, so the money of the account and the
payment cancel out once.

Not counted: a payment that has a sinking fund (the fund owns its money, services/sinking.py), a paid or cancelled
one, an account that is not usable, and a goal account (it is already out of the gap pool). The sum on one account
never exceeds its available balance; payments are served by due date.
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
    usable = {a.id: a for a in s.usable_accounts}
    funded = {f.planned_id for f in s.sinking_funds}
    room = {}
    out: list[Earmark] = []
    for p in sorted(s.planned, key=lambda x: (x.due_on, x.id)):
        a = usable.get(p.reserved_account_id) if p.reserved_account_id else None
        if a is None or p.direction != "expense" or p.id in funded:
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
