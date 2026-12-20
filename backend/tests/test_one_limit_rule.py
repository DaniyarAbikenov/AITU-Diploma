"""One rule, one place: «the money is short» is computed in `domain/safe_to_spend` and every consumer reads that answer.
The same scenario goes through the limit, the signals, the radar and the wording of the plan; their numbers must agree
(AGENTS.md, «Одно правило считается в одном месте»)."""
from datetime import date, timedelta

from app.domain import safe_to_spend as sts_svc
from app.insights.snapshot import Snapshot
from app.models import PlannedPayment
from app.services import gap_radar, money_plan
from tests.test_signals import K, T, w, we  # noqa: F401 (fixtures)


def _scenario(w, planned_income=True):  # noqa: F811
    """Money 20 000, a payday on the 25th and a rent on the 22nd: short before the payday; a bonus of 30 000 is planned
    for the 20th (spendable from the 21st) and closes part of it."""
    w.account(balance=20_000)
    w.income(25, 300_000)
    w.obligation(22, 60_000)
    if planned_income:
        w.db.add(PlannedPayment(user_id=w.u.id, name="Премия", amount_minor=30_000 * K, due_on=T + timedelta(days=0),
                                direction="income"))
    w.db.commit()
    return Snapshot(w.db, w.u, T)


def test_domain_helpers_are_one_arithmetic():
    due, income = [0, 5_000_00, 90_000_00, 0], [0, 0, 0, 40_000_00]
    for balance in (100_000_00, 30_000_00, 0):
        assert sts_svc.deficit(balance, due, income) == sts_svc.safe_daily(balance, sts_svc.net_by_day(due, income))[1]
        assert sts_svc.first_deficit_index(balance, due, income) == sts_svc.safe_daily(
            balance, sts_svc.net_by_day(due, income))[2]
    assert sts_svc.closing_balance(100_000_00, due, income) == 100_000_00 - 95_000_00 + 40_000_00
    assert sts_svc.net_by_day(due) == due


def test_consumers_agree_on_the_shortage(w):  # noqa: F811
    s = _scenario(w)
    st = s.sts
    assert st.balance_minor == s.limit_balance_minor == s.liquid_minor - s.limit_held_minor
    assert st.deficit_minor == sts_svc.deficit(st.balance_minor, st.due, st.incoming)
    # the signal of the first gap says the limit's own shortage
    r181 = w.sig("R181")
    assert r181.values["gap"]["value_minor"] == st.deficit_minor
    # the wording of the plan: nothing expected → the same shortage
    assert money_plan.deficit_with_expected(s, []) == st.deficit_minor
    # the radar's first stretch is the limit's run: with no windfall held, the same shortage
    radar = gap_radar.build(s)
    if st.deficit_minor and st.first_deficit_day <= st.until:
        assert radar.gap is not None and radar.gap.day == st.first_deficit_day
        assert radar.gap.shortfall_minor == st.deficit_minor


def test_r182_starts_from_the_limits_closing_money(we):  # noqa: F811
    """With a planned income in the horizon R182 starts from what the limit leaves on the last day, as R181 counts it."""
    _scenario(we)
    we.income(10, 200_000)
    s = Snapshot(we.db, we.u, T)
    assert s.sts.closing_minor == s.sts.balance_minor - sum(s.sts.due) + sum(s.sts.incoming)
    low = 300_000 * K
    got = we.sig("R182").values["afterFirst"]["value_minor"]
    assert got == s.sts.closing_minor + low


def test_r181_waits_for_the_payday_the_limit_waits_for(w):  # noqa: F811
    s = _scenario(w, planned_income=False)
    assert s.sts.next_income == date(2026, 10, 25)
    assert w.sig("R181").values["gap"]["value_minor"] == s.sts.deficit_minor
