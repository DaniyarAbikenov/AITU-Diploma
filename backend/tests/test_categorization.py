from app.engine.categorization import categorize


def test_keyword_rules():
    assert categorize("Magnum Cash&Carry").category_id == "food"
    assert categorize("Kaspi Рассрочка — iPhone").category_id == "credit"
    assert categorize("Алсеко ЖКУ").category_id == "housing"
    assert categorize("ТОО «Технодом» — зарплата").category_id == "income"


def test_unknown_merchant_goes_to_review():
    c = categorize("ИП Нурлан К.")
    assert (c.category_id, c.needs_review) == ("other", True)


def test_user_rule_beats_keywords():
    c = categorize("Glovo", {"Glovo": "food"})
    assert (c.category_id, c.source, c.needs_review) == ("food", "user", False)


def test_two_spending_categories_send_the_operation_to_review_with_a_suggestion():
    c = categorize("Аптека Small")
    assert (c.category_id, c.needs_review, c.reason, c.candidates) == ("food", True, "ambiguous", ("food", "health"))


def test_an_order_set_on_purpose_is_not_a_doubt():
    for merchant, category in (("Coffee market", "cafe"), ("Отбасы банк. Пополнение депозита", "transfers"),
                               ("ТОО «Технодом» — зарплата", "income"), ("Magnum", "food")):
        c = categorize(merchant)
        assert (c.category_id, c.needs_review, c.reason) == (category, False, None), merchant


def test_an_unknown_merchant_says_why():
    assert categorize("ИП Нурлан К.").reason == "unknown"


def test_the_review_queue_shows_the_reason_and_a_decision_takes_the_operation_out(client):
    import uuid
    from datetime import date

    from app.core.db import SessionLocal
    from app.models import User
    from app.parsers.base import ParsedRow, ParsedStatement
    from app.services.imports import import_statement
    from tests.conftest import API

    email = f"rev-{uuid.uuid4().hex[:8]}@example.com"
    h = {"Authorization": f"Bearer {client.post(f'{API}/auth/register', json={'email': email, 'password': 'secret-test-12', 'name': 'Т'}).cookies['session']}"}
    rows = [ParsedRow(date(2026, 9, d), -100_000, m) for d, m in ((1, "Аптека Small"), (2, "ИП Нурлан К."),
                                                                  (3, "ИП Нурлан К."), (4, "Magnum"))]
    with SessionLocal() as db:
        batch = import_statement(db, db.query(User).filter_by(email=email).one(),
                                 ParsedStatement(bank="Kaspi Bank", account_name="Gold", rows=rows))
        assert batch.needs_review == 3
    ops = client.get(f"{API}/transactions", headers=h).json()
    queue = {t["merchant"]: (t["reviewReason"], t["reviewCandidates"]) for t in ops if t["needsReview"]}
    assert queue == {"Аптека Small": ("ambiguous", ["food", "health"]), "ИП Нурлан К.": ("unknown", [])}
    # "the category is right" keeps it and takes the operation out of the queue
    pharmacy = next(t for t in ops if t["merchant"] == "Аптека Small")
    done = client.patch(f"{API}/transactions/{pharmacy['id']}", headers=h, json={"category": "health"}).json()
    assert (done["needsReview"], done["reviewReason"], done["categoryId"]) == (False, None, "health")
    # one decision for every operation of the merchant becomes a rule for the next statements
    client.post(f"{API}/transactions/bulk-categorize", headers=h, json={"merchant": "ИП Нурлан К.", "category": "education"})
    left = [t for t in client.get(f"{API}/transactions", headers=h).json() if t["needsReview"]]
    assert left == []
    with SessionLocal() as db:
        u = db.query(User).filter_by(email=email).one()
        again = import_statement(db, u, ParsedStatement(bank="Kaspi Bank", account_name="Gold",
                                                        rows=[ParsedRow(date(2026, 10, 1), -50_000, "ИП Нурлан К.")]))
        assert again.needs_review == 0
