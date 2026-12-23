"""Spending strategies (SoT-015, services/spend_strategy.py). Synthetic data, tests run on 2026-10-20.

Invariants:
- max >= normal >= save, always;
- `max` is the daily limit's own arithmetic: with no needs and no goals it equals the limit; spending it every day
  keeps the money of the limit at zero or above until the payout, one tenge more a day does not; it never asks for
  more than the money the forecast starts from;
- `max` keeps the planned goal contributions: the goal date under `max` is the planned one; a slower pace only
  brings it closer;
- the necessary / by-choice flag has one owner (categories.essential_ids) and only moves `save`;
- the user's pick changes no figure."""
import random
import re
import uuid
from datetime import date, timedelta

import pytest

from app.core.db import SessionLocal
from app.insights.snapshot import Snapshot
from app.models import Obligation, Transaction, User
from app.parsers.base import ParsedRow, ParsedStatement
from app.services import spend_strategy
from app.services.imports import import_statement
from tests.conftest import API

TODAY = date(2026, 10, 20)
HORIZON = 16  # 2026-10-20 .. 2026-11-04: the next payout is on the 5th


@pytest.fixture()
def person(client):
    email = f"ss-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": "secret-test-12", "name": "Т"})
    h = {"Authorization": f"Bearer {r.cookies['session']}"}
    yield h, email
    client.post(f"{API}/me/delete-account", headers=h, json={"password": "secret-test-12"})


def setup(client, h, balance=300_000, income_day=5):
    r = client.post(f"{API}/accounts", headers=h, json={"bank": "Halyk Bank", "name": "Карта", "kind": "current",
                                                       "balance": balance, "balanceAsOf": "2026-10-19"})
    assert r.status_code == 201, r.text
    client.post(f"{API}/income-sources", headers=h, json={"name": "Зарплата", "amount": 400_000, "dayOfMonth": income_day})
    return r.json()


def history(email, days=89, food=3_000, cafe=6_000, every=3):
    """A statement of `days` days up to yesterday: groceries every day, a cafe every `every`-th day. The account of the
    statement holds no money (closing balance 0), so only the card above is the money of the limit."""
    first = TODAY - timedelta(days=days)
    rows = []
    for k in range(days):
        d = first + timedelta(days=k)
        rows.append(ParsedRow(d, -food * 100, "MAGNUM CASH&CARRY"))
        if cafe and k % every == 0:
            rows.append(ParsedRow(d, -cafe * 100, "COFFEE BOOM"))
    with SessionLocal() as db:
        u = db.query(User).filter_by(email=email).one()
        import_statement(db, u, ParsedStatement(bank="Kaspi Bank", account_name="Kaspi Gold", rows=rows,
                                                closing_balance_minor=0, period_from=first,
                                                period_to=TODAY - timedelta(days=1)))
        db.commit()


def strategies(client, h) -> dict:
    return client.get(f"{API}/money-plan", headers=h).json()


def item(plan: dict, sid: str) -> dict:
    return next(x for x in plan["strategies"]["items"] if x["id"] == sid)


def daily(plan: dict) -> dict[str, float | None]:
    return {x["id"]: x["daily"] for x in plan["strategies"]["items"]}


def test_without_needs_and_goals_max_is_the_daily_limit_and_the_paces_come_from_history(client, person):
    h, email = person
    setup(client, h)
    history(email)
    p = strategies(client, h)
    s = p["strategies"]
    assert [x["id"] for x in s["items"]] == ["save", "normal", "max"]
    assert item(p, "max")["daily"] == p["plan"]["limitDaily"] and item(p, "max")["source"] == "limit"
    # 89 days: groceries 3 000 every day, a cafe 6 000 on 30 of them -> (267 000 + 180 000) / 89 = 5 022.47
    assert item(p, "normal")["daily"] == 5_022 and item(p, "save")["daily"] == 3_000
    assert s["historyDays"] == 89 and not s["lowData"] and s["days"] == HORIZON
    assert {x["source"] for x in s["items"][:2]} == {"history"}


def test_max_keeps_the_money_above_zero_and_one_tenge_more_does_not(client, person):
    h, email = person
    setup(client, h, balance=200_000)
    client.post(f"{API}/obligations", headers=h, json={"name": "Аренда", "kind": "rent", "amount": 120_000, "dayOfMonth": 25})
    history(email)
    with SessionLocal() as db:
        s = Snapshot(db, db.query(User).filter_by(email=email).one())
        out = spend_strategy.compute(s)
        st = s.sts
        free = s.liquid_minor - s.protected_minor - out.goal_reserve_minor
        due = [sum(p.amount_minor for p in st.payments if p.due == s.as_of + timedelta(days=k)) for k in range(st.days)]
        top = out.get("max").daily_minor

        def lowest(pace: int) -> int:
            money, low = free, free
            for k in range(st.days):
                money -= due[k] + pace
                low = min(low, money)
            return low

        assert lowest(top) >= 0 > lowest(top + 100)
        # never more than the money the forecast starts from (SoT-011)
        assert top * st.days + st.committed_minor <= s.gap_pool_minor[0]


def test_needs_count_inside_the_pace(client, person):
    """The hero limit is after needs; the paces are whole everyday spending, needs included: `max` does not drop when
    needs are entered, and it is never below the limit."""
    h, email = person
    setup(client, h)
    history(email)
    before = strategies(client, h)
    assert client.post(f"{API}/daily-needs", headers=h, json={"name": "Еда", "amount": 4_000}).status_code == 201
    after = strategies(client, h)
    assert after["plan"]["safeDaily"] < before["plan"]["safeDaily"]
    assert item(after, "max")["daily"] == item(before, "max")["daily"] >= after["plan"]["safeDaily"]
    assert after["strategies"]["needsPerDay"] == 4_000


def test_a_goal_is_set_aside_and_max_never_moves_it(client, person):
    h, email = person
    setup(client, h)
    history(email)
    without = item(strategies(client, h), "max")["daily"]
    assert client.post(f"{API}/goals", headers=h, json={"name": "Ноутбук", "target": 600_000, "monthly": 60_000,
                                                       "deadline": "2027-12"}).status_code == 201
    p = strategies(client, h)
    assert p["strategies"]["goalReserve"] == 32_000  # 60 000 × 16 / 30
    assert item(p, "max")["daily"] == without - 2_000  # 32 000 over 16 days
    g = {sid: item(p, sid)["goal"] for sid in ("save", "normal", "max")}
    assert g["max"]["eta"] == g["max"]["baseEta"] is not None
    assert g["max"]["monthsEarlier"] == 0 and g["max"]["extraMonthly"] == 0
    assert g["save"]["monthsEarlier"] >= g["normal"]["monthsEarlier"] >= 0
    assert g["save"]["eta"] <= g["normal"]["eta"] <= g["max"]["eta"]
    # the money a pace leaves below max, per month (×30), is what goes to the goal
    assert g["normal"]["extraMonthly"] == (item(p, "max")["daily"] - item(p, "normal")["daily"]) * 30


def test_a_goal_topped_up_by_a_savings_payment_is_not_set_aside_twice(client, person):
    """SoT-012: the top-up is a payment of the limit already."""
    h, email = person
    setup(client, h)
    dep = client.post(f"{API}/accounts", headers=h, json={"bank": "Отбасы банк", "name": "Депозит", "kind": "deposit",
                                                         "balance": 0, "balanceAsOf": "2026-10-19"}).json()
    assert client.post(f"{API}/goals", headers=h, json={"name": "Квартира", "target": 5_000_000, "monthly": 50_000,
                                                       "deadline": "2030-01", "accountId": dep["id"]}).status_code == 201
    assert strategies(client, h)["strategies"]["goalReserve"] > 0
    with SessionLocal() as db:
        u = db.query(User).filter_by(email=email).one()
        db.add(Obligation(user_id=u.id, name="Пополнение", kind="savings", amount_minor=50_000_00, day_of_month=25,
                          confirmed=True, account_id=int(dep["id"])))
        db.commit()
    assert strategies(client, h)["strategies"]["goalReserve"] == 0


def test_the_necessary_flag_has_one_owner_and_moves_only_save(client, person):
    h, email = person
    setup(client, h)
    history(email)
    cats = {c["id"]: c for c in client.get(f"{API}/categories", headers=h).json()}
    assert cats["food"]["essential"] and cats["food"]["essentialDefault"]
    assert not cats["cafe"]["essential"] and not cats["cafe"]["essentialDefault"]
    own = client.post(f"{API}/categories", headers=h, json={"name": "Корм коту"}).json()
    assert own["essential"] is False
    before = daily(strategies(client, h))
    r = client.patch(f"{API}/categories/cafe", headers=h, json={"essential": True})
    assert r.status_code == 200 and r.json()["essential"] is True
    after = daily(strategies(client, h))
    assert after["save"] == after["normal"] == before["normal"] and after["max"] == before["max"]
    assert client.patch(f"{API}/categories/food", headers=h, json={"essential": False}).json()["essential"] is False
    assert daily(strategies(client, h))["save"] == 2_022  # only the cafe is necessary now: 180 000 / 89
    # null brings the default back; setting the default value stores nothing of the user's
    client.patch(f"{API}/categories/food", headers=h, json={"essential": None})
    client.patch(f"{API}/categories/cafe", headers=h, json={"essential": False})
    assert daily(strategies(client, h)) == before
    with SessionLocal() as db:
        from app.models import CategoryPref
        u = db.query(User).filter_by(email=email).one()
        assert all(p.essential is None for p in db.query(CategoryPref).filter_by(user_id=u.id))


def test_a_short_history_is_marked(client, person):
    h, email = person
    setup(client, h)
    history(email, days=20)
    s = strategies(client, h)["strategies"]
    assert s["lowData"] and s["historyDays"] == 20 and item({"strategies": s}, "normal")["source"] == "history"


def test_without_history_the_stated_needs_stand_in(client, person):
    h, email = person
    setup(client, h)
    p = strategies(client, h)
    assert daily(p)["save"] is None and daily(p)["normal"] is None and daily(p)["max"] is not None
    assert {x["source"] for x in p["strategies"]["items"][:2]} == {"none"} and p["strategies"]["lowData"]
    client.post(f"{API}/daily-needs", headers=h, json={"name": "Еда", "amount": 4_500})
    p = strategies(client, h)
    assert daily(p)["save"] == daily(p)["normal"] == 4_500
    assert {x["source"] for x in p["strategies"]["items"][:2]} == {"stated"}


def test_a_pace_above_what_the_money_allows_is_cut_to_it(client, person):
    h, email = person
    setup(client, h, balance=40_000)  # 2 500 a day for 16 days, the habit is ~5 000
    history(email)
    p = strategies(client, h)
    assert item(p, "normal")["capped"] and item(p, "normal")["daily"] == item(p, "max")["daily"] == 2_500
    assert item(p, "save")["daily"] == 2_500 and item(p, "save")["capped"]


def test_the_pick_is_stored_and_changes_no_figure(client, person):
    h, email = person
    setup(client, h)
    history(email)
    before = strategies(client, h)
    assert before["strategies"]["chosen"] is None
    assert client.put(f"{API}/money-plan/strategy", headers=h, json={"strategy": "save"}).status_code == 200
    after = strategies(client, h)
    assert after["strategies"]["chosen"] == "save"
    assert after["strategies"]["items"] == before["strategies"]["items"] and after["plan"] == before["plan"]
    assert client.put(f"{API}/money-plan/strategy", headers=h, json={"strategy": "wild"}).status_code == 422
    assert client.put(f"{API}/money-plan/strategy", headers=h, json={"strategy": None}).status_code == 200
    assert strategies(client, h)["strategies"]["chosen"] is None


def test_a_refund_marked_expense_lowers_the_pace(client, person):
    """Everyday spending follows the month totals' rule (SoT-001): the type the user set wins over the sign."""
    h, email = person
    setup(client, h)
    history(email, cafe=0)
    assert daily(strategies(client, h))["normal"] == 3_000
    with SessionLocal() as db:
        u = db.query(User).filter_by(email=email).one()
        t = db.query(Transaction).filter_by(user_id=u.id).first()
        db.add(Transaction(user_id=u.id, account_id=t.account_id, booked_on=TODAY - timedelta(days=2),
                           amount_minor=89_000_00, currency="KZT", merchant="MAGNUM возврат", category_id="food",
                           user_kind="expense", dedup_key=f"refund-{u.id}"))
        db.commit()
    assert daily(strategies(client, h))["normal"] == 2_000  # (267 000 − 89 000) / 89


@pytest.mark.parametrize("seed", range(6))
def test_the_order_and_the_money_hold_on_random_months(client, person, seed):
    rnd = random.Random(seed)
    h, email = person
    setup(client, h, balance=rnd.choice([30_000, 150_000, 600_000]), income_day=rnd.choice([1, 5, 25]))
    if rnd.random() < 0.7:
        history(email, days=rnd.randint(5, 89), food=rnd.randint(1, 8) * 1_000, cafe=rnd.randint(0, 20) * 1_000,
                every=rnd.randint(1, 5))
    if rnd.random() < 0.5:
        client.post(f"{API}/obligations", headers=h, json={"name": "Кредит", "kind": "credit",
                                                           "amount": rnd.randint(1, 20) * 10_000, "dayOfMonth": rnd.randint(1, 28)})
    if rnd.random() < 0.5:
        client.post(f"{API}/goals", headers=h, json={"name": "Цель", "target": 900_000, "monthly": rnd.randint(1, 9) * 10_000,
                                                    "deadline": "2028-01"})
    if rnd.random() < 0.5:
        client.post(f"{API}/daily-needs", headers=h, json={"name": "Еда", "amount": rnd.randint(1, 6) * 1_000})
    p = strategies(client, h)
    d = daily(p)
    assert d["max"] is not None and d["max"] >= 0
    if d["normal"] is not None:
        assert d["max"] >= d["normal"] >= d["save"] >= 0
    with SessionLocal() as db:
        s = Snapshot(db, db.query(User).filter_by(email=email).one())
        assert spend_strategy.compute(s).get("max").daily_minor * s.sts.days <= max(0, s.liquid_minor - s.protected_minor)
    etas = [item(p, sid)["goal"]["eta"] for sid in ("save", "normal", "max") if item(p, sid)["goal"]]
    assert etas == sorted(etas, key=lambda x: x or "9999")


def test_one_owner_for_the_limit_arithmetic_and_the_necessary_flag():
    """Sentinel: the limit's arithmetic is called only by its known readers, and the default list of necessary
    categories is read only by the category register (SoT-015)."""
    from pathlib import Path

    app = Path(__file__).resolve().parents[1] / "app"
    compute = {p.relative_to(app).as_posix() for p in app.rglob("*.py")
               if "sts_svc.compute(" in p.read_text(encoding="utf-8")}
    assert compute == {"insights/snapshot.py", "insights/evaluators/calendar.py", "services/spend_strategy.py",
                       "services/gap_radar.py", "services/sinking.py"}
    code = re.compile(r"^(?!\s*#).*\bESSENTIAL\b", re.M)
    essential = {p.relative_to(app).as_posix() for p in app.rglob("*.py") if code.search(p.read_text(encoding="utf-8"))}
    assert essential == {"catalog.py", "services/categories.py"}


# ---- the window and the "мало данных" threshold are system variables (SoT-015, decision of the product owner)

def _admin(client):
    from tests.test_stress import _admin as make
    return make(client)


def _put(client, admin, key, value):
    return client.put(f"{API}/admin/variables/{key}", headers=admin, json={"value": value, "category": "threshold"})


def test_window_and_threshold_are_admin_variables_with_the_approved_defaults(client):
    admin = _admin(client)
    got = {v["key"]: v for v in client.get(f"{API}/system/variables", headers=admin).json()}
    assert got[spend_strategy.WINDOW_VAR]["value"] == 90 and got[spend_strategy.ENOUGH_VAR]["value"] == 60
    assert got[spend_strategy.WINDOW_VAR]["category"] == "threshold"


def test_a_changed_variable_changes_the_calculation_and_the_screen_fields(client, person):
    h, email = person
    setup(client, h)
    history(email)  # 89 covered days
    admin = _admin(client)
    s = strategies(client, h)["strategies"]
    assert (s["windowDays"], s["enoughDays"], s["historyDays"], s["lowData"]) == (90, 60, 89, False)
    try:
        assert _put(client, admin, spend_strategy.ENOUGH_VAR, 90).status_code == 200
        s = strategies(client, h)["strategies"]
        assert (s["enoughDays"], s["lowData"]) == (90, True)
        assert _put(client, admin, spend_strategy.ENOUGH_VAR, 20).status_code == 200
        assert _put(client, admin, spend_strategy.WINDOW_VAR, 30).status_code == 200
        p = strategies(client, h)
        s = p["strategies"]
        # 30 days: groceries 3 000 every day, a cafe 6 000 on the 10 days with k % 3 == 0 among the last 30 -> 5 000
        assert (s["windowDays"], s["enoughDays"], s["historyDays"], s["lowData"]) == (30, 20, 30, False)
        assert item(p, "normal")["daily"] == 5_000 and item(p, "save")["daily"] == 3_000
    finally:
        _put(client, admin, spend_strategy.WINDOW_VAR, 90)
        _put(client, admin, spend_strategy.ENOUGH_VAR, 60)


@pytest.mark.parametrize("key,value", [("strategy.window_days", 29), ("strategy.window_days", 366),
                                       ("strategy.window_days", "90"), ("strategy.window_days", 59),
                                       ("strategy.enough_days", 0), ("strategy.enough_days", 91),
                                       ("strategy.enough_days", 1.5)])
def test_out_of_range_values_are_refused(client, key, value):
    admin = _admin(client)
    r = _put(client, admin, key, value)  # the window 59 is below the threshold 60
    assert r.status_code == 422, r.text
    got = {v["key"]: v["value"] for v in client.get(f"{API}/system/variables", headers=admin).json()}
    assert (got[spend_strategy.WINDOW_VAR], got[spend_strategy.ENOUGH_VAR]) == (90, 60)


def test_only_the_strategy_module_reads_the_variables():
    """The owner of the window and the threshold is services/spend_strategy (SoT-015): no other module reads the keys."""
    from pathlib import Path
    app = Path(__file__).resolve().parents[1] / "app"
    hits = [p.relative_to(app).as_posix() for p in app.rglob("*.py")
            if re.search(r"strategy\.(window|enough)_days", p.read_text(encoding="utf-8"))]
    assert hits == ["services/spend_strategy.py"]


def _with_needs(client, h):
    r = client.post(f"{API}/daily-needs", headers=h, json={"name": "Еда", "amount": 1_000, "period": "day"})
    assert r.status_code in (200, 201), r.text


def test_the_pick_moves_the_set_aside_and_only_it(client, person):
    """The plan of the month follows the picked pace: the less spent, the more can be set aside; the limit stays."""
    h, email = person
    setup(client, h, balance=600_000)
    _with_needs(client, h)
    history(email)
    before = strategies(client, h)
    aside = {x["id"]: x["setAside"] for x in before["strategies"]["items"]}
    assert all(v is not None for v in aside.values()), aside
    assert aside["save"] >= aside["normal"] >= aside["max"]
    assert before["setAside"]["strategy"] is None
    assert client.put(f"{API}/money-plan/strategy", headers=h, json={"strategy": "save"}).status_code == 200
    after = strategies(client, h)
    assert after["setAside"]["strategy"] == "save" and after["setAside"]["amount"] == aside["save"]
    assert after["plan"] == before["plan"] and after["suggestedDaily"] == before["suggestedDaily"]


def test_the_paces_are_explained(client, person):
    h, email = person
    setup(client, h)
    history(email)
    plan = strategies(client, h)
    for sid in ("max", "normal", "save"):
        r = client.get(f"{API}/explain/spend_pace_{sid}", headers=h).json()
        assert r["value"] == item(plan, sid)["daily"], sid
        assert r["notes"]
