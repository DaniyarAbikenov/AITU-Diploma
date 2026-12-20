"""Rolling-origin backtest of the everyday-spending methods and of the balance forecast.

For each origin date t a method sees only the operations up to t (engine/spend_models.series cuts them there) and
forecasts the next 90 days; the result is compared with what really happened. All methods run on the same origins,
the same data and the same random numbers, so their differences are the methods', not the noise's.

What is measured (evaluation/metrics.py):
  * everyday spending of each of the next 30 days: WAPE of the expected value, pinball loss of the 10/50/90% quantiles;
  * everyday spending summed over 30/60/90 days (what the user sees): WAPE and bias of the median, pinball, CRPS,
    Winkler score and coverage of the 80% and 50% bands, band width;
  * money gone from the accounts after 30/60/90 days (balance): everyday spending + payments, compared with all
    expenses except own savings. Income is taken as known, so the balance error is the error of the spending side.
Errors are pooled over origins (sum of errors / sum of actual values), so they are shares of what was spent.

Obligations: by default today's list applied to the past (the app keeps no history of it), as the app would do.

Run from backend/ (only aggregate numbers are printed and saved):
    python ../evaluation/backtest.py --synthetic 8                       # generated lives (parsers/synthetic_life.py)
    python ../evaluation/backtest.py --email you@example.com             # DATABASE_URL points at a COPY of the data
    python ../evaluation/backtest.py --synthetic 8 --save baseline       # also writes evaluation/results/<date>-baseline.md
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, replace
from datetime import date, timedelta
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "evaluation"))

import metrics as M  # noqa: E402
from app.domain import montecarlo as mc  # noqa: E402
from app.domain import spend_models as sm  # noqa: E402
from app.domain.context import Context, _fill_variable_spend, uncovered_fixed  # noqa: E402

HORIZONS = (30, 60, 90)
DAILY = 30  # days scored one by one
MIN_HISTORY = 90
RESULTS = ROOT / "evaluation" / "results"


@dataclass
class Person:
    name: str
    base: Context  # all operations; obligations as the plan has them
    stated: float | None = None  # the stated everyday spending per day, when the person gave one
    truth: object | None = None  # synthetic lives only

    def __post_init__(self):
        self.first = min(t.on for t in self.base.txs)
        self.end = max(t.on for t in self.base.txs)
        self.actual = sm.series(self.base.txs, self.end + timedelta(days=1), max_days=40_000)
        out = np.zeros((self.end - self.first).days + 1)
        for t in self.base.txs:  # every expense except own savings: what leaves the spendable money
            if t.amount < 0 and t.category != "savings":
                out[(t.on - self.first).days] += -t.amount
        self.outflow = out

    def spent(self, origin: date, days: int) -> np.ndarray:
        """Everyday spending of days origin+1 .. origin+days."""
        i = (origin - self.actual.start).days + 1
        return self.actual.values[i:i + days]

    def gone(self, origin: date, days: int) -> float:
        i = (origin - self.first).days + 1
        return float(self.outflow[i:i + days].sum())


def at(base: Context, origin: date, stated: float | None = None, uncovered: bool = True) -> Context:
    """The context as the app would have built it on day `origin`: nothing after it."""
    since = origin - timedelta(days=sm.MAX_DAYS + 31)
    ctx = replace(base, as_of=origin, txs=[t for t in base.txs if since <= t.on <= origin], balance=0.0, fx_cash=0.0,
                  payouts=[], planned=[], planned_daily=stated, var_by_weekday={}, uncovered_fixed=0.0,
                  recurring=[])
    _fill_variable_spend(ctx)
    if uncovered:
        ctx.uncovered_fixed = uncovered_fixed(ctx)
    return ctx


def predict(ctx: Context, method: str, days: int, paths: int, seed: int) -> tuple[np.ndarray, np.ndarray]:
    """(draws (paths, days), expected (days)) of everyday spending after ctx.as_of by `method`; 'stated' is the
    user's own daily figure, as the app uses it."""
    dd = sm.forecast_days(ctx.as_of, days)
    if method == "stated":
        fit = sm.ConstFit(ctx.planned_daily or 0.0)
    else:
        fit = sm.METHODS[method].fit(sm.series(ctx.txs, ctx.as_of, macro=ctx.macro))
    return fit.draw(dd, paths, np.random.default_rng(seed)), fit.mean(dd)


def fixed_outflow(ctx: Context, days: int) -> np.ndarray:
    """Payments of each day after as_of the forecast knows of: obligations, planned items, payments outside the plan."""
    return mc.known_outflow(ctx, days)


def score(person: Person, ctx: Context, draws: np.ndarray, mean: np.ndarray, fixed: np.ndarray) -> dict:
    """Raw sums of one origin; metrics are ratios of these sums pooled over origins."""
    t = ctx.as_of
    r: dict[str, float] = {}
    y = person.spent(t, DAILY)
    q = np.percentile(draws[:, :DAILY], [10, 50, 90], axis=0)
    r["d_y"] = float(y.sum())
    r["d_abs"] = float(np.abs(y - mean[:DAILY]).sum())
    for k, tau in enumerate(M.QUANTILES):
        r[f"d_pin{int(tau * 100)}"] = float(M.pinball(y, q[k], tau).sum())
    # the balance path of the next 30 days, day by day: when money leaves matters for a shortfall, not only how much
    i0 = (t - person.first).days + 1
    gone = np.cumsum(person.outflow[i0:i0 + DAILY])
    if len(gone) == DAILY:
        path = np.median(np.cumsum(draws[:, :DAILY], axis=1), axis=0) + np.cumsum(fixed[:DAILY])
        r["p_abs"] = float(np.abs(gone - path).sum())
        r["p_y"] = float(gone.sum())
    for h in HORIZONS:
        if t + timedelta(days=h) > person.end:
            continue
        y = float(person.spent(t, h).sum())
        s = draws[:, :h].sum(axis=1)
        q10, q25, q50, q75, q90 = np.percentile(s, [10, 25, 50, 75, 90])
        r[f"s{h}_y"] = y
        r[f"s{h}_med"] = float(q50)
        r[f"s{h}_abs"] = abs(y - q50)
        r[f"s{h}_err"] = float(q50 - y)
        r[f"s{h}_pin50"] = float(M.pinball(y, q50, 0.5))
        r[f"s{h}_ql"] = float(sum(M.pinball(y, v, tau) for v, tau in zip((q10, q50, q90), M.QUANTILES, strict=True)) / 3)
        r[f"s{h}_crps"] = M.crps_sample(y, s)
        r[f"s{h}_wink80"] = float(M.winkler(y, q10, q90, 0.2))
        r[f"s{h}_cov80"] = float(M.covered(y, q10, q90))
        r[f"s{h}_cov50"] = float(M.covered(y, q25, q75))
        r[f"s{h}_width80"] = float(q90 - q10)
        # money gone: everyday + known payments, against every expense
        g = person.gone(t, h)
        o = s + fixed[:h].sum()
        b10, b50, b90 = np.percentile(o, [10, 50, 90])
        r[f"b{h}_y"] = g
        r[f"b{h}_abs"] = abs(g - b50)
        r[f"b{h}_err"] = float(b50 - g)  # < 0: the forecast balance was too optimistic
        r[f"b{h}_cov80"] = float(M.covered(g, b10, b90))
    return r


def run(person: Person, methods: list[str], step: int, paths: int, min_history: int = MIN_HISTORY,
        uncovered: bool = True, prepare=None) -> dict[str, list[dict]]:
    """Scores of every origin for every method: {method: [record per origin]}. `prepare(ctx)` may change the
    context of an origin (another obligation list, a model parameter) the same way for all methods; by default the
    obligations are what the app does (today's plan, regular extras on their day)."""
    prepare = prepare or plan_dated
    from app.domain import calibration as cb

    out: dict[str, list[dict]] = {m: [] for m in methods}
    past: dict[str, list[tuple]] = {}  # base method -> (origin, horizon, actual, median, q10, q90) of its raw draws
    origin = person.first + timedelta(days=min_history)
    while origin + timedelta(days=HORIZONS[0]) <= person.end:
        ctx = at(person.base, origin, person.stated, uncovered)
        ctx = prepare(ctx) or ctx
        fixed = fixed_outflow(ctx, HORIZONS[-1])
        seed = origin.toordinal()
        raw: dict[str, tuple] = {}
        for m in methods:
            if m == "stated" and person.stated is None:
                continue
            kind, _, base = m.rpartition(":")
            if base not in raw:
                raw[base] = predict(ctx, base, HORIZONS[-1], paths, seed)
            draws, mean = raw[base]
            if kind:  # calg: general factors only; calp: the person's own past origins, leaning on the general ones
                prior = cb.GENERAL.get(base)
                if kind == "calg":
                    cal = prior
                else:
                    rows = [r[1:] for r in past.get(base, []) if r[0] + timedelta(days=r[1]) <= origin]
                    cal = cb.fit(rows, prior) if rows else prior
                draws = cb.apply(draws, cal, fixed)
                mean = draws.mean(axis=0)
            rec = score(person, ctx, draws, mean, fixed)
            rec["origin"] = origin.isoformat()
            rec["person"] = person.name
            out[m].append(rec)
        for base, (draws, _) in raw.items():
            past.setdefault(base, []).extend((origin, *r) for r in outflow_rows(person, origin, draws, fixed))
        origin += timedelta(days=step)
    return out


def outflow_rows(person: Person, origin: date, draws: np.ndarray, fixed: np.ndarray) -> list[tuple]:
    """(horizon, money that left, median, q10, q90 of the forecast of it, median of everyday spending alone) for the
    calibration of the bands."""
    out = []
    for h in HORIZONS:
        if origin + timedelta(days=h) <= person.end:
            spend = draws[:, :h].sum(axis=1)
            q10, q50, q90 = np.percentile(spend + fixed[:h].sum(), [10, 50, 90])
            out.append((h, person.gone(origin, h), q50, q10, q90, float(np.median(spend))))
    return out


def summarize(records: list[dict]) -> dict[str, float]:
    """Pooled metrics of one method over all origins (and people)."""
    def tot(k):
        return float(sum(r[k] for r in records if k in r))

    def cnt(k):
        return sum(1 for r in records if k in r)

    s: dict[str, float] = {"origins": len(records)}
    if not records:
        return s
    dy = tot("d_y") or float("nan")
    s["day_wape"] = tot("d_abs") / dy
    s["day_pin50"] = tot("d_pin50") / dy
    s["day_ql"] = (tot("d_pin10") + tot("d_pin50") + tot("d_pin90")) / 3 / dy
    if cnt("p_y"):
        s["path_wape"] = tot("p_abs") / (tot("p_y") or float("nan"))
    for h in HORIZONS:
        n = cnt(f"s{h}_y")
        if not n:
            continue
        y = tot(f"s{h}_y") or float("nan")
        s[f"s{h}_n"] = n
        s[f"s{h}_wape"] = tot(f"s{h}_abs") / y
        s[f"s{h}_bias"] = tot(f"s{h}_err") / y
        s[f"s{h}_pin50"] = tot(f"s{h}_pin50") / y
        s[f"s{h}_ql"] = tot(f"s{h}_ql") / y
        s[f"s{h}_crps"] = tot(f"s{h}_crps") / y
        s[f"s{h}_wink80"] = tot(f"s{h}_wink80") / y
        s[f"s{h}_width80"] = tot(f"s{h}_width80") / y
        s[f"s{h}_cov80"] = tot(f"s{h}_cov80") / n
        s[f"s{h}_cov50"] = tot(f"s{h}_cov50") / n
        g = tot(f"b{h}_y") or float("nan")
        s[f"b{h}_wape"] = tot(f"b{h}_abs") / g
        s[f"b{h}_bias"] = tot(f"b{h}_err") / g
        s[f"b{h}_cov80"] = tot(f"b{h}_cov80") / n
    return s


def paired(records_a: list[dict], records_b: list[dict], key: str = "s30_abs", norm: str = "s30_y") -> tuple:
    """Error of B minus error of A per origin, as a share of what was spent, with a block-bootstrap 95% CI.
    < 0: B is better."""
    a = {(r["person"], r["origin"]): r for r in records_a if key in r}
    rows = [(a[(r["person"], r["origin"])], r) for r in records_b if key in r and (r["person"], r["origin"]) in a]
    if not rows:
        return float("nan"), float("nan"), float("nan")
    scale = float(np.mean([ra[norm] for ra, _ in rows])) or 1.0
    rows.sort(key=lambda x: (x[0]["person"], x[0]["origin"]))
    return M.block_ci([(rb[key] - ra[key]) / scale for ra, rb in rows])


def pct(v, signed: bool = False) -> str:
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "—"
    return f"{v * 100:+.1f}%" if signed else f"{v * 100:.1f}%"


def table(summary: dict[str, dict], notes: dict[str, str] | None = None, horizons=HORIZONS) -> str:
    """Markdown tables: methods x metrics, one table per horizon, plus the daily and balance views."""
    notes = notes or {}
    lines = ["### Повседневные траты по дням (следующие 30 дней)", "",
             "| метод | WAPE дня | pinball 50% | pinball 10/50/90 | что делает |", "|---|---|---|---|---|"]
    for m, s in summary.items():
        if s.get("origins"):
            lines.append(f"| {m} | {pct(s['day_wape'])} | {pct(s['day_pin50'])} | {pct(s['day_ql'])} | {notes.get(m, '')} |")
    for h in horizons:
        lines += ["", f"### Сумма повседневных трат за {h} дней", "",
                  "| метод | WAPE | смещение | pinball 50% | pinball 10/50/90 | CRPS | Winkler 80% | ширина 80% | покрытие 80% | покрытие 50% |",
                  "|---|---|---|---|---|---|---|---|---|---|"]
        for m, s in summary.items():
            if f"s{h}_wape" in s:
                lines.append(f"| {m} | {pct(s[f's{h}_wape'])} | {pct(s[f's{h}_bias'], True)} | {pct(s[f's{h}_pin50'])} | "
                             f"{pct(s[f's{h}_ql'])} | {pct(s[f's{h}_crps'])} | {pct(s[f's{h}_wink80'])} | "
                             f"{pct(s[f's{h}_width80'])} | {pct(s[f's{h}_cov80'])} | {pct(s[f's{h}_cov50'])} |")
    lines += ["", "### Ушло со счетов (повседневные + платежи), основа прогноза баланса", "",
              "| метод | WAPE пути 30 д | " + " | ".join(f"WAPE {h} д | смещение {h} д | покрытие 80% {h} д" for h in horizons) + " |",
              "|---|---|" + "---|" * (3 * len(horizons))]
    for m, s in summary.items():
        if s.get("origins"):
            cells = [pct(s.get("path_wape", float("nan")))]
            for h in horizons:
                cells += [pct(s.get(f"b{h}_wape", float("nan"))), pct(s.get(f"b{h}_bias", float("nan")), True),
                          pct(s.get(f"b{h}_cov80", float("nan")))]
            lines.append(f"| {m} | " + " | ".join(cells) + " |")
    lines += ["", "WAPE, pinball, CRPS, Winkler и ширина — доля от фактически потраченного за те же дни (сумма по всем "
              "началам / сумма факта). Смещение > 0: прогноз тратит больше факта (у «ушло со счетов» < 0 значит, что "
              "баланс в прогнозе слишком оптимистичен). Покрытие — доля начал, где факт попал в полосу (цель 80% и 50%)."]
    return "\n".join(lines)


def note(m: str) -> str:
    kind, _, base = m.rpartition(":")
    text = sm.METHODS[base].note if base in sm.METHODS else "заявленная пользователем сумма в день"
    return {"calg": "общая калибровка полос (синтетика) · ", "calp": "личная калибровка полос по прошлым началам · "}.get(kind, "") + text


def diff_table(records: dict[str, list[dict]], methods: list[str], base: str = sm.BASELINE) -> str:
    if base not in records:
        return ""
    lines = ["", f"### Разница с {base}: ошибка суммы за 30 дней (95% ДИ, блочный бутстрэп по началам)", "",
             "| метод | Δ ошибки / факт | 95% ДИ |", "|---|---|---|"]
    for m in methods:
        if m != base and records.get(m):
            d, lo, hi = paired(records[base], records[m])
            lines.append(f"| {m} | {pct(d, True)} | {pct(lo, True)} … {pct(hi, True)} |")
    return "\n".join(lines)


# ------------------------------------------------------------------------------------------------ obligation lists
def plan_dated(ctx: Context) -> Context:
    """Today's plan; payments outside it that the history shows as regular leave on their own day (as the app does)."""
    from app.domain import recurring as rc

    ctx.recurring = rc.outside_plan(ctx.txs, ctx.as_of, ctx.obligations, ctx.uncovered_fixed)
    return ctx


def plan_smeared(ctx: Context) -> Context:
    """Today's plan; payments outside it spread evenly over the month (the app before task 6)."""
    ctx.recurring = []
    return ctx


def plan_detected(ctx: Context) -> Context:
    """No plan from today: the obligations of day t are what the history up to t shows as regular (no look-ahead)."""
    from app.catalog import FIXED_CATEGORIES
    from app.domain import recurring as rc
    from app.domain.context import Ob

    kind = {"housing": "rent", "credit": "credit"}
    found = rc.detect(ctx.txs, ctx.as_of, FIXED_CATEGORIES)
    ctx.obligations = [Ob(f.merchant, kind[f.category], f.amount, f.day) for f in found if f.period == "month"]
    ctx.uncovered_fixed = uncovered_fixed(ctx)
    ctx.recurring = []
    return ctx


PLANS = {"today": plan_smeared, "dated": plan_dated, "detected": plan_detected}


# ------------------------------------------------------------------------------------------------ data sources
def synthetic_macro():
    """Published inflation and dollar rate of the synthetic world (the tables its prices follow), month by month."""
    from app.domain.external import Macro
    from app.parsers import synthetic_life as sl

    cpi, usd = {}, {}
    for y in range(2013, 2028):
        for m in range(1, 13):
            nxt = (y + (m == 12), m % 12 + 1)
            yoy = sl._pidx(*nxt, 2000, 1) / sl._pidx(y - 1, m % 12 + 1, 2000, 1) if m < 12 else \
                sl._pidx(y + 1, 1, 2000, 1) / sl._pidx(y, 1, 2000, 1)
            cpi[date(y, m, 1)] = {"cpi": round((yoy - 1) * 100, 1)}
            for d in (1, 15):
                usd[date(y, m, d)] = sl.usd_rate(date(y, m, d))
    return Macro(cpi, usd)


def real_macro():
    """Official inflation (stat.gov.kz) and dollar rate (National Bank) saved in evaluation/data/kz-macro.json."""
    from app.domain.external import Macro

    raw = json.loads((ROOT / "evaluation" / "data" / "kz-macro.json").read_text())
    return Macro({date.fromisoformat(k): v for k, v in raw["cpi"].items()},
                 {date.fromisoformat(k): v for k, v in raw["usdkzt"].items()})


def synthetic_people(count: int, years: float = 3.0, end: date = date(2026, 11, 30), profiles=None,
                     seed0: int = 1000) -> list[Person]:
    from app.parsers import synthetic_life as sl

    names = profiles or list(sl.PROFILES)
    macro = synthetic_macro()
    people = []
    for i in range(count):
        prof = names[i % len(names)]
        life = sl.generate(prof, end - timedelta(days=int(365.25 * years)), end, seed=seed0 + i)
        base = Context(as_of=end, balance=0, obligations=life.obligations_today(end), incomes=[], txs=life.txs,
                       cat_names={}, cat_fx={}, macro=macro)
        people.append(Person(f"{prof}-{i + 1}", base, None, life.truth))
    return people


def real_person(email: str) -> Person:
    from sqlalchemy import select

    from app.core.config import as_of
    from app.core.db import SessionLocal
    from app.models import Obligation, User
    from app.domain.context import Ob
    from app.services.ledger import build_context

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user is None:
            sys.exit("user not found")
        ctx = build_context(db, user, as_of(user), history_days=4000)
        # today's obligations, as if they had always been there
        ctx.obligations = [Ob(o.name, o.kind, o.amount_minor / 100, o.day_of_month, o.ends_at) for o in db.scalars(
            select(Obligation).where(Obligation.user_id == user.id, Obligation.rejected.is_(False)))]
        ctx.macro = real_macro()
    return Person("real", ctx, ctx.planned_daily)


def people_from(args) -> tuple[list[Person], str]:
    if getattr(args, "email", None):
        return [real_person(args.email)], "копия БД владельца (только агрегаты)"
    return synthetic_people(args.synthetic, args.years), \
        f"синтетика: {args.synthetic} жизней по {args.years:g} г. (backend/app/parsers/synthetic_life.py)"


def save(label: str, source: str, text: str, summary: dict, extra: dict | None = None) -> Path:
    RESULTS.mkdir(parents=True, exist_ok=True)
    stem = f"{date.today().isoformat()}-{label}"
    md = RESULTS / f"{stem}.md"
    md.write_text(f"# Бэктест: {label}\n\nИсточник: {source}. Дата прогона: {date.today().isoformat()}.\n\n{text}\n")
    (RESULTS / f"{stem}.json").write_text(json.dumps({"label": label, "source": source, "summary": summary,
                                                      **(extra or {})}, ensure_ascii=False, indent=1, default=float))
    return md


def add_source_args(ap: argparse.ArgumentParser) -> None:
    who = ap.add_mutually_exclusive_group(required=True)
    who.add_argument("--email")
    who.add_argument("--synthetic", type=int, metavar="N")
    ap.add_argument("--years", type=float, default=3.0)
    ap.add_argument("--step", type=int, default=7)
    ap.add_argument("--paths", type=int, default=1000)
    ap.add_argument("--save", metavar="LABEL")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    add_source_args(ap)
    ap.add_argument("--methods", default="")
    ap.add_argument("--plan", choices=list(PLANS), default="dated",
                    help="obligations: today's list (smeared extras), today's + dated extras, or detected at each t")
    a = ap.parse_args(argv)
    methods = [m for m in a.methods.split(",") if m] or list(sm.METHODS)
    people, source = people_from(a)
    if any(p.stated is not None for p in people) and "stated" not in methods:
        methods.append("stated")
    runs = [run(p, methods, a.step, a.paths, prepare=PLANS[a.plan]) for p in people]
    records = {m: [r for run_ in runs for r in run_[m]] for m in methods}
    summary = {m: summarize(records[m]) for m in methods}
    notes = {m: note(m) for m in methods}
    text = table(summary, notes) + "\n" + diff_table(records, methods)
    source += f"; обязательства: {a.plan}"
    print(f"\n== {source}; origins per method: {summary[methods[0]].get('origins', 0)}, step {a.step} d\n")
    print(text)
    if a.save:
        print("\nsaved:", save(a.save, source, text, summary, {"step": a.step, "paths": a.paths, "methods": methods}))


if __name__ == "__main__":
    main()
