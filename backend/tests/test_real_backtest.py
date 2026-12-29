"""The check of the model on real users (evaluation/real_backtest.py): nobody can be told from what it prints, and it
changes nothing in the database."""
import re
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pytest

EVAL = Path(__file__).resolve().parents[2] / "evaluation"
if not EVAL.exists():  # the backend image carries no evaluation/ folder
    pytest.skip("evaluation/ is not in this checkout", allow_module_level=True)
sys.path.insert(0, str(EVAL))

import backtest as bt  # noqa: E402
import real_backtest as rb  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.exc import OperationalError  # noqa: E402

from app.domain import spend_models as sm  # noqa: E402


def _contexts(n=3, years=1.0):
    return [p.base for p in bt.synthetic_people(n, years=years)]


def test_nothing_that_names_a_person_survives():
    ctx = _contexts(1)[0]
    anon, k = rb.anonymize(ctx, np.random.default_rng(1))
    words = {t.merchant.lower() for t in ctx.txs if t.merchant} | {o.name.lower() for o in ctx.obligations if o.name}
    assert words
    for t in anon.txs:
        assert t.merchant == "" or re.fullmatch(r"[om]\d{9}( m\d{9})?", t.merchant)
        assert t.category in rb.KNOWN_CATEGORIES or re.fullmatch(r"c\d{9}", t.category)
    for o in anon.obligations:
        assert o.name == "" or re.fullmatch(r"o\d{9}", o.name)
    joined = " ".join([t.merchant for t in anon.txs] + [o.name for o in anon.obligations]).lower()
    assert not any(w in joined for w in words if len(w) > 3)
    assert anon.cat_names == {} and anon.planned == [] and anon.payouts == []
    # amounts are the person's own multiple, dates and categories stay (the model needs them)
    assert 0.4 <= k <= 2.5
    assert all(a.amount == pytest.approx(b.amount * k) and a.on == b.on for a, b in zip(anon.txs, ctx.txs, strict=True))
    assert len(anon.txs) == len(ctx.txs)


def test_the_same_merchant_keeps_one_label_and_obligation_link():
    ctx = _contexts(1)[0]
    anon, _ = rb.anonymize(ctx, np.random.default_rng(2))
    before = {}
    for a, b in zip(ctx.txs, anon.txs, strict=True):
        before.setdefault(a.merchant, set()).add(b.merchant)
    assert all(len(v) == 1 for v in before.values())
    assert len({next(iter(v)) for v in before.values()}) == len(before)  # and different ones stay different
    names = {o.name.lower(): a.name for o, a in zip(ctx.obligations, anon.obligations, strict=True)}
    for a, b in zip(ctx.txs, anon.txs, strict=True):  # a payment of an obligation still contains its label
        for n, lab in names.items():
            if n and n in a.merchant.lower():
                assert lab in b.merchant


def test_the_estimate_does_not_depend_on_the_factor():
    """A relative miss is the same on the person's own scale: the forecast of anonymous data scores like the real one."""
    person = bt.synthetic_people(1, years=1.0)[0]
    anon = rb.anonymous_person(person.base, "p0", np.random.default_rng(3))
    a = bt.summarize(bt.run(person, [sm.BASELINE], 14, 300)[sm.BASELINE])
    b = bt.summarize(bt.run(anon, [sm.BASELINE], 14, 300)[sm.BASELINE])
    assert a["origins"] == b["origins"] > 3
    for key in ("s30_wape", "s30_bias", "s30_cov80", "b30_wape"):
        assert b[key] == pytest.approx(a[key], rel=0.05, abs=0.02), key


def test_small_groups_print_nothing():
    contexts = _contexts(3, years=1.0)  # 3 people: below the threshold
    left = {"users": 3, "no_data": 0, "short": 0}
    text_ = rb.report(rb.run_all(contexts, 30, 100, seed=1), left, 30)
    assert "Недостаточно данных" in text_ and "WAPE" not in text_


def test_report_has_only_pooled_numbers():
    contexts = _contexts(5, years=1.0)
    left = {"users": 6, "no_data": 1, "short": 0}
    text_ = rb.report(rb.run_all(contexts, 30, 100, seed=1), left, 30)
    assert "Людей в расчёте: 5 из 6" in text_ and "| weekday_90d |" in text_ and "Надёжность" in text_
    assert not re.search(r"\b20\d\d-\d\d-\d\d\b|\bp\d+\b", text_)  # no date, no person label


def _writable_everywhere():
    """Every connection of the pool takes a write: a mode left on one of them would break the next test or request."""
    from app.core.db import SessionLocal, engine

    dbs = [SessionLocal() for _ in range(4)]  # several at once: they are different pooled connections
    try:
        for db in dbs:
            assert db.execute(text("PRAGMA query_only")).scalar() == 0
            db.execute(text("UPDATE users SET name = name WHERE 0"))
            db.rollback()
    finally:
        for db in dbs:
            db.close()
    engine.dispose()  # a fresh pool for what follows, as if nothing had happened


def test_the_session_cannot_write_inside_and_can_after(client):
    from app.core.db import SessionLocal

    with SessionLocal() as db:
        with rb.read_only(db):
            with pytest.raises(OperationalError):
                db.execute(text("UPDATE users SET name = name"))
            db.rollback()  # a commit or rollback in the middle must not lift the guard for the rest of the block
            with pytest.raises(OperationalError):
                db.execute(text("UPDATE users SET name = name"))
        db.rollback()
    _writable_everywhere()


def test_loading_leaves_the_database_as_it_was_and_writable(client, auth, monkeypatch):
    """The demo user stands in for a real one; nothing is changed by reading, and the pool is clean afterwards."""
    from app.core.db import SessionLocal

    monkeypatch.setattr("app.core.config.RESERVED_EMAILS", ())
    with SessionLocal() as db:
        snap = db.execute(text("SELECT count(*) FROM users")).scalar(), db.execute(text("SELECT count(*) FROM transactions")).scalar()
        contexts, left = rb.load_contexts(db)
        assert (db.execute(text("SELECT count(*) FROM users")).scalar(),
                db.execute(text("SELECT count(*) FROM transactions")).scalar()) == snap
    assert left["users"] >= 1 and len(contexts) + left["no_data"] + left["short"] == left["users"]
    _writable_everywhere()


def test_the_guard_is_lifted_even_when_the_work_fails(client):
    from app.core.db import SessionLocal

    with SessionLocal() as db, pytest.raises(RuntimeError), rb.read_only(db):
        raise RuntimeError("boom")
    _writable_everywhere()


def test_chronos_draws_follow_the_quantiles_without_torch(monkeypatch):
    """The comparison with Chronos-2 turns each day's quantiles into draws; the model itself is not needed for it."""
    import chronos_compare as cc

    levels = np.array(cc.LEVELS)
    q = np.tile(1000.0 * levels, (6, 1))  # a uniform 0..1000 each day
    monkeypatch.setattr(cc.ChronosFit, "_get", lambda self, days: q[:days])
    series = sm.Series(date(2026, 1, 1), date(2025, 1, 1), np.ones(365))
    days = sm.forecast_days(date(2026, 1, 1), 6)
    indep = cc.ChronosFit(series, together=False).draw(days, 4000, np.random.default_rng(1))
    comon = cc.ChronosFit(series, together=True).draw(days, 4000, np.random.default_rng(1))
    assert indep.shape == comon.shape == (4000, 6) and indep.min() >= 0
    assert indep.mean() == pytest.approx(500, rel=0.05) and comon.mean() == pytest.approx(500, rel=0.05)
    assert np.allclose(comon, comon[:, :1])  # one level for all days of a path
    assert indep.sum(axis=1).std() < comon.sum(axis=1).std() / 2  # independent days: a much narrower sum
    assert cc.ChronosFit(series, together=False).mean(days) == pytest.approx(np.full(6, 500), rel=0.02)
