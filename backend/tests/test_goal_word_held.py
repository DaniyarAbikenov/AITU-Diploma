"""Money put towards a goal «by word» (no operation) still lies on a spendable account, but it is the goal's: the daily
limit and the start of the forecast leave it out (SoT-013). Capital does not change. Synthetic data only."""
from app.insights.snapshot import Snapshot
from app.models import Goal
from app.services import goals as goal_svc
from tests.test_signals import K, T, we  # noqa: F401


def _world(we):
    we.account(name="Текущий", balance=200_000)
    we.income(T.day + 10 if T.day + 10 <= 28 else 5, 300_000)
    we.goal(1_000_000, 0, 30_000, "2027-06")
    we.db.commit()
    return we.db.query(Goal).filter_by(user_id=we.u.id).one()


def _snap(we):
    we.db.commit()
    s = Snapshot(we.db, we.u, T)
    _ = (s.sts, s.gap_pool_minor, s.word_held_minor)  # read now: a Snapshot caches on first use
    return s


def test_word_contribution_lowers_the_limit_by_share_of_days(we):
    g = _world(we)
    before = _snap(we)
    goal_svc.contribute(we.db, g, 10_000 * K, T)
    after = _snap(we)
    days = before.sts.days
    drop = before.sts.safe_daily_minor - after.sts.safe_daily_minor
    assert abs(drop - 10_000 * K // days) <= 1
    assert after.liquid_minor == before.liquid_minor  # capital: the balance itself is unchanged
    assert after.gap_pool_minor[0] == before.gap_pool_minor[0] - 10_000 * K  # the forecast starts without it
    assert ("Отложено в копилку «Магистратура»", 10_000 * K) in after.protected_items()


def test_withdrawal_by_word_returns_the_limit(we):
    g = _world(we)
    before = _snap(we)
    goal_svc.contribute(we.db, g, 10_000 * K, T)
    goal_svc.contribute(we.db, g, -10_000 * K, T)  # what a withdrawal by word records
    after = _snap(we)
    assert after.sts.safe_daily_minor == before.sts.safe_daily_minor
    assert after.gap_pool_minor == before.gap_pool_minor


def test_a_transfer_contribution_is_not_held_twice(we):
    g = _world(we)
    before = _snap(we)
    tx = we.tx(we.account(name="Накоп", kind="savings", balance=0), T, 10_000, kind="transfer_own")
    goal_svc.contribute(we.db, g, 10_000 * K, T, transaction_id=tx.id)  # booked: the balance moves, not held by word
    assert _snap(we).word_held_minor == 0
    assert before.word_held_minor == 0


def test_never_more_than_the_spendable_money(we):
    g = _world(we)
    goal_svc.contribute(we.db, g, 900_000 * K, T)
    s = _snap(we)
    assert s.word_held_minor == 200_000 * K
    assert s.gap_pool_minor[0] == 0
