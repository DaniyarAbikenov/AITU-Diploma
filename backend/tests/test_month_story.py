"""«Итоги месяца» (сторис): допуск, карточки, тон и учёт просмотров."""
import re
import uuid
from datetime import date

import pytest

from app.core.db import SessionLocal
from app.models import StoryView, Transaction, User
from app.parsers.base import ParsedRow, ParsedStatement
from app.services import month_story
from app.services.imports import import_statement
from tests.conftest import API

BAD = re.compile(r"перерасход|превысил|превышен|потратили больше|плохо|опасн|красн", re.I)


def statement(month, rows, last_day=30, first_day=1, mask="*7701"):
    y, m = month
    parsed = [ParsedRow(date(y, m, d), round(a * 100), name) for d, a, name in rows]
    return ParsedStatement(bank="Kaspi Bank", account_name="Kaspi Gold", rows=parsed, account_mask=mask,
                           period_from=date(y, m, first_day), period_to=date(y, m, last_day))


def spending_rows(total=12, big=-400_000):
    rows = [(5, 600_000, "ТОО Ромашка — зарплата"), (6, big, "Аренда квартиры")]
    rows += [(7 + i, -10_000 - i * 500, "Magnum Cash&Carry") for i in range(total - 2)]
    return rows


@pytest.fixture()
def person(client):
    email = f"story-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": "secret-test-12", "name": "Т"})
    return {"Authorization": f"Bearer {r.cookies['session']}"}, email


def load(email, st):
    with SessionLocal() as db:
        import_statement(db, db.query(User).filter_by(email=email).one(), st)


def story(client, h, month="2026-09"):
    r = client.get(f"{API}/stories/month", params={"month": month}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def test_few_operations_or_low_coverage_means_no_story(client, person):
    h, email = person
    load(email, statement((2026, 9), spending_rows(total=6)))
    got = story(client, h)
    assert got["eligible"] is False and got["cards"] == [] and got["reason"] == "few_operations"
    # twelve operations, but the statement covers only the first 20 of 30 days
    email3 = f"story-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email3, "password": "secret-test-12", "name": "Т"})
    h3 = {"Authorization": f"Bearer {r.cookies['session']}"}
    load(email3, statement((2026, 9), spending_rows(), last_day=20))
    low = story(client, h3)
    assert low["eligible"] is False and low["reason"] == "low_coverage" and low["coverage"] < 0.8


def test_current_month_is_not_a_story(client, person):
    h, email = person
    load(email, statement((2026, 10), spending_rows(), last_day=31))
    assert story(client, h, "2026-10")["eligible"] is False


def test_without_a_previous_month_comparisons_are_skipped(client, person):
    h, email = person
    load(email, statement((2026, 9), spending_rows()))
    got = story(client, h)
    assert got["eligible"] is True
    keys = [c["key"] for c in got["cards"]]
    assert keys[0] == "month" and "changes" not in keys and len(keys) >= 3
    cat = next(c for c in got["cards"] if c["key"] == "category")
    assert "deltaPct" not in cat["extra"] and "прошлом месяце" not in cat["text"]


def test_with_a_previous_month_changes_are_shown(client, person):
    h, email = person
    load(email, statement((2026, 8), spending_rows(big=-300_000), last_day=31))
    load(email, statement((2026, 9), spending_rows(big=-400_000)))
    got = story(client, h)
    cards = {c["key"]: c for c in got["cards"]}
    assert "changes" in cards and cards["changes"]["unit"] == "%" and cards["changes"]["extra"]["items"]
    assert cards["category"]["extra"]["deltaPct"] > 0


def test_deficit_month_uses_calm_words(client, person):
    h, email = person
    load(email, statement((2026, 9), [(5, 100_000, "ТОО Ромашка — зарплата")]
                          + [(6 + i, -30_000, "Magnum Cash&Carry") for i in range(11)]))
    got = story(client, h)
    first = got["cards"][0]
    assert first["value"] < 0 and "Ушло чуть больше, чем пришло. Такое бывает." in first["text"]
    assert "накопления" in first["text"] or "остаток на счетах" in first["text"]
    for c in got["cards"]:
        assert not BAD.search(c["title"] + " " + c["text"]), c


def test_own_transfers_are_in_no_card(client, person):
    h, email = person
    load(email, statement((2026, 9), spending_rows()))
    with SessionLocal() as db:
        u = db.query(User).filter_by(email=email).one()
        big = db.query(Transaction).filter_by(user_id=u.id).order_by(Transaction.amount_minor).first()
        salary = db.query(Transaction).filter_by(user_id=u.id).order_by(Transaction.amount_minor.desc()).first()
        before = story(client, h)["cards"][0]["extra"]
        big.user_kind = "transfer_own"
        salary.user_kind = "transfer_own"
        db.commit()
        big_amount = -big.amount_minor // 100
    after = story(client, h)
    first = after["cards"][0]["extra"]
    assert first["income"] == before["income"] - 600_000 and first["expense"] == before["expense"] - big_amount
    biggest = next(c for c in after["cards"] if c["key"] == "biggest")
    assert biggest["value"] < 400_000 and "Аренда" not in biggest["text"]


def test_partial_coverage_names_the_date(client, person):
    h, email = person
    load(email, statement((2026, 9), spending_rows(), last_day=26))  # 26 of 30 days: 87 %
    got = story(client, h)
    assert got["eligible"] is True and "По данным до 26 сентября" in got["cards"][0]["text"]


def test_seen_is_one_row_and_completed_never_falls(client, person):
    h, email = person
    for completed in (False, True, False, False):
        assert client.post(f"{API}/stories/month/seen", json={"period": "2026-09", "completed": completed},
                           headers=h).status_code == 200
    with SessionLocal() as db:
        u = db.query(User).filter_by(email=email).one()
        rows = db.query(StoryView).filter_by(user_id=u.id).all()
        assert len(rows) == 1 and rows[0].completed is True


def test_close_without_the_end_does_not_complete(client, person):
    h, email = person
    client.post(f"{API}/stories/month/seen", json={"period": "2026-09", "completed": False}, headers=h)
    with SessionLocal() as db:
        u = db.query(User).filter_by(email=email).one()
        assert db.query(StoryView).filter_by(user_id=u.id).one().completed is False


def test_banner_follows_the_rules(client, person):
    h, email = person
    assert client.get(f"{API}/stories/banner", headers=h).json() == {"period": None}  # no data
    load(email, statement((2026, 9), spending_rows()))
    assert client.get(f"{API}/stories/banner", headers=h).json() == {"period": "2026-09"}
    client.post(f"{API}/stories/month/seen", json={"period": "2026-09", "completed": False}, headers=h)
    assert client.get(f"{API}/stories/banner", headers=h).json() == {"period": "2026-09"}  # × is not a full view
    client.post(f"{API}/stories/month/seen", json={"period": "2026-09", "completed": True}, headers=h)
    assert client.get(f"{API}/stories/banner", headers=h).json() == {"period": None}


def test_the_text_helpers():
    assert month_story.money(1_234_500) == "12 345 ₸"
    assert month_story.last_closed(date(2026, 1, 5)) == "2025-12"
