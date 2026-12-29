"""Server Safe-to-Spend against the control example of the spec (same as frontend/src/lib/safe-to-spend.test.ts)."""
from datetime import date
from fractions import Fraction

from app.domain.safe_to_spend import Payment, compute, safe_daily


def test_control_example():
    due = [0, 90_000_00] + [0] * 8
    assert safe_daily(100_000_00, due)[:2] == (1_000_00, 0)
    due = [0, 110_000_00] + [0] * 8
    daily, deficit, first = safe_daily(100_000_00, due)
    assert (daily, deficit, first) == (0, 10_000_00, 1)


def test_horizon_two_payouts_rules_and_overdue_one_off():
    r = compute(date(2026, 11, 21), 100_000_00, [1], [(22, 90_000_00, "Аренда", "ob_1", None, None)])
    assert (r.days, r.until, r.safe_daily_minor) == (10, date(2026, 11, 30), 1_000_00)
    r = compute(date(2026, 11, 8), 120_000_00, [5, 20], [])
    assert r.until == date(2026, 11, 19) and r.safe_daily_minor == 10_000_00
    r = compute(date(2026, 11, 30), 400_000_00, [], [(30, 1, "Питание", "ob_2", None, {"2026-11": 150_000_00})])
    assert r.committed_minor == 150_000_00
    r = compute(date(2026, 11, 21), 10_000_00, [1], [], [Payment(date(2026, 11, 1), 20_000_00, "Взнос")])
    assert r.deficit_minor == 10_000_00 and r.first_deficit_day == date(2026, 11, 21)


def test_the_limit_is_fixed_by_the_days_before_a_planned_income_and_the_parts_add_up():
    """27 232,80 on hand on 29 Dec, 4 620 a day of needs, 110 522,40 of payments on 10 Jan, a bonus on 31 Dec that comes
    after the tight days; the payout is 19 Jan. The tight day is the 3rd (31 Dec), as free money ÷ 3, not «left ÷ 22»."""
    today = date(2026, 12, 29)
    r = compute(today, 27_232_80, [20], [(10, 110_522_40, "Платежи", "ob_1", None, None)],
                needs=lambda d: Fraction(4_620_00), incoming=[(date(2026, 12, 31), 400_000_00)])
    assert r.days == 22 and r.tight_day == 3
    assert r.safe_daily_minor == 4_457_00
    assert (r.tight_payments_minor, r.tight_needs_minor, r.tight_income_minor) == (0, 13_860_00, 0)
    assert 27_232_80 - r.tight_payments_minor - r.tight_needs_minor + r.tight_income_minor == r.tight_left_minor
    assert r.tight_left_minor // r.tight_day // 100 * 100 == r.safe_daily_minor
    # the bonus is what covers the payment on 10 Jan: without it the money is short
    assert compute(today, 27_232_80, [20], [(10, 110_522_40, "Платежи", "ob_1", None, None)],
                   needs=lambda d: Fraction(4_620_00)).deficit_minor > 0
