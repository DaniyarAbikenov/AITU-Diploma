"""Backtest of the forecast on the real users of the server, without taking any of their data out.

The check goes to the data, not the data to the check. Run on the server, it
  1. only reads the database (the transaction is read-only and is never committed);
  2. makes every person anonymous in memory, before the model sees them: a random label instead of the person,
     opaque labels instead of merchants, descriptions, obligation and category names;
  3. hides the last 30/60/90 days at many origins, forecasts them by the formulas of the app and compares the
     forecast with what happened (the same code as evaluation/backtest.py);
  4. prints only pooled numbers over all the people: no operation, no date, no row of a person. A result is printed
     only when at least --min-people people stand behind it.

Dates are NOT shifted: the model needs real weekdays, month days (pay days), holidays and the published inflation and
dollar series of those days. Nothing with a date leaves the process, so the shift would only break the estimate.

Run from backend/ (on the server the file is copied in, the image carries no evaluation/):
    docker compose -f docker-compose.prod.yml cp evaluation backend:/tmp/evaluation
    docker compose -f docker-compose.prod.yml exec -e PYTHONPATH=/app backend python /tmp/evaluation/real_backtest.py
Locally against a COPY of the data: DATABASE_URL=... python ../evaluation/real_backtest.py
"""
from __future__ import annotations

import argparse
import math
import secrets
import sys
from contextlib import contextmanager
from dataclasses import replace
from datetime import date
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "evaluation"))

import backtest as bt  # noqa: E402

from app.catalog import CATEGORIES  # noqa: E402
from app.domain import calibration as cb  # noqa: E402
from app.domain import spend_models as sm  # noqa: E402
from app.domain.context import Context, Inc, Ob, Tx  # noqa: E402

MIN_PEOPLE = 5  # nothing is printed for fewer people than this
MIN_ORIGINS = 30  # nor for fewer origins than this
COEF_RANGE = (0.4, 2.5)  # the person's own factor of the amounts, log-uniform; only with scale=True
KNOWN_CATEGORIES = {c[0] for c in CATEGORIES}
METHODS = [sm.BASELINE, sm.DEFAULT, f"calg:{sm.DEFAULT}"]


# ------------------------------------------------------------------------------------------------ anonymity
class Labels:
    """Opaque stable labels: the same text always gets the same label, none of them says anything about the text."""

    def __init__(self, prefix: str, rng: np.random.Generator):
        self.prefix, self.rng, self.map = prefix, rng, {}

    def __call__(self, text: str) -> str:
        key = " ".join(text.lower().split())
        if key not in self.map:
            self.map[key] = f"{self.prefix}{self.rng.integers(10 ** 8, 10 ** 9)}"
        return self.map[key]


def anonymize(ctx: Context, rng: np.random.Generator, scale: bool = False) -> tuple[Context, float]:
    """A copy of the context in which nothing tells who the person is. Returns it with the factor used.

    Merchants and obligation names keep one relation the model reads (recurring.py: a regular payment belongs to
    the obligation whose name is part of its merchant, or the other way round), so the labels keep it too."""
    # The amounts are NOT multiplied by default: only pooled numbers leave the process, so the factor protects nothing,
    # and the rules of the model that look at absolute amounts (one-off purchases) made the result move by 3-4 points
    # from one run to another. scale=True is kept for a run whose output is looked at person by person.
    k = float(math.exp(rng.uniform(math.log(COEF_RANGE[0]), math.log(COEF_RANGE[1])))) if scale else 1.0
    ob_label, m_label, cat_label = Labels("o", rng), Labels("m", rng), Labels("c", rng)
    ob_names = {" ".join(o.name.lower().split()): ob_label(o.name) for o in ctx.obligations if o.name}

    def merchant(text: str) -> str:
        key = " ".join(text.lower().split())
        if not key:
            return ""
        for name, lab in ob_names.items():
            if key == name or key in name:
                return lab  # the merchant is (a part of) the obligation's name
            if name in key:
                return f"{lab} {m_label(text)}"  # the obligation's name is a part of the merchant
        return m_label(text)

    def category(c: str) -> str:
        return c if c in KNOWN_CATEGORIES else cat_label(c)

    txs = [Tx(t.on, t.amount * k, category(t.category), t.obligation, t.currency, merchant(t.merchant), t.kind,
              t.topup, t.extra * k) for t in ctx.txs]
    obligations = [Ob(ob_label(o.name) if o.name else "", o.kind, o.amount * k, o.day, o.ends_at,
                      {m: v * k for m, v in o.left.items()}, o.currency, o.confirmed, None, o.pay_until)
                   for o in ctx.obligations]
    incomes = [Inc(f"i{i}", v.amount * k, v.day) for i, v in enumerate(ctx.incomes)]
    out = replace(ctx, txs=txs, obligations=obligations, incomes=incomes, cat_names={}, cat_fx={},
                  balance=ctx.balance * k, fx_cash=ctx.fx_cash * k, uncovered_fixed=ctx.uncovered_fixed * k,
                  planned_daily=None if ctx.planned_daily is None else ctx.planned_daily * k,
                  planned=[], payouts=[], macro_used=None)
    return out, k


def anonymous_person(ctx: Context, label: str, rng: np.random.Generator, scale: bool = False) -> bt.Person:
    anon, _ = anonymize(ctx, rng, scale)
    return bt.Person(label, anon, anon.planned_daily)


# ------------------------------------------------------------------------------------------------ reading the server
@contextmanager
def read_only(db):
    """Inside the block the session cannot write: the database refuses it, whatever the code does.

    The mode is set again at the start of every transaction of the session, so a commit or a rollback in the middle
    (the code of the app does both) cannot lift it. PostgreSQL: `SET TRANSACTION READ ONLY` lasts one transaction.
    SQLite has only the connection setting `query_only`; it belongs to the pooled connection, so every connection that
    got it is set back before the block ends (else the next user of the pool could not write)."""
    from sqlalchemy import event, text

    touched = []  # the pooled connections that were switched

    def guard(_session, _transaction, conn) -> None:
        if conn.dialect.name == "sqlite":
            raw = conn.connection.dbapi_connection
            if raw not in touched:
                touched.append(raw)
            conn.execute(text("PRAGMA query_only = ON"))
        else:
            conn.execute(text("SET TRANSACTION READ ONLY"))

    event.listen(db, "after_begin", guard)
    if db.in_transaction():  # a transaction already began: bring it under the guard as well
        guard(db, None, db.connection())
    try:
        yield
    finally:
        event.remove(db, "after_begin", guard)
        try:
            for raw in touched:
                raw.execute("PRAGMA query_only = OFF")
        finally:
            db.rollback()  # nothing was written; ends the transaction (and the read-only mode of PostgreSQL)


def load_contexts(db, history_days: int = 4000) -> tuple[list[Context], dict]:
    """(contexts of the users with enough history, counts of who was left out). Nothing is stored or committed."""
    from sqlalchemy import select

    from app.core.config import RESERVED_EMAILS, as_of
    from app.models import Obligation, User
    from app.services.ledger import build_context

    macro = bt.real_macro()
    out = []
    with read_only(db):
        users = [u for u in db.scalars(select(User)) if u.email not in RESERVED_EMAILS]
        left = {"users": len(users), "no_data": 0, "short": 0}
        for u in users:
            ctx = build_context(db, u, as_of(u), history_days=history_days)
            if not ctx.txs:
                left["no_data"] += 1
                continue
            span = (max(t.on for t in ctx.txs) - min(t.on for t in ctx.txs)).days
            if span < bt.MIN_HISTORY + bt.HORIZONS[0] + 7:
                left["short"] += 1
                continue
            # today's obligations, as if they had always been there (the same as backtest.real_person)
            ctx.obligations = [Ob(o.name, o.kind, o.amount_minor / 100, o.day_of_month, o.ends_at) for o in db.scalars(
                select(Obligation).where(Obligation.user_id == u.id, Obligation.rejected.is_(False)))]
            ctx.macro = macro
            out.append(ctx)
    return out, left


# ------------------------------------------------------------------------------------------------ the report
def trust(people: int, origins: int, top_share: float) -> str:
    if people < MIN_PEOPLE or origins < MIN_ORIGINS:
        return "недостаточно"
    if people < 15 or top_share > 0.35:
        return "слабая: людей мало, цифры показывают направление, а не точное значение"
    return "умеренная"


def report(records: dict[str, list[dict]], left: dict, step: int, min_people: int = MIN_PEOPLE) -> str:
    base = records[sm.BASELINE]
    people = {r["person"] for r in base}
    n_people, n_origins = len(people), len(base)
    if n_people < min_people or n_origins < MIN_ORIGINS:
        return (f"Недостаточно данных для безопасного отчёта: людей {n_people} (нужно от {min_people}), "
                f"стартов прогноза {n_origins} (нужно от {MIN_ORIGINS}). Ничего не выводится.")
    counts: dict[str, int] = {}
    for r in base:
        counts[r["person"]] = counts.get(r["person"], 0) + 1
    top = round(max(counts.values()) / n_origins * 20) / 20  # the largest share of one person, in steps of 5%
    summary = {m: bt.summarize(records[m]) for m in METHODS}
    lines = [f"Людей в расчёте: {n_people} из {left['users']} (без операций {left['no_data']}, история короче "
             f"{bt.MIN_HISTORY + bt.HORIZONS[0] + 7} дн. {left['short']}). Стартов прогноза: {n_origins}, шаг {step} дн. "
             f"Соседние старты пересекаются, поэтому надёжность ниже, чем говорит число стартов. "
             f"Доля самого большого вклада одного человека: {top * 100:.0f}%.",
             f"Надёжность: {trust(n_people, n_origins, top)}.", ""]
    lines.append(bt.table(summary, {m: bt.note(m) for m in METHODS}))
    lines.append(bt.diff_table(records, METHODS))
    synth = cb.GENERAL.get(sm.DEFAULT)
    if synth is not None and synth.quality:
        q = synth.quality
        lines += ["", "Для сравнения, синтетика (из calibration_general.json): WAPE 30 дн. "
                  f"{bt.pct(q['wape30'])}, покрытие 80% суммы трат за 30/60/90 дн.: "
                  + " / ".join(bt.pct(q["spendCoverage"][str(h)]) for h in cb.HORIZONS) + "."]
    return "\n".join(lines)


def run_all(contexts: list[Context], step: int, paths: int, seed: int | None = None) -> dict[str, list[dict]]:
    rng = np.random.default_rng(secrets.randbits(64) if seed is None else seed)
    order = rng.permutation(len(contexts))  # the label does not follow the order of the users
    people = [anonymous_person(contexts[i], f"p{n}", rng) for n, i in enumerate(order)]
    records: dict[str, list[dict]] = {m: [] for m in METHODS}
    for p in people:
        got = bt.run(p, METHODS, step, paths, prepare=bt.plan_dated)
        for m in METHODS:
            records[m] += got[m]
    return records


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--step", type=int, default=7)
    ap.add_argument("--paths", type=int, default=1000)
    ap.add_argument("--min-people", type=int, default=MIN_PEOPLE)
    ap.add_argument("--seed", type=int, default=None, help="only for tests; by default random")
    ap.add_argument("--save", metavar="FILE", help="also write the printed report (numbers only) to this file")
    a = ap.parse_args(argv)
    from app.core.db import SessionLocal

    with SessionLocal() as db:
        contexts, left = load_contexts(db)
    text = report(run_all(contexts, a.step, a.paths, a.seed), left, a.step, a.min_people)
    print(text)
    if a.save:
        Path(a.save).write_text(f"# Бэктест на настоящих пользователях (обезличено)\n\nДата прогона: "
                                f"{date.today().isoformat()}.\n\n{text}\n")


if __name__ == "__main__":
    main()
