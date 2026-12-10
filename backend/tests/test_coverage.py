"""Periods without statements (DP-23): the holes between statements of an account are named, quiet stretches of a
current account are pointed out, and a short history is said to be short."""
import uuid
from datetime import date

from app.core.db import SessionLocal
from app.models import User
from app.parsers.base import ParsedRow, ParsedStatement
from app.services.coverage import Span, holes, merge
from app.services.imports import import_statement
from tests.conftest import API


def st(start, end, days, mask="*5501"):
    rows = [ParsedRow(d, -1_000_00, "Magnum") for d in days]
    return ParsedStatement(bank="Kaspi Bank", account_name="Gold", rows=rows, account_mask=mask,
                           period_from=start, period_to=end)


def test_periods_merge_across_month_borders_and_holes_are_counted():
    periods = merge([Span(date(2026, 7, 1), date(2026, 7, 31)), Span(date(2026, 6, 1), date(2026, 6, 30)),
                     Span(date(2026, 9, 1), date(2026, 9, 30)), Span(date(2026, 9, 10), date(2026, 9, 20))])
    assert [(p.start.isoformat(), p.end.isoformat()) for p in periods] == [("2026-06-01", "2026-07-31"),
                                                                         ("2026-09-01", "2026-09-30")]
    assert [(h.start.isoformat(), h.days) for h in holes(periods)] == [("2026-08-01", 31)]
    assert holes(merge([Span(date(2026, 6, 1), date(2026, 6, 29)), Span(date(2026, 7, 1), date(2026, 7, 5))])) == []


def test_the_screen_gets_the_gaps_of_each_account(client):
    email = f"cov-{uuid.uuid4().hex[:8]}@example.com"
    h = {"Authorization": f"Bearer {client.post(f'{API}/auth/register', json={'email': email, 'password': 'secret-test-12', 'name': 'Т'}).cookies['session']}"}
    assert client.get(f"{API}/coverage", headers=h).json() == {"accounts": [], "historyDays": 0, "needDays": 90,
                                                               "enough": False}
    with SessionLocal() as db:
        u = db.query(User).filter_by(email=email).one()
        import_statement(db, u, st(date(2026, 6, 1), date(2026, 6, 30), [date(2026, 6, d) for d in (2, 10, 20, 29)]))
        # August is missing; September has operations only in its first days
        import_statement(db, u, st(date(2026, 9, 1), date(2026, 10, 15), [date(2026, 9, 1), date(2026, 9, 3)]))
    got = client.get(f"{API}/coverage", headers=h).json()
    acc = got["accounts"][0]
    assert (acc["coveredFrom"], acc["coveredTo"], acc["coveredDays"], acc["daysSinceLast"]) == (
        "2026-06-01", "2026-10-15", 30 + 45, 5)
    assert acc["gaps"] == [{"start": "2026-07-01", "end": "2026-08-31", "days": 62}]
    assert acc["quiet"] == [{"start": "2026-09-04", "end": "2026-10-15", "days": 42}]
    assert (got["historyDays"], got["enough"]) == (75, False)
