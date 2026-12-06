"""Assets, capital, income kinds and the bank report (a fresh user, never the demo account)."""
API = "/api/v1"


def _asset(**kw):
    return {"kind": "property", "name": "Квартира", "value": 30_000_000, "valuedOn": "2026-10-01", **kw}


def test_asset_crud_and_equity(client, new_user):
    r = client.post(f"{API}/assets", json=_asset(encumbered=True, debt=10_000_000, producesIncome=True,
                                                  monthlyIncome=150_000), headers=new_user)
    assert r.status_code == 201, r.text
    a = r.json()
    assert a["equity"] == 20_000_000 and a["debt"] == 10_000_000 and a["monthlyIncome"] == 150_000
    p = client.patch(f"{API}/assets/{a['id']}", json={"encumbered": False}, headers=new_user).json()
    assert p["debt"] is None and p["equity"] == 30_000_000  # lien off: the number goes with it
    p = client.patch(f"{API}/assets/{a['id']}", json={"producesIncome": False, "monthlyIncome": None}, headers=new_user).json()
    assert p["monthlyIncome"] is None
    assert [x["id"] for x in client.get(f"{API}/assets", headers=new_user).json()] == [a["id"]]
    assert client.delete(f"{API}/assets/{a['id']}", headers=new_user).status_code == 200
    assert client.get(f"{API}/assets", headers=new_user).json() == []


def test_asset_validation_and_ownership(client, new_user, auth):
    assert client.post(f"{API}/assets", json=_asset(value=0), headers=new_user).status_code == 422
    assert client.post(f"{API}/assets", json=_asset(kind="boat"), headers=new_user).status_code == 422
    assert client.post(f"{API}/assets", json=_asset(encumbered=True, debt=40_000_000), headers=new_user).status_code == 422
    a = client.post(f"{API}/assets", json=_asset(), headers=new_user).json()
    other = client.patch(f"{API}/assets/{a['id']}", json={"name": "x"}, headers=auth)
    assert other.status_code == 404
    assert client.delete(f"{API}/assets/{a['id']}", headers=auth).status_code == 404


def test_capital_counts_assets_but_not_unknown_accounts(client, new_user):
    client.post(f"{API}/assets", json=_asset(encumbered=True, debt=5_000_000), headers=new_user)
    c = client.get(f"{API}/capital", headers=new_user).json()
    assert c["assets"] == 30_000_000 and c["liens"] == 5_000_000
    assert c["accounts"] is None and c["total"] is None  # no known balance is not zero
    acc = client.post(f"{API}/accounts", json={"bank": "Kaspi", "name": "Карта", "kind": "current", "balance": 1_000_000,
                                               "balanceAsOf": "2026-10-20"}, headers=new_user).json()
    client.patch(f"{API}/accounts/{acc['id']}", json={"confirmed": True}, headers=new_user)
    c = client.get(f"{API}/capital", headers=new_user).json()
    assert c["accounts"] == 1_000_000 and c["total"] == 26_000_000


def test_income_kind(client, new_user):
    r = client.post(f"{API}/income-sources", json={"name": "Помощь родителей", "amount": 100_000, "dayOfMonth": 5,
                                                   "kind": "family_help"}, headers=new_user)
    assert r.status_code == 201 and r.json()["kind"] == "family_help"
    i = r.json()["id"]
    assert client.post(f"{API}/income-sources", json={"name": "Зарплата", "amount": 1, "dayOfMonth": 1},
                       headers=new_user).json()["kind"] == "salary"
    assert client.patch(f"{API}/income-sources/{i}", json={"kind": "rental"}, headers=new_user).json()["kind"] == "rental"
    assert client.post(f"{API}/income-sources", json={"name": "x", "amount": 1, "dayOfMonth": 1, "kind": "gift"},
                       headers=new_user).status_code == 422


def test_bank_report_sections(client, new_user):
    client.post(f"{API}/assets", json=_asset(), headers=new_user)
    client.post(f"{API}/income-sources", json={"name": "Зарплата", "amount": 400_000, "dayOfMonth": 1}, headers=new_user)
    r = client.get(f"{API}/report/bank?sections=income,capital", headers=new_user)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["sections"] == ["income", "capital"] and "obligations" not in d and "resilience" not in d
    assert d["modelVersion"] and d["asOf"] and "transactions" not in d
    assert d["capital"]["assetsTotal"] == 30_000_000 and d["capital"]["total"] is None
    assert client.get(f"{API}/report/bank?sections=transactions", headers=new_user).status_code == 422
    full = client.get(f"{API}/report/bank", headers=new_user)
    assert full.status_code == 200 and set(full.json()["sections"]) == {"resilience", "income", "obligations", "capital"}


def test_deleting_my_data_removes_assets(client, new_user):
    client.post(f"{API}/assets", json=_asset(), headers=new_user)
    assert client.delete(f"{API}/me", headers=new_user).status_code == 200
    # the session ends with the erase: sign in again is not needed to see the table is empty for this user
    from sqlalchemy import select

    from app.core.db import SessionLocal
    from app.models import Asset, User

    with SessionLocal() as db:
        left = db.scalars(select(Asset).join(User, User.id == Asset.user_id).where(User.name == "Пользователь")).all()
    assert left == []
