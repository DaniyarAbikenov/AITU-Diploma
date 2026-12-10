"""Regular payments read from the history, and the forecast placing the ones outside the plan on their day."""
from datetime import date, timedelta

import numpy as np
import pytest

from app.engine import montecarlo as mc
from app.engine import recurring as rc
from app.services.ledger import Context, Ob, Tx

AS_OF = date(2026, 6, 20)


def _monthly(name, day, amount, months=7, category="credit", end=AS_OF):
    out = []
    y, m = 2025, 12
    for _ in range(months):
        d = date(y, m, day)
        if d <= end:
            out.append(Tx(d, -amount, category, merchant=name))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def test_monthly_and_yearly_payments_are_found():
    txs = _monthly("Halyk Кредит наличными", 15, 87_500) + _monthly("Алсеко ЖКУ", 12, 30_000, category="housing")
    txs += [Tx(date(2025, 3, 4), -14_900, "subscriptions", merchant="iCloud год"),
            Tx(date(2026, 3, 5), -14_900, "subscriptions", merchant="iCloud год")]
    # an everyday shop whose purchases sometimes fall a month apart is not a payment
    txs += [Tx(AS_OF - timedelta(days=i), -5_000, "food", merchant="Magnum") for i in range(0, 200, 3)]
    found = {f.merchant: f for f in rc.detect(txs, AS_OF)}
    assert set(found) == {"Halyk Кредит наличными", "Алсеко ЖКУ", "iCloud год"}
    loan = found["Halyk Кредит наличными"]
    assert (loan.day, loan.amount, loan.period) == (15, 87_500, "month")
    assert loan.next_on(AS_OF) == date(2026, 7, 15)
    assert found["iCloud год"].next_on(AS_OF) == date(2027, 3, 5)


def test_a_paid_off_instalment_is_not_projected():
    txs = _monthly("Kaspi Рассрочка — iPhone", 10, 54_300, months=4)  # Dec .. Mar
    assert rc.detect(txs, AS_OF) == []


def test_the_history_up_to_the_day_only():
    txs = _monthly("Halyk Кредит наличными", 15, 87_500, months=12)
    assert rc.detect(txs, AS_OF) == rc.detect([t for t in txs if t.on <= AS_OF], AS_OF)


def test_plan_covers_by_name_or_by_amount_and_day():
    f = rc.Found("Halyk Кредит наличными", "credit", 15, 87_500, "month", AS_OF, 6)
    assert rc.covered_by(f, [Ob("Аренда", "rent", 220_000, 1)]) is False
    assert rc.covered_by(f, [Ob("кредит наличными", "credit", 80_000, 1)])
    assert rc.covered_by(f, [Ob("Кредит", "credit", 88_000, 16)])


def test_extras_leave_on_their_day_and_the_month_total_stays():
    ctx = Context(as_of=AS_OF, balance=0, obligations=[], incomes=[], txs=[], cat_names={}, cat_fx={},
                  uncovered_fixed=87_500)
    days = [AS_OF + timedelta(days=i) for i in range(1, 366)]
    smeared = np.array([mc.uncovered_on(ctx, d) for d in days])
    ctx.recurring = [rc.Found("Halyk Кредит наличными", "credit", 15, 87_500, "month", AS_OF, 6)]
    dated = np.array([mc.uncovered_on(ctx, d) for d in days])
    assert dated.sum() == pytest.approx(87_500 * 12)
    assert smeared.sum() == pytest.approx(dated.sum())
    assert dated[days.index(date(2026, 7, 15))] == pytest.approx(87_500)
    assert dated[days.index(date(2026, 7, 14))] == 0
    # never more than the statement shows: a found payment larger than what is uncovered is scaled down
    ctx.uncovered_fixed = 40_000
    assert mc.uncovered_on(ctx, date(2026, 7, 15)) == pytest.approx(40_000)


def test_outside_plan_is_empty_when_nothing_is_uncovered():
    txs = _monthly("Halyk Кредит наличными", 15, 87_500)
    assert rc.outside_plan(txs, AS_OF, [], 0.0) == []
    assert [f.merchant for f in rc.outside_plan(txs, AS_OF, [], 87_500)] == ["Halyk Кредит наличными"]
