"""The net foreign-currency position of a person: what a move of the exchange rate does to them.

A rate rise makes everything held or earned in the currency worth more tenge, and everything owed or spent in it
costs more. So the position of a currency is, in tenge at the latest official rate:

  money held        spendable money on accounts in it (frozen money is counted apart: it is worth more too, but it
                    cannot pay anything until the freeze ends)
  income a month    confirmed sources paid in it (at the middle of their range) and expected ones with their probability
  payments a month  regular payments in it (loan payments are listed apart); the loan balance left is the debt
  net a month       income − payments

Everything else is tenge. Spending in tenge on imported goods follows the rate only by the share the person sets
(`pass_through`); by default the expert share by spending category is used (app/catalog.py, `fx_sensitivity`)."""
from collections import defaultdict
from dataclasses import dataclass, field

from app.engine import income_model
from app.insights.snapshot import Snapshot
from app.services import accounts as acc_svc
from app.services import fx
from app.services import plan_money as pm

LOAN_KINDS = ("credit", "installment")


@dataclass
class Row:
    currency: str
    rate: float | None
    cash: int = 0  # spendable (current, cash, savings and deposits that are not frozen), tenge minor
    liquid: int = 0  # the part of it on current and cash accounts: what the daily limit counts
    frozen: int = 0
    income: float = 0.0  # a month, tenge minor
    payments: int = 0  # a month, tenge minor
    loan_payments: int = 0
    debt_left: int = 0
    income_names: list[str] = field(default_factory=list)
    payment_names: list[str] = field(default_factory=list)

    @property
    def net_month(self) -> float:
        return self.income - self.payments


def compute(s: Snapshot, expected: list | None = None) -> dict[str, Row]:
    """Rows by currency, only for currencies the person actually has something in."""
    rows: dict[str, Row] = {}

    def row(cur: str) -> Row:
        if cur not in rows:
            rows[cur] = Row(cur, fx.factor(s.db, cur))
        return rows[cur]

    for a in s.usable_accounts:
        if a.currency == "KZT":
            continue
        v = s.account_views[a.id]
        if not acc_svc.for_goal(a, s.goal_account_ids):  # the money of a gap (Snapshot.gap_pool_minor)
            row(a.currency).cash += s.available_kzt_minor(a)
        if acc_svc.is_liquid(a, s.goal_account_ids):
            row(a.currency).liquid += s.available_kzt_minor(a)
        frozen = (v.frozenKzt or 0) if v.frozenKzt is not None else 0
        if frozen:
            row(a.currency).frozen += round(frozen * 100)
    for i in s.confirmed_incomes:
        if i.currency != "KZT":
            r = row(i.currency)
            lo, hi = pm.inc_low(s.db, i, s.month), pm.inc_high(s.db, i, s.month)
            r.income += (lo + hi) / 2
            r.income_names.append(i.name)
    for p in expected or []:
        if p.status != income_model.CONFIRMED and p.monthly and p.currency != "KZT":
            row(p.currency).income += p.expected * 100
    for o in s.obligations:
        if not o.confirmed or not o.active_in(s.month) or o.currency == "KZT":
            continue
        r = row(o.currency)
        pay = s.obligation_month_minor(o, s.month)
        r.payments += pay
        r.payment_names.append(o.name)
        if o.kind in LOAN_KINDS:
            r.loan_payments += pay
            r.debt_left += pm.debt_left_minor(s.db, o) or 0
    return rows


def pass_through(s: Snapshot) -> float:
    """The share of everyday spending in tenge whose prices follow the exchange rate: the expert estimate by category
    (`fx_sensitivity`), weighted by what the person spent over the history window. 0 without spending."""
    from app.catalog import FIXED_CATEGORIES
    from app.services import categories

    weights = {c.id: c.fx_sensitivity for c in categories.rows(s.db, s.user.id)}
    total = follow = 0.0
    for t in s.transactions:
        if t.currency != "KZT" or s.amount(t) >= 0 or s.is_own_transfer(t) or t.category_id in FIXED_CATEGORIES \
                or t.category_id == "savings":
            continue
        v = -s.amount(t)
        total += v
        follow += v * weights.get(t.category_id, 0.0)
    return follow / total if total > 0 else 0.0


def exposure(rows: dict[str, Row]) -> dict:
    """In tenge minor: what a +1% move of every foreign currency does to a month and to the money in hand."""
    held = sum(r.cash for r in rows.values())
    net = sum(r.net_month for r in rows.values())
    return {"heldMinor": held, "frozenMinor": sum(r.frozen for r in rows.values()), "netMonthMinor": round(net),
            "debtLeftMinor": sum(r.debt_left for r in rows.values())}


def public(s: Snapshot, expected: list | None = None) -> dict:
    """The answer of GET /fx-position: per currency and in total, always in tenge."""
    rows = compute(s, expected)
    cur = []
    for r in sorted(rows.values(), key=lambda x: x.currency):
        cur.append({"currency": r.currency, "rate": r.rate, "cash": round(r.cash) / 100, "frozen": round(r.frozen) / 100,
                    "incomeMonth": round(r.income) / 100, "paymentsMonth": r.payments / 100, "loanPaymentsMonth": r.loan_payments / 100,
                    "debtLeft": r.debt_left / 100, "netMonth": round(r.net_month) / 100, "incomeFrom": r.income_names,
                    "paymentsFor": r.payment_names, "rateMissing": r.rate is None})
    e = exposure(rows)
    return {"asOf": s.as_of.isoformat(), "currencies": cur,
            "total": {"held": e["heldMinor"] / 100, "frozen": e["frozenMinor"] / 100, "netMonth": e["netMonthMinor"] / 100,
                      "debtLeft": e["debtLeftMinor"] / 100},
            "note": "Сумма в тенге по последнему официальному курсу. Рост курса выгоден, если валюты на счетах и в доходе "
                    "больше, чем платежей в валюте; замороженные деньги дорожают тоже, но потратить их до конца срока нельзя."}
