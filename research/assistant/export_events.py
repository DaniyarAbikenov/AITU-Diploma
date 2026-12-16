"""Aggregates of the savings-stream events for the diploma (spec of the proactive savings, section 5.3).

Read-only. Takes only people who gave the processing consent; prints no e-mails, names, texts or operation names:
a person is a random id that changes on every run, amounts are summed per type.

    DATABASE_URL=... python research/assistant/export_events.py > events.csv
"""
import csv
import secrets
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from sqlalchemy import select  # noqa: E402

from app.core.db import SessionLocal  # noqa: E402
from app.models import AssistantEvent, User  # noqa: E402


def main() -> None:
    with SessionLocal() as db:
        rows = db.execute(select(AssistantEvent).join(User, User.id == AssistantEvent.user_id)
                          .where(User.consent_at.is_not(None)).order_by(AssistantEvent.at)).scalars().all()
    ids: dict[int, str] = defaultdict(lambda: secrets.token_hex(4))
    total: dict[tuple, list] = defaultdict(lambda: [0, 0])
    for e in rows:
        year, week, _ = e.at.isocalendar()
        cell = total[(ids[e.user_id], f"{year}-{week:02d}", e.type)]
        cell[0] += 1
        cell[1] += e.amount_minor or 0
    out = csv.writer(sys.stdout)
    out.writerow(["person", "week", "event", "count", "amount_tenge"])
    for (person, week, kind), (count, amount) in sorted(total.items()):
        out.writerow([person, week, kind, count, amount / 100])


if __name__ == "__main__":
    main()
