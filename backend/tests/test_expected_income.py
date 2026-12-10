"""Income that is not confirmed counts with a discount; confirmed income counts in full (engine/income_model.py)."""
import uuid
from datetime import date

import numpy as np
import pytest

from app.engine import income_model as im
from app.engine import montecarlo as mc
from app.engine.montecarlo import Shocks
from app.services.ledger import Context, Inc
from tests.conftest import API
from tests.test_stress import account, asset, get, post  # noqa: F401


def ctx_with(payouts, balance=100_000.0):
    return Context(as_of=date(2026, 10, 20), balance=balance, obligations=[], incomes=[], txs=[], cat_names={}, cat_fx={},
                   payouts=payouts)


def test_payout_models():
    c = im.monthly_payout("З", 400_000, 5, True, False, 350_000, 450_000)
    assert (c.status, c.lo, c.hi, c.prob) == ("confirmed", 350_000, 450_000, 1.0)
    d = im.monthly_payout("З", 400_000, 5, False, True)
    m = im.monthly_payout("З", 400_000, 5, False, False)
    assert d.status == m.status == "expected" and d.prob == im.P_DETECTED > m.prob == im.P_MANUAL
    assert d.lo == 320_000 and d.hi == 400_000 and d.expected == 0.7 * 360_000
    assert im.planned_payout("Премия", 100_000, date(2026, 11, 1)).prob == im.P_PLANNED


def test_unconfirmed_income_lies_between_none_and_confirmed():
    none = ctx_with([])
    exp = ctx_with([im.monthly_payout("З", 300_000, 5, False, False)])
    conf = ctx_with([im.monthly_payout("З", 300_000, 5, True, False)])
    end = lambda c: np.mean(mc.simulate(c, 90, 400, 1)[:, -1])  # noqa: E731
    assert end(none) < end(exp) < end(conf)
    assert mc.p_shortfall(mc.simulate(conf, 90, 400, 1)) == 0
    assert mc.p_shortfall(mc.simulate(none, 90, 400, 1)) == 0  # no spending history: only income can differ, not the gap


def test_confirmed_range_and_job_loss():
    c = ctx_with([im.monthly_payout("З", 400_000, 5, True, False, 300_000, 400_000)], balance=0)
    paths = mc.simulate(c, 31, 300, 2)
    jump = paths[:, -1]
    assert 300_000 <= jump.min() and jump.max() <= 400_000 and jump.min() < jump.max() - 10_000
    assert mc.simulate(c, 31, 50, 2, Shocks(job_loss_months=3))[:, -1].max() == 0


def test_planned_one_off_arrives_on_its_date_and_window_spreads_it():
    on = date(2026, 10, 25)
    p = im.planned_payout("Премия", 100_000, on)
    paths = mc.simulate(ctx_with([p], balance=0), 10, 400, 3)
    assert paths[:, 4].max() == 0 and paths[:, 5].max() <= 100_000  # day 5 = 25 Oct
    got = paths[:, 5] > 0
    assert 0.65 < got.mean() < 0.95  # P_PLANNED = 0.8
    w = im.planned_payout("Премия", 100_000, on, date(2026, 10, 29))
    paths = mc.simulate(ctx_with([w], balance=0), 10, 400, 3)
    assert len({int(np.argmax(r > 0)) for r in paths if r.max() > 0}) > 2  # arrival days differ across draws


def test_default_incomes_still_count_as_confirmed():
    c = Context(as_of=date(2026, 10, 20), balance=0, obligations=[], incomes=[Inc("З", 500_000, 5)], txs=[], cat_names={}, cat_fx={})
    assert mc.simulate(c, 30, 20, 1)[:, -1].min() == 500_000


# ---- through the API: the stress module and the «Откуда это число» card

def user(client):
    r = client.post(f"{API}/auth/register", json={"email": f"ei-{uuid.uuid4().hex[:8]}@example.com", "password": "secret-test-12", "name": "Тест"})
    return {"Authorization": f"Bearer {r.cookies['session']}"}


def setup(client, income_confirmed):
    h = user(client)
    account(client, h, balance=300_000)
    ob = post(client, h, "/obligations", {"name": "Аренда", "kind": "rent", "amount": 120_000, "dayOfMonth": 25})
    client.post(f"{API}/obligations/{ob['id']}/confirm", headers=h)
    post(client, h, "/daily-needs", {"name": "Еда", "amount": 3000, "period": "day"})
    inc = post(client, h, "/income-sources", {"name": "Зарплата", "amount": 400_000, "dayOfMonth": 5})
    if not income_confirmed:
        assert client.patch(f"{API}/income-sources/{inc['id']}", headers=h, json={"confirmed": False}).status_code == 200
    return h


@pytest.fixture()
def defaults_only():
    """The built-in stress scenarios (job_loss among them): an admin's scenario reference or stress variables that other
    test modules left in the shared test database replace them, and job_loss would answer 404 depending on the order."""
    from app.core.db import SessionLocal
    from app.models import ScenarioEntry, SystemVariable

    with SessionLocal() as db:
        was = {r.id: r.active for r in db.query(ScenarioEntry)}
        vars_ = {r.id: r.value for r in db.query(SystemVariable).filter(SystemVariable.key.like("liquidity.%") | SystemVariable.key.like("stress.%"))}
        db.query(ScenarioEntry).update({"active": False})
        for r in db.query(SystemVariable).filter(SystemVariable.id.in_(vars_)):
            r.value = None
        db.commit()
    yield
    with SessionLocal() as db:
        for r in db.query(ScenarioEntry):
            if r.id in was:
                r.active = was[r.id]
        for r in db.query(SystemVariable).filter(SystemVariable.id.in_(vars_)):
            r.value = vars_[r.id]
        db.commit()


def test_stress_counts_unconfirmed_income_and_explains_it(client, defaults_only):
    h = setup(client, income_confirmed=False)
    r = get(client, h, "/stress/scenarios/job_loss")
    assert not r["missing"], r["missing"]
    basis = r["incomeBasis"]
    assert basis["confirmedLow"] is None and basis["expected"] and basis["expected"][0]["status"] == "expected"
    assert basis["expected"][0]["probability"] < 1 and basis["expectedMonthly"] > 0
    assert any("дисконтом" in n for n in r["notes"])
    card = get(client, h, "/explain/gap_probability")
    assert card["value"] == r["gapProbability"]["base"] and card["unit"] == "percent"
    assert any("ожидается, не подтверждён" in i["label"] for i in card["inputs"])
