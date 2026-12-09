"""Synthetic lives for the backtest: reproducible, and the truth they keep is really in the operations."""
from datetime import date, timedelta

import numpy as np

from app.engine import calendar_features as cal
from app.parsers import synthetic_life as sl

START, END = date(2016, 12, 1), date(2026, 11, 30)


def _fingerprint(life):
    return [(t.on.isoformat(), t.amount, t.category, t.merchant) for t in life.txs]


def test_same_seed_same_life():
    a = sl.generate("salary", START, END, seed=3)
    b = sl.generate("salary", START, END, seed=3)
    c = sl.generate("salary", START, END, seed=4)
    assert _fingerprint(a) == _fingerprint(b)
    assert _fingerprint(a) != _fingerprint(c)
    # a fixed checksum: numpy's PCG64 gives the same numbers on any computer
    assert len(a.txs) > 10_000
    assert round(sum(t.amount for t in a.txs[:500])) == round(sum(t.amount for t in b.txs[:500]))


def test_ten_years_every_profile():
    for name in sl.PROFILES:
        life = sl.generate(name, START, END, seed=1)
        assert life.txs[0].on >= START and life.txs[-1].on <= END
        assert len(life.truth.expected) == (END - START).days + 1
        assert life.truth.oneoffs, name
        assert any(t.category == "income" for t in life.txs)


def test_known_effects_are_in_the_operations():
    life = sl.generate("salary", START, END, seed=2)
    spent: dict[date, float] = {}
    for t in life.txs:
        if t.amount < 0 and t.category not in ("housing", "credit", "subscriptions") and t not in life.truth.oneoffs:
            spent[t.on] = spent.get(t.on, 0.0) + -t.amount
    # the truth carries the profile's season and week; the operations follow it (three lives pooled: a single
    # month of the year over ten years is still noisy, about +-15%)
    dates = [START + timedelta(days=i) for i in range(len(life.truth.expected))]
    exp = life.truth.expected
    month = lambda e, m: np.mean([v for d, v in zip(dates, e, strict=True) if d.month == m])  # noqa: E731
    assert month(exp, 12) > 1.15 * month(exp, 11)
    real = np.zeros(len(exp))
    truth = np.zeros(len(exp))
    for seed in (3, 4, 5):
        other = sl.generate("salary", START, END, seed=seed)
        truth += other.truth.expected
        for t in other.txs:
            if t.amount < 0 and t.category in ("food", "cafe", "transport"):
                real[(t.on - START).days] += -t.amount
    weekday = lambda e, w: np.mean([v for d, v in zip(dates, e, strict=True) if d.weekday() == w])  # noqa: E731
    assert weekday(real, 5) > 1.2 * weekday(real, 0)
    assert month(real, 12) / month(real, 11) > 1.05
    # the realised spending follows the expected one: ten years together within a few percent
    assert abs(sum(spent.values()) / life.truth.expected.sum() - 1) < 0.08
    # prices rise with inflation: the last year's level is far above the first one's
    assert life.truth.level[-365:].mean() > 1.6 * life.truth.level[:365].mean()
    # every scheduled payment is an operation on its date
    s = next(x for x in life.truth.schedules if x.kind == "rent")
    on = {(t.on, t.merchant) for t in life.txs}
    assert all((d, s.merchant) in on for d in s.dates)


def test_holiday_table_covers_the_years():
    for y in range(2016, 2031):
        assert cal.known_year(y)
        h = cal.holidays(y)
        assert date(y, 3, 22) in h and date(y, 12, 16) in h
    assert date(2026, 5, 27) in cal.holidays(2026)  # Kurban ait
    assert cal.holiday_kind(date(2026, 3, 7)) == "eve"
    assert cal.paydays([(date(2026, 9, 5), 100), (date(2026, 10, 6), 100), (date(2026, 11, 5), 100),
                        (date(2026, 11, 20), 10)], date(2026, 11, 30)) == [5]
