"""The ready-made shocks of «что если»: the dollar +20%, inflation +5 points, three months with no income.

The macro figures stay out of the forecast itself (evaluation/results/2026-12-23-macro-gain-real.md); they are only
shocks, each recomputing the lowest balance and the chance of a cash gap."""
from datetime import timedelta

from app.core.config import as_of
from app.core.db import SessionLocal
from app.services import fx, scenario_store

API = "/api/v1"


def _user(client, h, usd_payment=False):
    with SessionLocal() as db:
        fx.store(db, as_of(), {"USD": 470.0})
        db.commit()
    acc = client.post(f"{API}/accounts", headers=h, json={"bank": "cash", "name": "KZT", "kind": "cash", "currency": "KZT",
                                                          "balance": 1_000_000}).json()["id"]
    for ago in (60, 30, 10, 1):  # spending in a category no price follows the rate in (charity)
        r = client.post(f"{API}/transactions", headers=h, json={
            "date": (as_of() - timedelta(days=ago)).isoformat(), "amount": -5000, "currency": "KZT", "accountId": acc,
            "categoryId": "charity", "merchant": "Фонд"})
        assert r.status_code in (200, 201), r.text
    if usd_payment:
        r = client.post(f"{API}/planned-payments", headers=h, json={
            "name": "Курс", "amount": 500, "currency": "USD", "dueOn": (as_of() + timedelta(days=10)).isoformat()})
        assert r.status_code == 201, r.text


def _preset(client, h, pid):
    return next(p for p in client.get(f"{API}/scenarios/presets", headers=h).json() if p["id"] == pid)


def _run(client, h, preset):
    r = client.post(f"{API}/scenarios/run", headers=h, json={"shocks": preset["shocks"], "days": 90})
    assert r.status_code == 200, r.text
    return {d["label"]: (d["base"], d["scenario"]) for d in r.json()["deltas"]}


def test_the_three_presets_are_named_as_they_are_computed(client, new_user):
    ids = {p["id"]: p for p in client.get(f"{API}/scenarios/presets", headers=new_user).json()}
    assert {"fx20", "inf5", "job3"} <= set(ids)
    assert ids["fx20"]["name"] == "Доллар +20% к тенге" and ids["fx20"]["shocks"] == [{"type": "fx", "value": 20.0}]
    assert ids["job3"]["name"] == "Три месяца без дохода" and ids["job3"]["shocks"] == [{"type": "jobloss", "value": 3.0}]
    assert "over_cpi_pp" not in ids["inf5"]


def test_inflation_preset_is_today_s_figure_plus_five_points(client, new_user):
    with SessionLocal() as db:
        cpi = scenario_store._cpi_now(db)
    p = _preset(client, new_user, "inf5")
    assert p["shocks"] == [{"type": "inflation", "value": round(cpi + 5, 1)}]


def test_the_rate_changes_the_result_only_with_dollars(client, new_user, auth):
    _user(client, new_user)  # tenge only, spending in a category that does not follow the rate
    plain = _run(client, new_user, _preset(client, new_user, "fx20"))
    assert all(b == s for b, s in plain.values()), plain

    import uuid
    r = client.post(f"{API}/auth/register", json={"email": f"u{uuid.uuid4().hex[:8]}@example.com", "password": "secret-test-12", "name": "Т"})
    h = {"Authorization": f"Bearer {r.cookies['session']}"}
    _user(client, h, usd_payment=True)  # a payment of 500 $ ahead
    dollars = _run(client, h, _preset(client, h, "fx20"))
    assert dollars["Минимальный баланс"][0] != dollars["Минимальный баланс"][1]


def test_three_months_without_income_lowers_the_minimum_and_keeps_the_chance_row(client, new_user):
    _user(client, new_user)
    r = client.post(f"{API}/income-sources", headers=new_user, json={"name": "Зарплата", "amount": 400_000, "dayOfMonth": 5})
    assert r.status_code in (200, 201), r.text
    d = _run(client, new_user, _preset(client, new_user, "job3"))
    assert set(d) >= {"Минимальный баланс", "Вероятность кассового разрыва"}
    assert d["Минимальный баланс"][0] != d["Минимальный баланс"][1]


def test_inflation_raises_everyday_spending_only(client, new_user):
    _user(client, new_user)
    acc = client.get(f"{API}/accounts", headers=new_user).json()[0]["id"]
    for ago in range(1, 60, 2):  # everyday spending in tenge: the shock grows it day by day
        client.post(f"{API}/transactions", headers=new_user, json={
            "date": (as_of() - timedelta(days=ago)).isoformat(), "amount": -4000, "currency": "KZT", "accountId": acc,
            "categoryId": "food", "merchant": "Магазин"})
    d = _run(client, new_user, _preset(client, new_user, "inf5"))
    b, s = (int(x.replace("−", "-").replace(" ", "").replace("₸", "")) for x in d["Минимальный баланс"])
    assert s < b
