"""Loan and housing payments that the obligations do not stand for must still leave the forecast balance."""
from datetime import date

from app.domain import montecarlo as mc
from app.domain.context import Context, Ob, Tx, uncovered_fixed

AS_OF = date(2026, 12, 8)


def ctx(obligations, payments, category="credit", extra=0.0):
    txs = [Tx(date(2026, 8, 1), -1, "food")] + [Tx(on, -amount, category, extra=extra and min(extra, amount)) for on, amount in payments]
    return Context(as_of=AS_OF, balance=1_000_000, obligations=obligations, incomes=[], txs=txs, cat_names={}, cat_fx={})


MONTHLY = [(date(2026, 9, 7), 40_000), (date(2026, 10, 7), 90_000), (date(2026, 11, 7), 130_000)]


def test_the_median_month_minus_the_entered_instalment_is_added():
    c = ctx([Ob("Рассрочка", "installment", 30_000, 7)], MONTHLY)
    assert uncovered_fixed(c) == 90_000 - 30_000


def test_early_repayment_parts_are_not_a_monthly_payment():
    # every month's payment was read as early (the instalment was entered later): none of it is a regular extra
    c = ctx([Ob("Рассрочка", "installment", 30_000, 7)], MONTHLY, extra=10**9)
    assert uncovered_fixed(c) == 0


def test_a_single_early_repayment_is_not_a_monthly_payment():
    assert uncovered_fixed(ctx([], [(date(2026, 10, 7), 500_000)])) == 0


def test_entered_obligations_that_cover_the_statement_add_nothing():
    assert uncovered_fixed(ctx([Ob("Аренда", "rent", 150_000, 1)], MONTHLY, "housing")) == 0


def test_the_balance_paths_lose_it_day_by_day():
    c = ctx([], MONTHLY)
    c.uncovered_fixed = 36_500
    assert mc.simulate(c, 10, 5, seed=1)[0, 10] == 1_000_000 - 10 * 36_500 * 12 / 365
