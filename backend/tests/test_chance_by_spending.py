"""One chance of going below zero on every screen: by real spending, with the stated needs next to it."""
from datetime import timedelta

import pytest

from app.core.config import as_of, settings
from app.core.db import SessionLocal
from app.domain import forecast as fc
from app.models import User
from app.routers.assistant import _gap
from app.services import assistant_tools, nudge_feed
from app.services.ledger import context_for

API = "/api/v1"


def ok(r):
    assert r.status_code in (200, 201), r.text
    return r.json()


@pytest.fixture
def spender(client, new_user):
    """1 000 000 ₸, 15 000 ₸ a day really spent for 100 days, no income: below zero in about 67 days."""
    h = new_user
    acc = ok(client.post(f"{API}/accounts", headers=h, json={"bank": "cash", "name": "KZT", "kind": "cash",
                                                             "currency": "KZT", "balance": 1_000_000}))["id"]
    for ago in range(1, 101):
        ok(client.post(f"{API}/transactions", headers=h, json={
            "date": (as_of() - timedelta(days=ago)).isoformat(), "amount": -15_000, "currency": "KZT", "accountId": acc,
            "categoryId": "food", "merchant": "Магазин"}))
    # the balance entered by hand is today's
    ok(client.patch(f"{API}/accounts/{acc}", headers=h, json={"balance": 1_000_000}))
    return h


def _needs(client, h, daily):
    ok(client.post(f"{API}/daily-needs", headers=h, json={"name": "Еда", "amount": daily, "period": "day"}))


def _user(db, client, h):
    return db.get(User, int(ok(client.get(f"{API}/me", headers=h))["id"]))


def test_stated_needs_do_not_hide_the_real_chance(client, spender):
    before = ok(client.get(f"{API}/resilience", headers=spender))
    assert before["pShortfall"] > 0.9 and before["dailySpend"] == 15_000
    assert before["pShortfallPlan"] is None and before["dailyPlan"] is None
    _needs(client, spender, 4_000)
    after = ok(client.get(f"{API}/resilience", headers=spender))
    assert after["pShortfall"] == before["pShortfall"]
    assert after["pShortfallPlan"] == 0 and after["dailyPlan"] == 4_000


def test_every_place_gives_the_same_two_numbers(client, spender):
    _needs(client, spender, 4_000)
    r = ok(client.get(f"{API}/resilience", headers=spender))
    pct = round(r["pShortfall"] * 100)
    with SessionLocal() as db:
        u = _user(db, client, spender)
        text = _gap(db, u)
        risk = assistant_tools.shortfall_risk(db, u)
        notice = nudge_feed._shortfall_chance(db, u, as_of() + timedelta(days=89))
    assert f"шанс уйти в минус за 90 дней {pct} %." in text and "как в плане, денег хватит." in text
    assert (risk["chancePercent"], risk["chanceByPlanPercent"]) == (pct, 0) == notice
    report = ok(client.get(f"{API}/report/bank?sections=resilience", headers=spender))["resilience"]
    assert (report["pShortfall"], report["pShortfallPlan"]) == (r["pShortfall"], 0)
    run = ok(client.post(f"{API}/scenarios/run", headers=spender, json={"shocks": [{"type": "fx", "value": 10}], "days": 90}))
    assert run["deltas"][3]["base"] == f"{pct}%"


def test_a_short_history_has_no_real_spending_to_speak_of(client, new_user):
    _needs(client, new_user, 4_000)
    with SessionLocal() as db:
        u = _user(db, client, new_user)
        odds = fc.chances(context_for(db, u), u.id, 90, settings.mc_paths)
    assert odds.daily is None and odds.p_plan is None
