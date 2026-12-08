from datetime import date

from app.services.goals import projection


def test_tiny_contribution_to_a_big_goal_does_not_overflow_the_calendar():
    p = projection(150_000_000, 0, 1, "2030-01", date(2026, 12, 8))
    assert p == projection(150_000_000, 0, 0, "2030-01", date(2026, 12, 8))
    assert not p["onTrack"]
