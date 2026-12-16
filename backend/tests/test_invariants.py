"""Financial invariants and reference cases (DP-31, sprint 3).

A reference case is a small synthetic month whose totals were counted by hand (in the comments). The invariants are
checked on it after every kind of change, and on random operations against an independent count:
- income and spending of a month equal the hand-counted reference;
- spending by category adds up to the total spending;
- a move between own accounts changes neither income nor spending;
- importing the same statement again changes nothing;
- an instalment repayment is spending once: linking it to the obligation does not add it a second time;
- a change of type or category, a cancellation and a deletion show in the totals at once;
- the balance of an account is its checkpoint plus the manual operations after it."""
import random
import uuid
from datetime import date

import pytest

from app.core.db import SessionLocal
from app.models import Transaction, User
from app.parsers.base import ParsedRow, ParsedStatement
from app.services import analytics
from app.services.imports import import_statement
from tests.conftest import API
from tests.test_fx import rates  # noqa: F401 (fixture: USD 450 on 2026-10-01, 470 today)

SEPT = "2026-09"

# The reference month: (day, tenge, description). Hand count, before any change:
#   income   = 500 000 (salary) + 3 000 (the Glovo refund, an incoming amount by default)        = 503 000
#   spending = 150 000 + 12 345.50 + 30 000 + 8 000 + 2 500                                        = 202 845.50
#   by category: housing 150 000, food 12 345.50, credit 30 000, cafe 8 000, other 2 500
REFERENCE = [
    (5, 500_000, "ТОО Ромашка — зарплата"),
    (6, -150_000, "Аренда квартиры"),
    (7, -12_345.50, "Magnum Cash&Carry"),
    (10, -30_000, "Kaspi Рассрочка — iPhone"),
    (15, -8_000, "Glovo"),
    (20, 3_000, "Glovo"),
    (25, -2_500, "ИП Нурлан К."),
]


def statement(rows=REFERENCE, month=(2026, 9), mask="*4401") -> ParsedStatement:
    y, m = month
    parsed = [ParsedRow(date(y, m, d), round(a * 100), name) for d, a, name in rows]
    return ParsedStatement(bank="Kaspi Bank", account_name="Kaspi Gold", rows=parsed, account_mask=mask,
                           period_from=date(y, m, 1), period_to=date(y, m, 30))


@pytest.fixture()
def person(client):
    email = f"inv-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": "secret-test-12", "name": "Т"})
    return {"Authorization": f"Bearer {r.cookies['session']}"}, email


def load(email: str, st: ParsedStatement) -> None:
    with SessionLocal() as db:
        import_statement(db, db.query(User).filter_by(email=email).one(), st)


def summary(client, h, month=SEPT) -> dict:
    r = client.get(f"{API}/dashboard/summary", headers=h, params={"month": month})
    assert r.status_code == 200, r.text
    s = r.json()
    # spending by category always adds up to the total; net is income minus spending
    assert round(sum(c["amount"] for c in s["topCategories"]), 2) == s["expense"]
    assert round(s["income"] - s["expense"], 2) == s["net"]
    return s


def cats(s: dict) -> dict[str, float]:
    return {c["categoryId"]: c["amount"] for c in s["topCategories"] if c["amount"]}


def ops(client, h) -> dict[str, dict]:
    return {t["merchant"] + "|" + str(t["amount"]): t for t in client.get(f"{API}/transactions", headers=h).json()}


def test_the_reference_month_matches_the_hand_count(client, person):
    h, email = person
    load(email, statement())
    s = summary(client, h)
    assert (s["income"], s["expense"]) == (503_000, 202_845.5)
    assert cats(s) == {"housing": 150_000, "food": 12_345.5, "credit": 30_000, "cafe": 8_000, "other": 2_500}
    # the month after has nothing, and the previous month of October is this one
    assert summary(client, h, "2026-10")["prevExpense"] == 202_845.5
    assert summary(client, h, "2026-10")["prevIncome"] == 503_000


def test_importing_the_same_statement_again_changes_nothing(client, person):
    h, email = person
    load(email, statement())
    before, count = summary(client, h), len(ops(client, h))
    load(email, statement())
    load(email, statement(REFERENCE[:3]))  # a shorter statement of the same days is already in
    assert summary(client, h) == before
    assert len(ops(client, h)) == count


def test_moves_between_own_accounts_are_neither_income_nor_spending(client, person):
    h, email = person
    load(email, statement())
    before = summary(client, h)
    card = client.post(f"{API}/accounts", headers=h, json={"bank": "K", "name": "Карта", "kind": "current",
                                                           "balance": 400_000, "balanceAsOf": "2026-09-01"}).json()
    # a deposit with no mark; a «накопительный» account would count the top-up (test_goal_accounts)
    savings = client.post(f"{API}/accounts", headers=h, json={"bank": "K", "name": "Копилка", "kind": "deposit",
                                                              "balance": 0}).json()
    r = client.post(f"{API}/transfers", headers=h, json={"fromAccountId": card["id"], "toAccountId": savings["id"],
                                                         "amount": 100_000, "date": "2026-09-12",
                                                         "requestId": uuid.uuid4().hex})
    assert r.status_code == 201, r.text
    assert summary(client, h) == before
    # an operation marked by the user as a move between own accounts leaves the totals too
    rent = ops(client, h)["Аренда квартиры|-150000"]
    client.patch(f"{API}/transactions/{rent['id']}/kind", headers=h, json={"kind": "transfer_own"})
    s = summary(client, h)
    assert s["expense"] == before["expense"] - 150_000 and "housing" not in cats(s)


def test_a_change_of_type_category_or_a_cancellation_shows_in_the_totals(client, person):
    h, email = person
    load(email, statement())
    seen = ops(client, h)
    # the incoming Glovo amount is a refund: as spending it lowers the cafe and leaves the income
    client.patch(f"{API}/transactions/{seen['Glovo|3000']['id']}/kind", headers=h, json={"kind": "expense"})
    s = summary(client, h)
    assert (s["income"], s["expense"], cats(s)["cafe"]) == (500_000, 199_845.5, 5_000)
    # another category moves the amount, the total stays
    client.patch(f"{API}/transactions/{seen['ИП Нурлан К.|-2500']['id']}", headers=h, json={"category": "food"})
    s = summary(client, h)
    assert (s["expense"], cats(s)["food"], cats(s).get("other")) == (199_845.5, 14_845.5, None)
    # a cancelled operation leaves every total, a restored one comes back
    magnum = seen["Magnum Cash&Carry|-12345.5"]["id"]
    client.post(f"{API}/transactions/{magnum}/void", headers=h)
    assert summary(client, h)["expense"] == 187_500
    client.post(f"{API}/transactions/{magnum}/restore", headers=h)
    assert summary(client, h)["expense"] == 199_845.5
    # an imported amount corrected by the user: the correction counts, not the original
    client.patch(f"{API}/transactions/{seen['Аренда квартиры|-150000']['id']}", headers=h, json={"amount": -140_000})
    assert summary(client, h)["expense"] == 189_845.5
    # a manual operation counts while it exists
    card = client.get(f"{API}/accounts", headers=h).json()[0]
    manual = client.post(f"{API}/transactions", headers=h, json={"accountId": card["id"], "date": "2026-09-28",
                                                                 "amount": -1_000, "merchant": "Рынок"}).json()
    assert summary(client, h)["expense"] == 190_845.5
    assert client.delete(f"{API}/transactions/{manual['id']}", headers=h).status_code == 200
    assert summary(client, h)["expense"] == 189_845.5


def test_an_instalment_repayment_is_spending_once(client, person):
    h, email = person
    load(email, statement())
    before = summary(client, h)
    ob = client.post(f"{API}/obligations", headers=h, json={"name": "Рассрочка iPhone", "kind": "installment",
                                                            "amount": 30_000, "dayOfMonth": 10}).json()
    linked = client.post(f"{API}/obligations/{ob['id']}/match-rules", headers=h, json={"pattern": "рассрочка*iphone"})
    assert linked.status_code == 201, linked.text
    assert linked.json()["leftByMonth"][SEPT] == 0  # the month's payment is paid by the operation
    assert summary(client, h) == before  # and the operation is still counted once


def test_foreign_operations_count_in_tenge_at_the_rate_of_their_day(client, person, rates):  # noqa: F811
    h, _ = person
    usd = client.post(f"{API}/accounts", headers=h, json={"bank": "K", "name": "USD", "kind": "current",
                                                          "currency": "USD", "balance": 100}).json()
    client.post(f"{API}/transactions", headers=h, json={"accountId": usd["id"], "date": "2026-10-02", "amount": -10,
                                                        "merchant": "Netflix", "category": "subscriptions"})
    s = summary(client, h, "2026-10")
    assert (s["expense"], cats(s)) == (4_500, {"subscriptions": 4_500})  # 10 $ x 450 on 2 October, not 10 ₸


def test_the_balance_is_the_checkpoint_plus_the_operations_after_it(client, person):
    h, _ = person
    cash = client.post(f"{API}/accounts", headers=h, json={"bank": "Наличные", "name": "Кошелёк", "kind": "cash"}).json()
    client.post(f"{API}/accounts/{cash['id']}/checkpoints", headers=h, json={"balance": 20_000, "asOf": "2026-10-01"})
    made = []
    for day, amount in (("2026-09-30", -700), ("2026-10-05", -1_000), ("2026-10-10", 500), ("2026-10-12", -2_000)):
        made.append(client.post(f"{API}/transactions", headers=h, json={"accountId": cash["id"], "date": day,
                                                                        "amount": amount, "merchant": "Рынок"}).json())
    client.post(f"{API}/transactions/{made[-1]['id']}/void", headers=h)

    def current():
        return next(a for a in client.get(f"{API}/accounts", headers=h).json() if a["id"] == cash["id"])["currentBalance"]

    assert current() == 20_000 - 1_000 + 500  # before the checkpoint and cancelled: not counted
    client.post(f"{API}/transactions/{made[-1]['id']}/restore", headers=h)
    assert current() == 17_500


@pytest.mark.parametrize("seed", range(6))
def test_random_months_agree_with_an_independent_count(client, person, seed):
    """Property check: random operations of one account, counted by hand here and by the app."""
    h, email = person
    rng = random.Random(seed)
    names = ["Magnum", "Glovo", "Аптека", "Технодом", "ИП Кто-то", "Аренда", "Yandex Go", "Зарплата"]
    rows = [(rng.randint(1, 30), rng.choice([-1, -1, -1, 1]) * rng.randint(1, 5_000_000) / 100, rng.choice(names))
            for _ in range(rng.randint(5, 40))]
    load(email, statement(rows))
    income = sum(round(a * 100) for _, a, _ in rows if a > 0)
    spend = -sum(round(a * 100) for _, a, _ in rows if a < 0)
    s = summary(client, h)
    assert (round(s["income"] * 100), round(s["expense"] * 100)) == (income, spend)
    # the same through the service, in minor units: categories add up exactly, with no rounding
    with SessionLocal() as db:
        u = db.query(User).filter_by(email=email).one()
        m = analytics.month(db, u, SEPT)
        assert (m.income, m.expense, sum(m.by_category.values()), m.unpriced) == (income, spend, spend, 0)
        # every operation is in exactly one of income and spending
        n = db.query(Transaction).filter_by(user_id=u.id).count()
        assert n == len(rows)
