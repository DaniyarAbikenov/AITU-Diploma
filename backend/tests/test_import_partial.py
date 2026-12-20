"""A statement with bad rows (DP-22): the good rows go in, each bad one is named in the import report."""
import uuid
from datetime import date

from app.core.db import SessionLocal
from app.models import ImportBatch, Transaction, User
from app.parsers.base import ParsedRow, ParsedStatement
from app.services.imports import import_statement
from app.services.statements import report
from tests.conftest import API


def test_bad_rows_are_skipped_and_named_the_rest_is_imported(client):
    email = f"part-{uuid.uuid4().hex[:8]}@example.com"
    client.post(f"{API}/auth/register", json={"email": email, "password": "secret-test-12", "name": "Т"})
    rows = [
        ParsedRow(date(2026, 9, 1), -5_000_00, "Magnum"),
        ParsedRow(date(2026, 9, 2), 0, "Пустая строка"),
        ParsedRow(date(1970, 1, 1), -1_000_00, "Сбой даты"),
        ParsedRow(date(2026, 9, 3), -10**17, "Сбой суммы"),
        ParsedRow(date(2026, 9, 4), -2_000_00, "Kaspi", currency="??"),
        ParsedRow(date(2026, 9, 5), -3_000_00, ""),
        ParsedRow(date(2026, 9, 6), 100_000_00, "Зарплата"),
    ]
    st = ParsedStatement(bank="Kaspi Bank", account_name="Gold", rows=rows, warnings=["Сумма операций не сходится"])
    with SessionLocal() as db:
        u = db.query(User).filter_by(email=email).one()
        batch = import_statement(db, u, st)
        out = report(batch, st.warnings, db)
        assert (out.parsed, out.skipped, out.duplicates, out.status) == (3, 4, 0, "done")
        assert out.warnings[0] == "Сумма операций не сходится"  # the parser's own warnings stay first
        assert [w.split(":")[0] for w in out.warnings[1:]] == [
            "Строка 2 (2026-09-02)", "Строка 3 (1970-01-01)", "Строка 4 (2026-09-03)", "Строка 5 (2026-09-04)"]
        assert "нулевая сумма" in out.warnings[1] and "вне допустимых границ" in out.warnings[3]
        names = {t.merchant for t in db.query(Transaction).filter_by(user_id=u.id)}
        assert names == {"Magnum", "Без описания", "Зарплата"}
        # the report is kept with the import, and a second load of the same statement adds nothing
        again = import_statement(db, u, ParsedStatement(bank="Kaspi Bank", account_name="Gold", rows=rows))
        assert (again.parsed, again.duplicates, again.skipped) == (0, 3, 4)
        kept = db.get(ImportBatch, batch.id)
        assert kept.skipped == 4 and len(kept.warnings) == 5
        assert report(kept, None, db).warnings == kept.warnings
