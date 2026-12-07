"""Starting values of scenario parameters taken from the person's own data. The catalogue names the source of a value
(`default_from`), never the value: nothing here is an assumption about money, it is what the person already entered or
spent. The person can overwrite every value. Money is returned in the currency they chose; None = no data."""
from datetime import timedelta

from app.insights.snapshot import Snapshot
from app.services import accounts as acc_svc
from app.services import fx
from app.services import fx_position
from app.services import plan_money as pm
from app.stress import service as stress

# human reasons shown next to a filled value
REASONS = {
    "utilities_month": "коммунальные платежи из обязательных",
    "subscriptions_month": "подписки из обязательных платежей",
    "rent_income_month": "аренда из «Имущества»",
    "savings_available": "доступные деньги",
    "transport_month": "траты в категории «Транспорт» за 30 дней",
    "fx_pass_through": "доля по категориям ваших трат (оценка, не данные рынка)",
}


def _money(minor_kzt: float, rate: float) -> float | None:
    v = minor_kzt / 100 / (rate or 1.0)
    return round(v) if v >= 1 else None


def of(s: Snapshot, source: str, rate: float, account: dict | None = None) -> float | None:
    """The value for one source; `rate` is tenge per unit of the chosen currency, `account` the chosen account."""
    if source in ("utilities_month", "subscriptions_month"):
        kind = "utility" if source == "utilities_month" else "subscription"
        total = sum(pm.ob_minor(s.db, o, s.month) for o in s.obligations if o.confirmed and o.kind == kind and o.active_in(s.month))
        return _money(total, rate)
    if source == "rent_income_month":
        total = sum(a.monthly_income_minor or 0 for a in stress.assets_of(s) if a.kind == "property" and a.produces_income)
        return _money(total, rate)
    if source == "savings_available":
        if account is not None:
            return _money(account["availableKzt"] * 100, rate)
        return _money(s.savings_available_minor or 0, rate)
    if source == "transport_month":
        start = s.as_of - timedelta(days=30)
        total = 0.0
        for t in s.transactions:
            if t.category_id == "transport" and s.amount(t) < 0 and not s.is_own_transfer(t) and start <= s.day(t) <= s.as_of:
                total += -(fx.convert_on(s.db, s.amount(t), t.currency, "KZT", s.day(t)) or 0)
        return _money(total, rate)
    if source == "fx_pass_through":
        v = fx_position.pass_through(s) * 100
        return round(v, 1) if v > 0 else None
    return None


def accounts_of(s: Snapshot) -> list[dict]:
    """Accounts a scenario can be about: confirmed, typed, with a known balance; money in tenge and in the account's own currency."""
    out = []
    for a in s.usable_accounts:
        v = s.account_views[a.id]
        kzt = s.available_kzt_minor(a) / 100
        out.append({"id": str(a.id), "name": f"{a.bank} · {a.name}", "currency": a.currency, "kind": a.kind,
                    "available": v.availableBalance if v.availableBalance is not None else v.currentBalance,
                    "availableKzt": kzt, "saving": acc_svc.is_saving(a), "forGoals": a.for_goals})
    return out
