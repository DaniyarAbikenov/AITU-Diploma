"""Shared registry of merchant categories (services/merchant_hints.py, SoT-016).

Invariants:
- the shared registry holds no user, amount, date or account;
- a hint is only a suggestion: until it is accepted the category and every total stay the same;
- the person's own rule, and a merchant they already categorized, win over the registry;
- one person is one vote per merchant, however it is spelled and however often they change their mind;
- below 5 full votes or below a 60 % leader there is no hint; young accounts and floods weigh less;
- transfers to people, marketplaces and banks never get a key;
- erasing a person's data or switching sharing off takes their votes out of the registry."""
import random
import string
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import inspect, select

from app.core.db import SessionLocal, engine
from app.models import MerchantRegistry, MerchantVote, Transaction, User
from app.parsers.base import ParsedRow, ParsedStatement
from app.services import analytics
from app.services import merchant_hints as mh
from app.services.imports import import_statement
from tests.conftest import API

PW = "secret-test-12"


def shop() -> str:
    """A merchant no other test uses (letters only: digits are dropped from the key)."""
    return "ИП " + "".join(random.choices(string.ascii_lowercase, k=10)).capitalize()


def person(client, days_old: int = 90):
    email = f"mh-{uuid.uuid4().hex[:10]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": PW, "name": "Т"})
    assert r.status_code == 201, r.text
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == email))
        u.created_at = datetime.now(timezone.utc) - timedelta(days=days_old)
        u.share_category_votes = True  # sharing is off by default: these tests are about people who switched it on
        db.commit()
    return {"Authorization": f"Bearer {r.cookies['session']}"}, email


def load(email: str, rows: list[tuple[int, float, str]]):
    st = ParsedStatement(bank="Kaspi Bank", account_name="Kaspi Gold", account_mask="*7001",
                         rows=[ParsedRow(date(2026, 9, d), round(a * 100), m) for d, a, m in rows],
                         period_from=date(2026, 9, 1), period_to=date(2026, 9, 30))
    with SessionLocal() as db:
        return import_statement(db, db.scalar(select(User).where(User.email == email)), st).id


def ops(client, h) -> list[dict]:
    r = client.get(f"{API}/transactions", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def op_of(client, h, merchant: str) -> dict:
    return next(t for t in ops(client, h) if t["merchant"] == merchant)


def vote(client, merchant: str, category: str, days_old: int = 90, spelling: str | None = None):
    """A person loads a statement with the merchant and sets its category by hand."""
    h, email = person(client, days_old)
    load(email, [(3, -1500, spelling or merchant)])
    t = op_of(client, h, spelling or merchant)
    r = client.patch(f"{API}/transactions/{t['id']}", headers=h, json={"category": category})
    assert r.status_code == 200, r.text
    return h, email


def registry(merchant: str) -> dict[str, tuple[int, int]]:
    with SessionLocal() as db:
        return {r.category_id: (r.weight_milli, r.voters)
                for r in db.scalars(select(MerchantRegistry).where(MerchantRegistry.key == mh.key(merchant)))}


# ---- normalization and exclusions
@pytest.mark.parametrize("a,b", [
    ("ИП Иванов", "ИП ИВАНОВ А.А."),
    ("ИП Иванов", "IP Ivanov"),
    ("ИП «Иванов»", "Иванов ип"),
    ("ТОО Кофе Бум Алматы", "KOFE BUM TOO"),
    ("Coffee Lab №12", "Кофе Лаб"),
    ("Starbucks Almaty 0057", "STARBUCKS"),
    ("Doner House (12.50 USD)", "Doner House"),
])
def test_one_merchant_written_differently_gets_one_key(a, b):
    assert mh.key(a) is not None
    assert mh.key(a) == mh.key(b)


@pytest.mark.parametrize("name", [
    "Перевод: Анна А.", "Перевод Анна А.", "Анна А.", "Иванов Иван Иванович", "Пополнение: ТОО Работодатель",
    "Снятие в банкомате", "Kaspi Магазин", "Kaspi.kz QR", "Wildberries", "Ozon", "Halyk Market", "Glovo",
    "Возврат: Magnum", "", "12345", "AB",
])
def test_people_operations_and_many_purpose_merchants_never_get_a_key(name):
    assert mh.key(name) is None


@pytest.mark.parametrize("a,b", [("Алматы Су", "ТОО «Almaty Su» филиал"), ("Tele2", "TELE2 Алматы")])
def test_a_city_or_a_digit_that_is_part_of_the_name_stays(a, b):
    assert mh.key(a) is not None and mh.key(a) == mh.key(b)
    assert mh.key("Tele2") != mh.key("Tele")


def test_every_seeded_merchant_gets_its_category():
    from app.catalog import MERCHANT_SEED

    for cat, names in MERCHANT_SEED.items():
        for n in names:
            assert mh.SEED.get(mh.key(n)) == cat, n
    assert mh.SEED[mh.key("Magnum")] == "food"  # from the keyword list, in Cyrillic too
    assert mh.key("Магнум") == mh.key("Magnum")


def test_different_merchants_keep_different_keys():
    assert mh.key("ИП Иванов") != mh.key("ИП Петров")
    assert mh.key("Кофе Бум") != mh.key("Кофе Лаб")


# ---- privacy
def test_the_shared_registry_holds_no_user_amount_or_date(client):
    cols = {c["name"] for c in inspect(engine).get_columns("merchant_registry")}
    assert cols == {"key", "category_id", "weight_milli", "voters"}
    assert not any(w in c for c in cols for w in ("user", "amount", "date", "account", "_at", "email", "merchant"))


def test_votes_carry_no_amount_and_no_raw_merchant_text(client):
    m = shop()
    vote(client, m, "cafe")
    cols = {c["name"] for c in inspect(engine).get_columns("merchant_votes")}
    assert not any(w in c for c in cols for w in ("amount", "merchant", "account", "transaction", "booked"))
    with SessionLocal() as db:
        v = db.scalar(select(MerchantVote).where(MerchantVote.key == mh.key(m)))
        assert v.key == mh.key(m) and v.key != m


# ---- thresholds and weights
def test_no_hint_below_five_votes_then_a_hint(client):
    m = shop()
    for _ in range(4):
        vote(client, m, "cafe")
    h, email = person(client)
    load(email, [(4, -900, m)])
    t = op_of(client, h, m)
    assert t["needsReview"] and t["hint"] is None
    vote(client, m, "cafe")
    t = op_of(client, h, m)
    assert t["hint"] == {"categoryId": "cafe", "share": 1.0, "basis": "people"}


def test_a_divided_merchant_gets_no_hint(client):
    m = shop()
    for c in ("cafe", "cafe", "cafe", "cafe", "food", "food", "leisure"):  # 4 of 7 = 57 %
        vote(client, m, c)
    h, email = person(client)
    load(email, [(4, -900, m)])
    assert op_of(client, h, m)["hint"] is None
    vote(client, m, "cafe")  # 5 of 8 = 62.5 %
    assert op_of(client, h, m)["hint"] == {"categoryId": "cafe", "share": 0.6, "basis": "people"}


def test_young_accounts_weigh_less(client):
    m = shop()
    for _ in range(5):
        vote(client, m, "cafe", days_old=0)
    assert registry(m)["cafe"] == (5 * mh.FULL // 4, 5)
    h, email = person(client)
    load(email, [(4, -900, m)])
    assert op_of(client, h, m)["hint"] is None  # five accounts of one day are not five people


def test_a_flood_of_votes_counts_nothing(client, monkeypatch):
    monkeypatch.setattr(mh, "DAILY_VOTES", 2)
    h, email = person(client)
    names = [shop() for _ in range(4)]
    load(email, [(i + 1, -100, n) for i, n in enumerate(names)])
    for n in names:
        client.patch(f"{API}/transactions/{op_of(client, h, n)['id']}", headers=h, json={"category": "cafe"})
    weights = [registry(n).get("cafe", (0, 0))[0] for n in names]
    assert weights[:2] == [mh.FULL, mh.FULL] and registry(names[3]) == {}


def test_one_person_is_one_vote_however_spelled_and_however_often(client):
    m = shop()
    h, email = person(client)
    load(email, [(3, -100, m), (4, -200, m.upper() + " А.А."), (5, -300, m + " Алматы")])
    for t in ops(client, h):
        client.patch(f"{API}/transactions/{t['id']}", headers=h, json={"category": "cafe"})
    assert registry(m) == {"cafe": (mh.FULL, 1)}
    client.patch(f"{API}/transactions/{op_of(client, h, m)['id']}", headers=h, json={"category": "food"})
    assert registry(m) == {"food": (mh.FULL, 1)}  # changed mind: the vote moves, it is not added
    client.patch(f"{API}/transactions/{op_of(client, h, m)['id']}", headers=h, json={"category": "other"})
    assert registry(m) == {}  # a category that cannot vote takes the vote back


def test_only_spending_from_a_statement_votes(client):
    m = shop()
    h, email = person(client)
    load(email, [(3, 5000, m)])  # money in
    client.patch(f"{API}/transactions/{op_of(client, h, m)['id']}", headers=h, json={"category": "cafe"})
    acc = client.get(f"{API}/accounts", headers=h).json()[0]["id"]
    manual = client.post(f"{API}/transactions", headers=h,
                         json={"accountId": acc, "date": "2026-09-05", "amount": -100, "merchant": m}).json()
    client.patch(f"{API}/transactions/{manual['id']}", headers=h, json={"category": "cafe"})
    assert registry(m) == {}


def test_own_categories_do_not_leave_the_account(client):
    m = shop()
    h, email = person(client)
    load(email, [(3, -100, m)])
    own = client.post(f"{API}/categories", headers=h, json={"name": "Кофе с друзьями"})
    assert own.status_code in (200, 201), own.text
    client.patch(f"{API}/transactions/{op_of(client, h, m)['id']}", headers=h, json={"category": own.json()["id"]})
    assert registry(m) == {}


# ---- a hint is a suggestion: priority and totals
def test_a_hint_changes_nothing_until_accepted(client):
    m = shop()
    for _ in range(5):
        vote(client, m, "cafe")
    h, email = person(client)
    load(email, [(4, -900, m), (5, -100, "Magnum")])
    t = op_of(client, h, m)
    assert t["categoryId"] == "other" and t["needsReview"] and t["hint"]["categoryId"] == "cafe"
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == email))
        before = analytics.months(db, u, ["2026-09"])
    # an accepted hint is an ordinary choice of the person: the category moves, and with it the totals
    r = client.post(f"{API}/transactions/{t['id']}/hint", headers=h, json={"accept": True})
    assert r.status_code == 200, r.text
    assert r.json()["categoryId"] == "cafe" and not r.json()["needsReview"] and r.json()["hint"] is None
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == email))
        after = analytics.months(db, u, ["2026-09"])
    assert before != after  # proof that the totals read the category, so before acceptance they did not see the hint
    assert registry(m)["cafe"][1] == 5  # accepting is not a vote: the registry does not feed itself
    # nor is «Применить ко всем» with the borrowed category
    assert client.post(f"{API}/transactions/bulk-categorize", headers=h,
                       json={"merchant": m, "category": "cafe"}).status_code == 200
    assert registry(m)["cafe"][1] == 5


def test_accepting_a_hint_takes_back_the_persons_earlier_vote_and_an_own_choice_votes_again(client):
    m = shop()
    for _ in range(6):
        vote(client, m, "cafe")
    h, email = person(client)
    load(email, [(4, -900, m), (5, -100, m + " Алматы")])
    first, second = [x for x in ops(client, h) if x["merchant"].startswith(m)]
    client.patch(f"{API}/transactions/{first['id']}", headers=h, json={"category": "food"})  # own choice: a vote
    assert registry(m)["food"] == (mh.FULL, 1)
    second = op_of(client, h, second["merchant"])
    assert second["hint"]["categoryId"] == "cafe"
    client.post(f"{API}/transactions/{second['id']}/hint", headers=h, json={"accept": True})
    assert "food" not in registry(m) and registry(m)["cafe"][1] == 6  # the borrowed answer replaced the own vote
    client.patch(f"{API}/transactions/{second['id']}", headers=h, json={"category": "leisure"})
    assert registry(m)["leisure"] == (mh.FULL, 1)  # a category of their own votes again


def test_the_hint_leaves_totals_alone(client):
    m = shop()
    h, email = person(client)
    load(email, [(4, -900, m)])
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == email))
        before = analytics.months(db, u, ["2026-09"])
    for _ in range(5):
        vote(client, m, "cafe")
    assert op_of(client, h, m)["hint"] is not None
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == email))
        assert analytics.months(db, u, ["2026-09"]) == before
        t = db.scalar(select(Transaction).where(Transaction.user_id == u.id, Transaction.merchant == m))
        assert t.category_id == "other" and t.category_source != "user"


def test_the_persons_rule_wins_over_the_registry(client):
    m = shop()
    for _ in range(5):
        vote(client, m, "cafe")
    h, email = person(client)
    load(email, [(4, -900, m)])
    assert client.post(f"{API}/transactions/bulk-categorize", headers=h,
                       json={"merchant": m, "category": "food"}).status_code == 200
    load(email, [(9, -400, m)])  # the next statement: the rule decides, no review, no hint
    for t in (x for x in ops(client, h) if x["merchant"] == m):
        assert t["categoryId"] == "food" and not t["needsReview"] and t["hint"] is None


def test_dismissed_hint_stays_hidden_and_the_operation_stays_in_review(client):
    m = shop()
    for _ in range(5):
        vote(client, m, "cafe")
    h, email = person(client)
    load(email, [(4, -900, m)])
    t = op_of(client, h, m)
    r = client.post(f"{API}/transactions/{t['id']}/hint", headers=h, json={"accept": False})
    assert r.status_code == 200 and r.json()["hint"] is None and r.json()["needsReview"]
    assert r.json()["categoryId"] == "other"
    load(email, [(10, -500, m)])
    assert all(x["hint"] is None for x in ops(client, h) if x["merchant"] == m)
    assert client.post(f"{API}/transactions/{t['id']}/hint", headers=h, json={"accept": True}).status_code == 409


def test_the_import_report_counts_operations_with_a_hint(client):
    m = shop()
    for _ in range(5):
        vote(client, m, "cafe")
    h, email = person(client)
    load(email, [(4, -900, m), (6, -300, m), (5, -100, shop())])
    with SessionLocal() as db:
        from app.models import ImportBatch
        from app.services.statements import report

        b = db.scalar(select(ImportBatch).join(User, User.id == ImportBatch.user_id).where(User.email == email))
        assert report(b, db=db).hinted == 2


def test_another_persons_operation_cannot_take_a_hint(client):
    m = shop()
    h, email = person(client)
    load(email, [(4, -900, m)])
    other, _ = person(client)
    t = op_of(client, h, m)
    assert client.post(f"{API}/transactions/{t['id']}/hint", headers=other, json={"accept": True}).status_code == 404


# ---- who votes, and taking votes back
def test_demo_account_does_not_vote(client, auth):
    with SessionLocal() as db:
        demo = db.scalar(select(User).where(User.email == "demo@zapas.kz"))
        assert not mh._may_vote(demo)


def test_switching_sharing_off_takes_the_votes_back(client):
    m = shop()
    h, _ = vote(client, m, "cafe")
    assert registry(m) == {"cafe": (mh.FULL, 1)}
    r = client.patch(f"{API}/me", headers=h, json={"shareCategoryVotes": False})
    assert r.status_code == 200 and r.json()["shareCategoryVotes"] is False
    assert registry(m) == {}
    client.patch(f"{API}/transactions/{op_of(client, h, m)['id']}", headers=h, json={"category": "food"})
    assert registry(m) == {}


def test_erasing_the_data_takes_the_votes_back(client):
    m = shop()
    vote(client, m, "cafe")
    h, _ = vote(client, m, "cafe")
    assert registry(m)["cafe"][1] == 2
    assert client.delete(f"{API}/me", headers=h).status_code == 200
    assert registry(m) == {"cafe": (mh.FULL, 1)}


def test_only_the_owner_writes_the_registry():
    """The registry and its normalization live in one module (SoT-016)."""
    import pathlib

    root = pathlib.Path(__file__).resolve().parents[1] / "app"
    for p in root.rglob("*.py"):
        if p.name == "merchant_hints.py" or p.parent.name == "models":
            continue
        text = p.read_text(encoding="utf-8")
        assert "MerchantRegistry" not in text, p
        assert "MerchantVote(" not in text, p


# ---- the seed: well-known merchants of Kazakhstan and the keyword list
def test_a_seeded_merchant_has_a_hint_before_anyone_voted(client):
    h, email = person(client)
    load(email, [(4, -3500, "Билайн"), (5, -9000, "АО Казахтелеком"), (6, -2000, "Магнум Алматы")])
    got = {x["merchant"]: x for x in ops(client, h)}
    assert got["Билайн"]["needsReview"] and got["Билайн"]["categoryId"] == "other"  # the dictionary did not know it
    assert got["Билайн"]["hint"] == {"categoryId": "subscriptions", "share": None, "basis": "catalog"}
    assert got["Магнум Алматы"]["hint"]["categoryId"] == "food"
    if got["АО Казахтелеком"]["needsReview"]:
        assert got["АО Казахтелеком"]["hint"]["categoryId"] == "housing"


def test_people_who_disagree_overrule_the_seed(client):
    for _ in range(4):
        vote(client, "Тоймарт", "shopping")
    h, email = person(client)
    load(email, [(4, -900, "Тоймарт")])
    assert op_of(client, h, "Тоймарт")["hint"] is None  # 4 people against the seed's 5: nobody leads with 60 %
    for _ in range(4):
        vote(client, "Тоймарт", "shopping")
    assert op_of(client, h, "Тоймарт")["hint"] == {"categoryId": "shopping", "share": 1.0, "basis": "people"}
