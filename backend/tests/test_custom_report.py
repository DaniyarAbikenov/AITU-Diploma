"""«Свой отчёт»: the same sums as the month totals, by category, recipient or account, by month or week. Today is 2026-10-20."""
from tests.conftest import API
from tests.test_path import h  # noqa: F401 (fixture)


def setup(client, h):
    a = client.post(f"{API}/accounts", headers=h, json={"bank": "Kaspi", "name": "Карта", "kind": "current",
                                                        "balance": 900_000, "balanceAsOf": "2026-10-19"}).json()["id"]
    b = client.post(f"{API}/accounts", headers=h, json={"bank": "Halyk", "name": "Халык", "kind": "current",
                                                        "balance": 100_000, "balanceAsOf": "2026-10-19"}).json()["id"]

    def op(acc, day, amount, merchant, category):
        r = client.post(f"{API}/transactions", headers=h, json={"accountId": acc, "date": day, "amount": amount,
                                                                "merchant": merchant, "category": category})
        assert r.status_code == 201, r.text

    op(a, "2026-08-05", -90_000, "Magnum", "food")
    op(a, "2026-09-05", -80_000, "Magnum", "food")
    op(a, "2026-09-07", -10_000, "Dodo Pizza", "cafe")
    op(b, "2026-09-20", -5_000, "Yandex Go", "transport")
    op(a, "2026-09-25", 500_000, "ТОО Технодом", "income")
    return a, b


def report(client, h, **q):
    r = client.get(f"{API}/reports/custom", headers=h, params=q)
    assert r.status_code == 200, r.text
    return r.json()


def test_spending_by_category_and_month_matches_the_month_totals(client, h):
    setup(client, h)
    d = report(client, h, **{"from": "2026-08-01", "to": "2026-09-30", "measure": "expense", "group": "category",
                             "split": "month"})
    assert d["buckets"] == ["2026-08", "2026-09"]
    rows = {r["name"]: r for r in d["rows"]}
    assert rows["Продукты"]["values"] == [90_000, 80_000] and rows["Продукты"]["total"] == 170_000
    assert d["totals"] == [90_000, 95_000] and d["total"] == 185_000
    assert [r["total"] for r in d["rows"]] == sorted((r["total"] for r in d["rows"]), reverse=True)
    month = client.get(f"{API}/dashboard/summary", headers=h, params={"month": "2026-09"}).json()
    assert d["totals"][1] == month["expense"] and d["totals"][0] == client.get(
        f"{API}/dashboard/summary", headers=h, params={"month": "2026-08"}).json()["expense"]


def test_income_by_account_and_by_week_buckets(client, h):
    a, _ = setup(client, h)
    d = report(client, h, **{"from": "2026-09-21", "to": "2026-10-04", "measure": "income", "group": "account",
                             "split": "week"})
    assert d["buckets"] == ["2026-09-21", "2026-09-28"]
    assert [(r["name"], r["values"]) for r in d["rows"]] == [("Карта", [500_000, 0])]


def test_count_account_filter_minimum_and_needs(client, h):
    a, b = setup(client, h)
    base = {"from": "2026-08-01", "to": "2026-09-30", "split": "month"}
    cnt = report(client, h, **base, measure="count", group="merchant")
    assert cnt["rows"][0]["name"] == "Magnum" and cnt["rows"][0]["total"] == 2
    only_b = report(client, h, **base, measure="expense", group="category", accountId=b)
    assert [r["name"] for r in only_b["rows"]] == ["Транспорт"]
    big = report(client, h, **base, measure="expense", group="category", minAmount=50_000)
    assert [r["name"] for r in big["rows"]] == ["Продукты"]
    no_needs = report(client, h, **base, measure="expense", group="category", withoutNeeds=True)
    assert [r["name"] for r in no_needs["rows"]] == ["Кафе и доставка"]  # food and transport are needs by default


def test_long_or_backwards_period_is_refused_and_other_people_are_invisible(client, h):
    setup(client, h)
    r = client.get(f"{API}/reports/custom", headers=h, params={"from": "2025-01-01", "to": "2026-10-01"})
    assert r.status_code == 422
    r = client.get(f"{API}/reports/custom", headers=h, params={"from": "2026-10-02", "to": "2026-10-01"})
    assert r.status_code == 422
    r = client.get(f"{API}/reports/custom", params={"from": "2026-10-01", "to": "2026-10-02"})
    assert r.status_code in (401, 403)
