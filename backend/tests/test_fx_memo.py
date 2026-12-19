"""services/fx: rates of a day and the latest rate are read once per session, not once per operation."""
from datetime import date

from sqlalchemy import event

from app.core.db import SessionLocal, engine
from app.models import FxRateHistory
from app.services import fx


def _count(fn):
    seen: list[str] = []
    listener = lambda conn, cur, stmt, *a: seen.append(stmt)  # noqa: E731
    event.listen(engine, "before_cursor_execute", listener)
    try:
        fn()
    finally:
        event.remove(engine, "before_cursor_execute", listener)
    return len(seen)


def test_many_conversions_cost_one_query_and_give_the_same_numbers(client):
    with SessionLocal() as db:
        db.add_all([FxRateHistory(currency="ZZZ", rate_date=date(2026, 1, d), rate=400 + d) for d in (1, 10, 20)])
        db.commit()
        days = [date(2026, 1, d) for d in range(1, 31)] * 20
        want = {d: (None if d < date(2026, 1, 1) else 400 + max(x for x in (1, 10, 20) if x <= d.day)) for d in days}
        got = {}
        n = _count(lambda: got.update({d: fx.rate_on(db, "ZZZ", d) for d in days}))
        assert got == want and n == 1
        assert fx.rate_on(db, "ZZZ", date(2025, 12, 31)) is None  # history does not reach back


def test_a_new_rate_in_the_same_session_is_seen(client):
    with SessionLocal() as db:
        db.add(FxRateHistory(currency="YYY", rate_date=date(2026, 2, 1), rate=10.0))
        db.flush()
        assert fx.rate_on(db, "YYY", date(2026, 2, 5)) == 10.0
        db.add(FxRateHistory(currency="YYY", rate_date=date(2026, 2, 3), rate=12.0))
        db.flush()
        assert fx.rate_on(db, "YYY", date(2026, 2, 5)) == 12.0
        db.rollback()
