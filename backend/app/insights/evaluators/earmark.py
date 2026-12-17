"""Money on a savings account or a deposit that is not tied to the payment it is meant for (K211 / A011).

The person may already have put aside the money for an upcoming mandatory payment (an income-tax instalment, tuition)
without telling the app. Then the same money counts as the calm reserve and as the payment's source. The card names the
payment and the account and offers one action: say on the payment where the money lies (services/earmark.py)."""
from datetime import timedelta

from app.insights.signals import Signal, money, not_ready, signal, tenge
from app.insights.snapshot import Snapshot
from app.services import accounts as acc_svc

AHEAD_DAYS = 200  # payments due within this many days are looked at


@signal("A011")
def a011(s: Snapshot) -> Signal:
    """A mandatory expense of the plan, due within AHEAD_DAYS, not paid, with no fund and no set-aside money, and a
    savings account or deposit (not a goal's, not frozen) whose free money, after what is already set aside on it,
    covers the payment. Triggered by the first such pair, the nearest payment first."""
    savings = [a for a in s.usable_accounts if acc_svc.is_saving(a) and not acc_svc.for_goal(a, s.goal_account_ids)]
    if not savings:
        return not_ready("A011", "нет накопительных счетов и депозитов без цели")
    funded = {f.planned_id for f in s.sinking_funds}
    items = [p for p in s.planned if p.direction == "expense" and p.mandatory and p.reserved_account_id is None
             and p.id not in funded and s.as_of <= p.due_on <= s.as_of + timedelta(days=AHEAD_DAYS)]
    if not items:
        return not_ready("A011", "нет обязательных платежей без отложенных денег")
    free = {a.id: max(0, s.available_kzt_minor(a) - s.earmarked_on([a])) for a in savings}
    for p in sorted(items, key=lambda x: (x.due_on, x.id)):
        left = s.planned_left_minor(p)
        if left <= 0:
            continue
        for a in sorted(savings, key=lambda x: -free[x.id]):
            if free[a.id] >= left:
                text = (f"Счёт «{a.name}» не привязан к платежу «{p.name}» ({tenge(left)} до {p.due_on.strftime('%d.%m.%Y')}). "
                        f"Если деньги на него уже отложены, укажите это в платеже: они не будут считаться запасом спокойствия.")
                return Signal("A011", ready=True, triggered=True, evidence_valid=True,
                              values={"amount": money(left), "account": f"account:{a.id}"},
                              evidence_ids=[f"planned:{p.id}", f"account:{a.id}"], summary=text,
                              entity=f"planned:{p.id}", period=s.month, root_cause="earmark_missing",
                              impact_minor=left, effort=0.1, urgency=0.4)
    return Signal("A011", ready=True, triggered=False, evidence_valid=True, period=s.month,
                  root_cause="earmark_missing")
