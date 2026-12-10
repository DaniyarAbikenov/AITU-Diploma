"""The stress module on a user's data: cushion in months, one-button scenarios, debt payoff plans, asset liquidity.

Everything is read from the same Snapshot the overview uses (cash from the same accounts, expenses from `essential`), so
the numbers agree with the screens and with the «Откуда это число» cards. Amounts out are in tenge (major units).
"""
import random
from dataclasses import dataclass, field
from datetime import date
from fractions import Fraction

from sqlalchemy import select

from app.core.money import to_major
from app.engine.income_model import CONFIRMED, Payout
from app.insights.snapshot import Snapshot
from app.models import Asset
from app.services import basis as basis_svc
from app.services import expected_income, fx_position
from app.services import plan_money as pm
from app.services import safe_to_spend as sts_svc
from app.services.ledger import add_months, month_key
from app.stress import config, debts, engine

MODEL = "stress-1"
LOAN_KINDS = ("credit", "installment")


def major(minor: float | None):
    return None if minor is None else to_major(round(minor))


# ---- inputs

def assets_of(s: Snapshot) -> list[Asset]:
    return list(s.db.scalars(select(Asset).where(Asset.user_id == s.user.id).order_by(Asset.id)))


def enc_minor(a: Asset) -> int:
    """What is still owed against the asset: the lien the user entered, 0 when it is not pledged."""
    return a.debt_minor if a.encumbered and a.debt_minor else 0


def liquidity_of(cfg: dict, kind: str) -> dict:
    return cfg["liquidity"].get(kind) or cfg["liquidity"]["other"]


def _mid(a: float, b: float) -> float:
    return (a + b) / 2


def sale_item(cfg: dict, a: Asset, rng: random.Random | None = None) -> engine.SaleItem:
    """An asset on its way to cash: the middle of the reference ranges, or a random point of them."""
    lq = liquidity_of(cfg, a.kind)
    pick = (lambda lo, hi: _mid(lo, hi)) if rng is None else rng.uniform
    return engine.SaleItem(a.id, a.kind, a.value_minor, enc_minor(a),
                           pick(lq["discountPctMin"], lq["discountPctMax"]), lq["commissionPct"],
                           pick(lq["daysToSellMin"], lq["daysToSellMax"]))


@dataclass
class Base:
    s: Snapshot
    cfg: dict
    cash_minor: int | None
    expense_minor: int | None
    debt_minor: int
    income_low: int | None
    income_high: int | None
    assets: list[Asset]
    missing: list[str]
    expected: list[Payout] = field(default_factory=list)  # income that is not confirmed, counted with a discount
    fx_rows: dict = field(default_factory=dict)  # the net foreign-currency position (services/fx_position.py)
    expense_delta: dict[int, int] = field(default_factory=dict)  # payments that start or end inside the horizon, by month
    debt_delta: dict[int, int] = field(default_factory=dict)

    def month_of(self, d: date) -> int:
        return (d.year - self.s.as_of.year) * 12 + d.month - self.s.as_of.month + 1

    def mean_income_minor(self) -> float:
        """The monthly income the plan counts on without a draw: confirmed in the middle of its range, the rest by probability."""
        inc = 0.0
        if self.income_low is not None:
            inc = _mid(self.income_low, self.income_high if self.income_high is not None else self.income_low)
        return inc + sum(p.expected * 100 for p in self.expected if p.monthly)

    def plan(self, rng: random.Random | None = None, income: bool = True, assets: bool = True) -> engine.Plan:
        """Confirmed income in full (within its range), expected income by probability: with no generator its expected
        value, with one a draw in which the source exists or not (see engine/income_model.py)."""
        inc, by_month = 0, {}
        if income and self.income_low is not None:
            hi = self.income_high if self.income_high is not None else self.income_low
            inc = round(_mid(self.income_low, hi)) if rng is None else round(rng.uniform(self.income_low, hi))
        for p in self.expected if income else ():
            lo, hi = p.lo * 100, p.hi * 100
            got = p.prob * _mid(lo, hi) if rng is None else rng.uniform(lo, hi) if rng.random() < p.prob else 0.0
            if p.monthly:
                inc += round(got)
            elif (m := self.month_of(p.on)) >= 1:
                by_month[m] = by_month.get(m, 0) + round(got)
        mean = self.mean_income_minor()
        shares = {c: min(1.0, r.income / mean) for c, r in self.fx_rows.items() if r.income > 0 and mean > 0} if income else {}
        return engine.Plan(self.cash_minor or 0, inc, self.expense_minor or 0, self.debt_minor,
                           [sale_item(self.cfg, a, rng) for a in self.assets] if assets else [], by_month,
                           dict(self.expense_delta), dict(self.debt_delta), shares,
                           {c: r.payments for c, r in self.fx_rows.items() if r.payments},
                           {c: r.loan_payments for c, r in self.fx_rows.items() if r.loan_payments},
                           {c: r.cash for c, r in self.fx_rows.items() if r.cash}, self.s.living_minor or 0)


def expected_of(s: Snapshot) -> list[Payout]:
    """Income that is not confirmed, as the stress module counts it."""
    cfg = config.load(s.db)
    return [p for p in expected_income.load(s.db, s.user, s.as_of, cfg["model"]["horizonMonths"] * 31) if p.status != CONFIRMED]


def base_of(s: Snapshot) -> Base:
    cfg = config.load(s.db)
    # the money of a gap, the same as the forecast and the index (Snapshot.gap_pool_minor, SoT-011): accounts for
    # goals are out, their money is already set aside
    cash = s.gap_pool_minor[0] if s.gap_pool_accounts else None
    inc = basis_svc.income(s)
    debt = sum(s.obligation_month_minor(o, s.month) for o in s.obligations
               if o.confirmed and o.kind in LOAN_KINDS and o.active_in(s.month))
    exp = s.essential_minor
    missing = [m for m, bad in (("cash", cash is None), ("expenses", exp is None or exp <= 0)) if bad]
    expected = [p for p in expected_income.load(s.db, s.user, s.as_of, cfg["model"]["horizonMonths"] * 31)
                if p.status != CONFIRMED]
    b = Base(s, cfg, cash, exp, debt, inc["lowMinor"], inc["highMinor"], assets_of(s), missing, expected)
    b.fx_rows = fx_position.compute(s, expected)
    b.expense_delta, b.debt_delta = _payment_changes(s, cfg["model"]["horizonMonths"], debt)
    return b


def _payments_total(s: Snapshot, month: str) -> int:
    """Dated payments of a month (regular ones and a twelfth of the yearly ones): the part of expenses that starts and
    ends on dates. Everyday needs do not change from month to month."""
    return sum(x["amountMinor"] for x in basis_svc.essential(s, month).items if x["type"] in ("payment", "planned"))


def _loans_total(s: Snapshot, month: str) -> int:
    return sum(s.obligation_month_minor(o, month) for o in s.obligations if o.confirmed and o.kind in LOAN_KINDS and o.active_in(month))


def _payment_changes(s: Snapshot, months: int, debt_now: int) -> tuple[dict[int, int], dict[int, int]]:
    """How payments differ from this month's in each month of the horizon: a loan that ends, a rent that starts."""
    first = s.as_of.replace(day=1)
    base_pay = _payments_total(s, s.month)
    exp, debt = {}, {}
    for m in range(2, months + 1):
        key = month_key(add_months(first, m - 1))
        if (d := _payments_total(s, key) - base_pay):
            exp[m] = d
        if (d := _loans_total(s, key) - debt_now):
            debt[m] = d
    return exp, debt


def asset_row(cfg: dict, a: Asset, as_of: date) -> dict:
    lq = liquidity_of(cfg, a.kind)
    lo = engine.SaleItem(a.id, a.kind, a.value_minor, enc_minor(a), lq["discountPctMax"], lq["commissionPct"], lq["daysToSellMax"])
    hi = engine.SaleItem(a.id, a.kind, a.value_minor, enc_minor(a), lq["discountPctMin"], lq["commissionPct"], lq["daysToSellMin"])
    mid = sale_item(cfg, a)
    months_old = (as_of.year - a.valued_on.year) * 12 + as_of.month - a.valued_on.month
    return {
        "id": str(a.id), "kind": a.kind, "typeLabel": lq["label"], "name": a.name, "value": major(a.value_minor),
        "valuedOn": a.valued_on.isoformat(), "income": major(a.monthly_income_minor if a.produces_income else None),
        "encumbrance": major(enc_minor(a)),
        "stale": months_old >= cfg["model"]["staleValuationMonths"],
        "daysMin": lq["daysToSellMin"], "daysMax": lq["daysToSellMax"],
        "discountPctMin": lq["discountPctMin"], "discountPctMax": lq["discountPctMax"], "commissionPct": lq["commissionPct"],
        "priceLow": major(a.value_minor * (1 - lq["discountPctMax"] / 100)),
        "priceHigh": major(a.value_minor * (1 - lq["discountPctMin"] / 100)),
        "netLow": major(lo.net_minor()), "netHigh": major(hi.net_minor()), "net": major(mid.net_minor()),
        "arrivalMonth": mid.arrival_month,
    }


# ---- cushion

def cushion(s: Snapshot) -> dict:
    b = base_of(s)
    cap, target = b.cfg["model"]["cushionCapMonths"], b.cfg["model"]["targetMonths"]
    out = {"asOf": s.as_of.isoformat(), "missing": b.missing, "source": b.cfg["source"], "status": b.cfg["status"],
           "targetMonths": target, "capMonths": cap, "assets": [asset_row(b.cfg, a, s.as_of) for a in b.assets],
           "cash": major(b.cash_minor), "expenses": major(b.expense_minor), "monthsCash": None, "monthsWithAssets": None,
           "margin": None, "level": None, "cashOutMonth": None}
    if b.missing:
        return out
    mc = cushion_of(b, cap)
    mw = cushion_of(b, cap, assets=True)
    out.update(monthsCash=round(mc, 1), monthsWithAssets=round(mw, 1), margin=round(mw - target, 1),
               level="ok" if mw >= target else "warn" if mw >= target / 2 else "risk")
    return out


def cushion_of(b: Base, cap: int, assets: bool = False, effects: list | None = None, expense_minor: int | None = None,
               items: list | None = None) -> float:
    """Months the person lives with no income at all: payments that start or end on their dates, loan payments and
    foreign-currency payments are the same as in the scenarios. `items` replaces the assets that are sold."""
    plan = b.plan(income=False, assets=assets)
    if items is not None:
        plan.assets = items
    if expense_minor is not None:
        plan.expense_minor = expense_minor
    r = engine.run(plan, effects or [], cap)
    return float(cap) if r.gap_month is None else r.gap_month


# ---- scenarios

def describe(e: dict) -> str:
    lo, hi = float(e["amount_min"]), float(e["amount_max"])

    def rng(f, unit=""):
        return f"{f(lo)}{unit}" if lo == hi else f"{f(lo)}–{f(hi)}{unit}"

    pct = lambda v: f"{round(abs(v) * 100)}"  # noqa: E731
    kzt = lambda v: f"{round(v):,}".replace(",", " ")  # noqa: E731
    when = "разово" if e.get("period") == "once" else f"{e.get('duration_months')} мес." if e.get("duration_months") else "на весь срок"
    delay = f", через {e['start_delay_months']} мес." if e.get("start_delay_months") else ""
    ch = e["change"]
    if ch == "add":
        amount = rng(kzt, " ₸") + ("" if e.get("period") == "once" else " в месяц")
    elif ch == "remove":
        amount = "−" + rng(pct, "%") + (" имущества" if e["target"] == "asset" else "")
    else:
        sign = "+" if lo >= 0 else "−"
        amount = sign + rng(pct, "%")
    label = e.get("label") or {"income": "Доход", "expense": "Расходы", "asset": "Имущество", "debt": "Долги", "fx": "Курс"}[e["target"]]
    return f"{label}: {amount}, {when}{delay}"


def _mid_effects(effects: list[dict]) -> list[engine.Effect]:
    return engine.draw(effects, None)


def _limit_under(b: Base, effects: list[engine.Effect]) -> int | None:
    """Daily limit by the same rules as the overview, with what the scenario changes in its first month."""
    s = b.s
    if s.sts is None:
        return None
    plan = b.plan()
    inc0, exp0, _ = engine.month_flows(plan, [], 1)
    inc1, exp1, one = engine.month_flows(plan, effects, 1)
    lose_income = inc0 > 0 and inc1 <= inc0 * 0.001
    f = engine.rate_factors(effects, 1)
    reval = sum(r.liquid * (f.get(c, 1.0) - 1) for c, r in b.fx_rows.items())  # foreign money on current accounts
    extra_per_day = Fraction(round(exp1 - exp0), 30)

    def needs(day: date) -> Fraction:
        return (s.need_on(day) if s.needs else Fraction(0)) + extra_per_day

    income_days = [] if lose_income else [i.day_of_month for i in s.confirmed_incomes]
    free = (s.liquid_minor or 0) - s.protected_minor - round(one) + round(reval)
    return sts_svc.compute(s.as_of, free, income_days, s.sts_monthly(), s.sts_one_off(), needs).safe_daily_minor


def scenarios_public(db) -> dict:
    cfg = config.load(db)
    return {"source": cfg["source"], "status": cfg["status"], "note": cfg["note"], "version": cfg["version"],
            "defaultsUsed": cfg["defaultsUsed"], "skipped": cfg["skipped"],
            "scenarios": [{"id": sc["id"], "title": sc["title"], "description": sc["description"],
                           "needsVerification": sc.get("needsVerification", ""), "effects": [describe(e) for e in sc["effects"]]}
                          for sc in cfg["scenarios"]]}


def with_pass_through(b: Base, effects: list[dict]) -> list[dict]:
    """An `fx` effect that does not say how much of everyday spending follows the rate takes the person's own share by
    spending category (the expert estimate per category, weighted by what they spend)."""
    share = None
    out = []
    for e in effects:
        if e["target"] == "fx" and "pass_through" not in e:
            share = fx_position.pass_through(b.s) if share is None else share
            e = {**e, "pass_through": share}
        out.append(e)
    return out


def run_scenario(s: Snapshot, sc: dict) -> dict:
    b = base_of(s)
    m = b.cfg["model"]
    out = {"id": sc["id"], "title": sc["title"], "description": sc["description"], "asOf": s.as_of.isoformat(),
           "source": b.cfg["source"], "status": b.cfg["status"], "version": b.cfg["version"], "modelVersion": MODEL,
           "needsVerification": sc.get("needsVerification", ""),
           "effects": [describe(e) for e in sc["effects"]], "missing": b.missing, "horizonMonths": m["horizonMonths"],
           "draws": m["draws"], "notes": [], "incomeBasis": income_basis(b)}
    if b.missing:
        return out
    sc = {**sc, "effects": with_pass_through(b, sc["effects"])}
    out["effects"] = [describe(e) for e in sc["effects"]]
    mid = _mid_effects(sc["effects"])
    cap = m["cushionCapMonths"]
    # months without any income: shocks to income do not move it, one-off items, extra payments and asset hits do
    seed = gap_seed(s)
    base_gap = base_gap_of(b)
    fx_gap = engine.gap_stats(lambda r: b.plan(r), sc["effects"], m["horizonMonths"], m["draws"], seed)
    out["cushionMonths"] = {"base": round(_cushion_with(b, [], cap), 1), "stress": round(_cushion_with(b, mid, cap), 1)}
    out["runwayMonths"] = {"base": None if base_gap["medianMonth"] is None else round(base_gap["medianMonth"], 1),
                           "stress": None if fx_gap["medianMonth"] is None else round(fx_gap["medianMonth"], 1)}
    out["gapProbability"] = {"base": round(base_gap["probability"], 2), "stress": round(fx_gap["probability"], 2)}
    lb, ls = _limit_under(b, []), _limit_under(b, mid)
    out["limit"] = {"base": major(lb), "stress": major(ls)}
    out["level"] = ("risk" if fx_gap["probability"] >= 0.5 else "warn" if fx_gap["probability"] >= 0.1 else "ok")
    notes = out["notes"]
    if b.income_low is None and not b.expected:
        notes.append("Дохода нет ни подтверждённого, ни ожидаемого: считаем, что его нет и в обычном месяце, поэтому потеря дохода ничего не меняет.")
    elif b.income_low is None:
        notes.append("Подтверждённого дохода нет: считаем только ожидаемый, с поправкой на вероятность. Подтвердите выплату в «План», и расчёт станет точнее.")
    if any(e["target"] == "asset" for e in sc["effects"]) and not b.assets:
        notes.append("Имущество не добавлено: удар по его стоимости не учтён.")
    if b.expected:
        notes.append(f"Неподтверждённый и плановый доход учтён с дисконтом (по вероятности, в среднем {major(income_basis(b)['expectedMonthly'] * 100)} ₸ в месяц): "
                     "подтвердите выплаты в «План», и они войдут в полном размере.")
    notes.append("Вероятность — доля случайных розыгрышей (разброс дохода, сумм сценария, сроков и скидок при продаже), "
                 f"в которых деньги на счетах кончаются за {m['horizonMonths']} мес.; это не прогноз событий.")
    return out


def gap_seed(s: Snapshot) -> int:
    """One seed for every scenario of a user: the «base» column is then the same number everywhere and in its card."""
    return engine.seed_for(s.user.id, "stress")


def base_gap_of(b: Base) -> dict:
    """Gap statistics of the plain plan (no scenario effects): the «base» column and its «Откуда это число» card."""
    m = b.cfg["model"]
    return engine.gap_stats(lambda r: b.plan(r), [], m["horizonMonths"], m["draws"], gap_seed(b.s))


def income_basis(b: Base) -> dict:
    """What income the probability counts on: confirmed in full, the rest discounted (engine/income_model.py)."""
    exp = [{"name": p.name, "status": p.status, "probability": p.prob, "low": round(p.lo), "high": round(p.hi),
            "expectedValue": round(p.expected), "monthly": p.monthly, "date": p.on.isoformat() if p.on else None}
           for p in b.expected]
    return {"confirmedLow": major(b.income_low), "confirmedHigh": major(b.income_high), "expected": exp,
            "expectedMonthly": round(sum(p.expected for p in b.expected if p.monthly))}


def _cushion_with(b: Base, effects: list[engine.Effect], cap: int) -> float:
    return cushion_of(b, cap, assets=True, effects=effects)


# ---- debts

def debt_list(s: Snapshot) -> tuple[list[debts.Debt], list[dict]]:
    items, skipped = [], []
    for o in s.obligations:
        if not o.confirmed or o.kind not in LOAN_KINDS or not o.active_in(s.month):
            continue
        pay = s.obligation_month_minor(o, s.month)
        if o.debt_left_minor is not None:
            items.append(debts.Debt(str(o.id), o.name, pm.debt_left_minor(s.db, o), pay, o.interest_rate))
        elif o.ends_at:
            y, mo = (int(x) for x in o.ends_at.split("-"))
            left = (y - s.as_of.year) * 12 + mo - s.as_of.month + 1
            items.append(debts.Debt(str(o.id), o.name, pay * max(left, 0), pay, o.interest_rate, estimated=True))
        else:
            skipped.append({"id": str(o.id), "name": o.name, "reason": "нет остатка долга и месяца окончания"})
    return items, skipped


def _month_of(s: Snapshot, months: int | None) -> str | None:
    return None if months is None else month_key(add_months(s.as_of.replace(day=1), months))


def debt_plan(s: Snapshot, extra_minor: int = 0) -> dict:
    b = base_of(s)
    items, skipped = debt_list(s)
    names = {d.id: d for d in items}
    out = {"asOf": s.as_of.isoformat(), "modelVersion": MODEL, "extra": major(extra_minor), "skipped": skipped,
           "debts": [{"id": d.id, "name": d.name, "balance": major(d.balance_minor), "payment": major(d.payment_minor),
                      "rate": d.rate_pct, "rateKnown": d.rate_pct is not None, "estimated": d.estimated} for d in items],
           "plans": {}, "notes": []}
    if not items:
        return out
    cap = b.cfg["model"]["cushionCapMonths"]
    base_c = None if b.missing else cushion_of(b, cap)

    def build(strategy: str) -> dict:
        p = debts.simulate(items, strategy, extra_minor if strategy != "minimum" else 0)
        closed = sorted((r for r in p.debts if r.closed_month is not None), key=lambda r: (r.closed_month, r.id))
        freed, rows = 0, []
        for r in closed:
            d = names[r.id]
            freed += d.payment_minor
            after = None
            if b.expense_minor and b.cash_minor is not None and b.expense_minor - freed > 0:
                after = round(cushion_of(b, cap, expense_minor=b.expense_minor - freed), 1)
            rows.append((r, freed, after))
        info = {r.id: (f, a) for r, f, a in rows}
        per = []
        for r in p.debts:
            d = names[r.id]
            f, a = info.get(r.id, (None, None))
            per.append({"id": r.id, "name": d.name, "closedMonth": r.closed_month, "closedDate": _month_of(s, r.closed_month),
                        "interest": major(r.interest_minor), "paid": major(r.paid_minor), "freedMonthly": major(f),
                        "limitGainDaily": None if f is None else major(f // 30 // 100 * 100), "cushionMonthsAfter": a})
        per.sort(key=lambda x: (x["closedMonth"] is None, x["closedMonth"] or 0, x["id"]))
        return {"strategy": strategy, "months": p.months, "debtFreeDate": _month_of(s, p.months),
                "interest": major(p.interest_minor), "paid": major(p.paid_minor), "debts": per, "never": p.never}

    plans = {k: build(k) for k in ("minimum", "avalanche", "snowball")}
    mn = plans["minimum"]
    for k in ("avalanche", "snowball"):
        p = plans[k]
        p["monthsSaved"] = None if p["months"] is None or mn["months"] is None else mn["months"] - p["months"]
        p["interestSaved"] = round(mn["interest"] - p["interest"], 2)
    out["plans"] = plans
    out["cushionMonthsNow"] = None if base_c is None else round(base_c, 1)
    out["limitNow"] = major(s.sts.safe_daily_minor) if s.sts else None
    out["limitChangeNow"] = major(-(extra_minor // 30 // 100 * 100)) if extra_minor else 0
    if any(not d.rate_pct for d in items):
        out["notes"].append("У части долгов не указана ставка: проценты по ним не учтены, реальный срок может быть дольше. "
                            "Ставка вводится в карточке платежа.")
    if any(d.estimated for d in items):
        out["notes"].append("Для долгов без введённого остатка остаток оценён как платёж × месяцы до конца: это оценка.")
    out["notes"].append("«Лимит +» — оценка: освободившийся платёж ÷ 30 дней, при том же остатке денег. Он вырастет, только "
                        "если эти деньги не направить на другой долг.")
    return out


# ---- assets: what to do with them (variants, not advice)

def asset_options(s: Snapshot) -> dict:
    b = base_of(s)
    cfg, cap = b.cfg, b.cfg["model"]["cushionCapMonths"]
    opt = cfg["options"]
    rows = []
    for a in b.assets:
        row = asset_row(cfg, a, s.as_of)
        variants = [{"id": "sell", "title": "Продать",
                     "assumptions": [f"срок продажи {row['daysMin']}–{row['daysMax']} дн., цена на {row['discountPctMin']}–{row['discountPctMax']}% ниже оценки",
                                     f"комиссия {row['commissionPct']}%", "из выручки вычтено обременение"],
                     "check": ["Проверить цену по свежим объявлениям рядом.", "Проверить налоги и сборы при продаже: ставки здесь не заложены."],
                     "oneOff": {"low": row["netLow"], "high": row["netHigh"]}, "monthly": None}]
        if a.kind == "property":
            typed = a.monthly_income_minor if a.produces_income else None
            lo = typed if typed else round(a.value_minor * opt["rent"]["yieldPctYearMin"] / 1200)
            hi = typed if typed else round(a.value_minor * opt["rent"]["yieldPctYearMax"] / 1200)
            keep = 1 - opt["rent"]["vacancyPct"] / 100
            lo, hi = round(lo * keep), round(hi * keep)
            variants.append({"id": "rent", "title": "Сдать в аренду",
                             "assumptions": ([f"аренда {major(typed)} ₸ в месяц — ваша цифра"] if typed else
                                             [f"доходность {opt['rent']['yieldPctYearMin']}–{opt['rent']['yieldPctYearMax']}% в год от оценки — временное допущение"]) +
                                            [f"простой {opt['rent']['vacancyPct']}% времени", f"деньги пойдут через {opt['rent']['startDelayMonths']} мес."],
                             "check": ["Проверить реальные ставки аренды рядом.", "Проверить налог с аренды: ставки придут из справочника, сейчас не учтены.",
                                       "Проверить условия ипотеки или залога: сдача может быть ограничена."],
                             "oneOff": None, "monthly": {"low": major(lo), "high": major(hi)},
                             "_amount": _mid(lo, hi), "_delay": opt["rent"]["startDelayMonths"]})
        if a.kind == "vehicle":
            g = opt["carGig"]
            keep = 1 - g["costsPctOfIncome"] / 100
            lo, hi = round(g["incomeMonthMin"] * keep * 100), round(g["incomeMonthMax"] * keep * 100)
            variants.append({"id": "gig", "title": "Подработка на авто",
                             "assumptions": [f"выручка {g['incomeMonthMin']:,}–{g['incomeMonthMax']:,} ₸ в месяц — временное допущение".replace(",", " "),
                                             f"расходы на авто {g['costsPctOfIncome']}% выручки (топливо, износ)"],
                             "check": ["Проверить требования сервиса и к авто.", "Проверить страховку для коммерческого использования.",
                                       "Проверить налоги и регистрацию: ставки придут из справочника, сейчас не учтены."],
                             "oneOff": None, "monthly": {"low": major(lo), "high": major(hi)},
                             "_amount": _mid(lo, hi), "_delay": g["startDelayMonths"]})
        for v in variants:
            amount, delay = v.pop("_amount", None), v.pop("_delay", 0)
            v["cushionMonthsAfter"] = None
            if b.missing:
                continue
            if v["id"] == "sell":
                item = sale_item(cfg, a)
                v["cushionMonthsAfter"] = round(cushion_of(b, cap, items=[item]), 1)
            else:
                eff = [engine.Effect("income", "add", amount, "month", None, delay)]
                r = engine.run(b.plan(income=False), eff, cap)
                v["cushionMonthsAfter"] = float(cap) if r.gap_month is None else round(r.gap_month, 1)
        row["variants"] = variants
        rows.append(row)
    base_c = None if b.missing else round(cushion_of(b, cap), 1)
    return {"asOf": s.as_of.isoformat(), "source": cfg["source"], "status": cfg["status"], "missing": b.missing,
            "cushionMonthsNow": base_c, "capMonths": cap, "assets": rows,
            "notes": ["Это варианты с допущениями, а не рекомендации: решение и проверка условий остаются за вами.",
                      "Налоги и ставки не заложены — они придут из справочника системных переменных."]}
