"""The plan summary (SoT-018): the facts of the balance forecast a sentence is built from, read from the same runs."""
from dataclasses import replace
from datetime import timedelta

import numpy as np

from app.core.config import as_of
from app.engine import montecarlo as mc
from app.services import plan_summary as ps
from app.services.ledger import Context

API = "/api/v1"


def _cash(client, h, balance):
    r = client.post(f"{API}/accounts", headers=h, json={"bank": "cash", "name": "KZT", "kind": "cash",
                                                        "currency": "KZT", "balance": balance})
    assert r.status_code == 201, r.text


def _planned(client, h, days, amount, **body):
    r = client.post(f"{API}/planned-payments", headers=h,
                    json={"name": "Курс", "amount": amount, "dueOn": (as_of() + timedelta(days=days)).isoformat(), **body})
    assert r.status_code == 201, r.text


def _need(client, h, per_day):
    r = client.post(f"{API}/daily-needs", headers=h, json={"name": "Еда", "amount": per_day, "period": "day"})
    assert r.status_code == 201, r.text


def _forecast(client, h, days=30):
    r = client.get(f"{API}/forecast/balance?days={days}", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def test_no_dip_no_fixes(client, new_user):
    h = new_user
    _cash(client, h, 1_000_000)
    f = _forecast(client, h)
    s = f["summary"]
    assert s["plan"]["firstNegative"] is None and s["fixes"] is None
    assert s["plan"]["minBalance"] == min(d["p50"] for d in f["days"])


def test_a_payment_before_income_explains_the_dip(client, new_user):
    h = new_user
    _cash(client, h, 1_000_000)
    _planned(client, h, 5, 1_200_000)
    _planned(client, h, 20, 500_000, direction="income")
    s = _forecast(client, h)["summary"]
    day5 = (as_of() + timedelta(days=5)).isoformat()
    plan = s["plan"]
    assert plan["firstNegative"] == day5 and plan["shortfall"] == 200_000
    assert [c["name"] for c in plan["cause"]] == ["Курс"] and plan["cause"][0]["date"] == day5
    assert s["focus"] == "plan"
    # spending nothing does not help: the payment alone is larger than the money; set aside covers the dip
    assert s["fixes"] == {"dailyCap": None, "setAside": 200_000, "paymentsExceed": True}
    assert plan["recovers"]


def test_daily_cap_keeps_the_median_at_zero(client, new_user):
    h = new_user
    _cash(client, h, 300_000)
    _need(client, h, 20_000)  # 30 days × 20 000 = 600 000: the money ends on day 16
    s = _forecast(client, h)["summary"]
    assert s["basis"] == "stated" and s["plan"]["daily"] == 20_000
    assert s["plan"]["firstNegative"] == (as_of() + timedelta(days=16)).isoformat()
    assert 9_000 <= s["fixes"]["dailyCap"] <= 10_000  # 300 000 over 30 days, rounded down to a hundred
    assert s["fixes"]["setAside"] == 300_000 and not s["fixes"]["paymentsExceed"]
    assert not s["plan"]["recovers"] and s["plan"]["shortfall"] == 300_000


def test_cap_is_found_by_the_same_engine():
    """The cap holds and a bit more does not, both by `mc.simulate` on the same Context (no second formula)."""
    ctx = Context(as_of=as_of(), balance=100_000, obligations=[], incomes=[], txs=[], cat_names={}, cat_fx={},
                  planned_daily=5_000.0, var_all=np.zeros(0))
    cap = ps.daily_cap(ctx, 30, 50, 1, 5_000)
    low = lambda x: ps.median(mc.simulate(replace(ctx, planned_daily=x), 30, 50, 1)).min()  # noqa: E731
    assert low(cap) >= 0 > low(cap + 200)
    out = ps.outcome(ctx, mc.simulate(ctx, 30, 50, 1), [], 5_000)
    assert out["firstNegative"] == (as_of() + timedelta(days=21)).isoformat()
