"""Backtest tooling: the error metrics, the method registry and the rule that a forecast never sees the future."""
import sys
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pytest

EVAL = Path(__file__).resolve().parents[2] / "evaluation"
if not EVAL.exists():  # the backend image carries no evaluation/ folder
    pytest.skip("evaluation/ is not in this checkout", allow_module_level=True)
sys.path.insert(0, str(EVAL))

import backtest as bt  # noqa: E402
import metrics as M  # noqa: E402

from app.engine import montecarlo as mc  # noqa: E402
from app.engine import spend_models as sm  # noqa: E402
from app.parsers import synthetic_life as sl  # noqa: E402
from app.services.ledger import Context, Tx  # noqa: E402


def test_point_metrics():
    y, f = [10, 0, 30], [12, 1, 27]
    assert M.mae(y, f) == pytest.approx(2.0)
    assert M.wape(y, f) == pytest.approx(6 / 40)  # a day without spending does not divide by zero
    assert M.bias(y, f) == pytest.approx(0.0)
    assert np.isnan(M.wape([0, 0], [1, 1]))


def test_pinball_and_winkler():
    assert M.pinball(10, 8, 0.9) == pytest.approx(1.8)  # under the 90% quantile costs 0.9 per tenge
    assert M.pinball(10, 12, 0.9) == pytest.approx(0.2)
    assert M.pinball(10, 10, 0.5) == 0
    assert M.winkler(5, 0, 10, 0.2) == pytest.approx(10)  # inside: only the width
    assert M.winkler(12, 0, 10, 0.2) == pytest.approx(10 + 2 / 0.2 * 2)


def test_crps_of_a_sample():
    assert M.crps_sample(3.0, [3.0] * 10) == pytest.approx(0.0)
    assert M.crps_sample(0.0, [1.0]) == pytest.approx(1.0)  # a point forecast: CRPS is the absolute error
    # a wide sample around the truth costs less than a narrow one far from it
    rng = np.random.default_rng(1)
    assert M.crps_sample(0.0, rng.normal(0, 1, 2000)) < M.crps_sample(0.0, rng.normal(3, 0.1, 2000))
    # exact empirical formula against the brute force pair average
    x = rng.normal(0, 1, 50)
    brute = np.abs(x - 0.3).mean() - np.abs(x[:, None] - x[None, :]).mean() / 2
    assert M.crps_sample(0.3, x) == pytest.approx(brute)


def test_coverage_and_block_ci():
    assert M.covered([1, 5, 11], [0, 0, 0], [10, 10, 10]).tolist() == [True, True, False]
    mean, lo, hi = M.block_ci(np.full(40, -0.1))
    assert mean == pytest.approx(-0.1) and lo == pytest.approx(-0.1) and hi == pytest.approx(-0.1)
    mean, lo, hi = M.block_ci(np.random.default_rng(0).normal(0, 1, 200))
    assert lo < mean < hi and lo < 0 < hi


def _life():
    life = sl.generate("salary", date(2024, 1, 1), date(2025, 12, 31), seed=7)
    return Context(as_of=date(2025, 12, 31), balance=0, obligations=life.obligations_today(date(2025, 12, 31)),
                   incomes=[], txs=life.txs, cat_names={}, cat_fx={})


@pytest.mark.parametrize("method", list(sm.METHODS))
def test_no_look_ahead(method):
    """Changing every operation after the forecast day changes nothing in the forecast."""
    base = _life()
    t = date(2025, 6, 15)
    future = [replace(x, amount=x.amount * 7) if x.on > t else x for x in base.txs]
    future += [Tx(t + timedelta(days=k), -1e6, "food", merchant="Будущее") for k in range(1, 40)]
    a = bt.predict(bt.at(base, t), method, 90, 200, 1)
    b = bt.predict(bt.at(replace(base, txs=future), t, ), method, 90, 200, 1)
    assert np.array_equal(a[0], b[0]) and np.array_equal(a[1], b[1])


def test_registry_baseline_is_the_app_method():
    """The registered baseline draws exactly what the engine has always drawn (without the band calibration)."""
    ctx = bt.at(_life(), date(2025, 6, 15))
    assert ctx.spend_model == sm.DEFAULT == "oneoff_unc"
    ctx.spend_model, ctx.calibrate = sm.BASELINE, False
    a = mc.draw_spend(ctx, 60, 300, 42)
    b = sm.draw(sm.BASELINE, sm.series(ctx.txs, ctx.as_of), 60, 300, 42)
    assert np.allclose(a, b)


def test_engine_uses_the_chosen_method():
    ctx = bt.at(_life(), date(2025, 6, 15))
    ctx.spend_model = "naive_mean_7d"
    draws = mc.draw_spend(ctx, 10, 50, 3)
    assert np.allclose(draws, draws[0, 0]) and draws[0, 0] > 0


def test_backtest_runs_and_pools():
    person = bt.synthetic_people(1, years=0.8)[0]
    out = bt.run(person, [sm.BASELINE, "naive_mean_90d"], step=30, paths=200)
    s = bt.summarize(out[sm.BASELINE])
    assert s["origins"] >= 3
    assert 0 < s["s30_wape"] < 1 and 0 <= s["s30_cov80"] <= 1 and s["s30_width80"] > 0
    assert bt.summarize(out["naive_mean_90d"])["s30_width80"] == 0  # a constant has no band
    assert "| weekday_90d |" in bt.table({sm.BASELINE: s})
