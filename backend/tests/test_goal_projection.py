from datetime import date

from app.services.goals import reach


def test_tiny_contribution_to_a_big_goal_does_not_overflow_the_calendar():
    p = reach(150_000_000_00, 0, 100, "2030-01", date(2026, 12, 8))
    assert p == reach(150_000_000_00, 0, 0, "2030-01", date(2026, 12, 8))
    assert p["eta_month"] is None and not p["on_track"]
