"""One-off large purchases: found, taken out of the background, kept as rare jumps."""
from datetime import date, timedelta

import numpy as np
import pytest

from app.engine import outliers as ol
from app.engine import spend_models as sm
from app.services.ledger import Tx

AS_OF = date(2026, 6, 1)


def _history(extra=()):
    start = AS_OF - timedelta(days=360)
    txs = [Tx(start + timedelta(days=i), -(800 + 50 * (i % 7)), "food", merchant="Magnum") for i in range(360)]
    txs += [Tx(start + timedelta(days=i), -1500, "shopping", merchant="Wildberries") for i in range(3, 360, 9)]
    return txs + list(extra)


def test_a_large_rare_purchase_is_one_off_and_a_regular_one_is_not():
    exam = Tx(AS_OF - timedelta(days=40), -120_000, "education", merchant="IELTS экзамен")
    big_food = Tx(AS_OF - timedelta(days=20), -2_000, "food", merchant="Magnum")  # large for food, but a daily merchant
    found = ol.detect(sm.series(_history([exam, big_food]), AS_OF))
    assert found == [exam]


def test_background_level_ignores_it_and_the_tail_keeps_it():
    exam = Tx(AS_OF - timedelta(days=40), -120_000, "education", merchant="IELTS экзамен")
    s = sm.series(_history([exam]), AS_OF)
    spec = sm.Spec("mean", 90, weekday=False, calendar=("none",))
    plain = sm.LevelShapeFit(s, spec)
    fit = ol.OneOffFit(s, spec, ol.Rule())
    days = sm.forecast_days(AS_OF, 30)
    assert fit.background.level < plain.level - 1000  # the exam no longer lifts the usual day
    assert fit.rate == pytest.approx(1 / (360 / 365), rel=0.01)
    draws = fit.draw(days, 20_000, np.random.default_rng(1)).sum(axis=1)
    # about one exam a year: in about 8% of the months it comes back, in full
    assert 0.05 < (draws > fit.background.mean(days).sum() + 100_000).mean() < 0.11
    dropped = ol.OneOffFit(s, spec, ol.Rule(), jumps=False)
    assert dropped.draw(days, 2000, np.random.default_rng(1)).sum(axis=1).max() < 100_000


def test_user_marks_win():
    # a purchase linked to a planned item is not everyday spending at all, so it never reaches the detector
    exam = Tx(AS_OF - timedelta(days=40), -120_000, "education", obligation=True, merchant="IELTS экзамен")
    assert ol.detect(sm.series(_history([exam]), AS_OF)) == []
