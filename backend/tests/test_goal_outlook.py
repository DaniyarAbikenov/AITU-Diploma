"""Future planning, slice 1 (SoT-013): one owner of «when is the goal reached / how much a month to the deadline».

`services/goals.outlook` is read by /goals, the smart cards R102/R103/R104/A010 and «Откуда это число»; these tests pin
that they show the same numbers. Synthetic users only, as of 2026-10-20."""
import random
import re
import uuid
from datetime import date
from pathlib import Path

from sqlalchemy import select

from app.core.config import as_of
from app.core.db import SessionLocal
from app.insights.signals import REGISTRY
from app.insights.snapshot import Snapshot
from app.models import AuditLog, Goal, User
from app.services import goals as goal_svc
from tests.conftest import API
from tests.test_roles import person, view

T = as_of()


def user(client):
    p = person(client, name=f"fp{uuid.uuid4().hex[:4]}")
    return p, p["h"]


def snapshot(email: str):
    db = SessionLocal()
    return db, Snapshot(db, db.scalar(select(User).where(User.email == email)))


def goal(client, h, name="Квартира", **kw):
    body = {"name": name, "target": 1_000_000, "saved": 100_000, "monthly": 50_000, "deadline": "2027-06", **kw}
    assert client.post(f"{API}/goals", headers=h, json=body).status_code == 201
    return next(g for g in client.get(f"{API}/goals", headers=h).json() if g["name"] == name)


def put(client, h, gid, amount, day):
    r = client.post(f"{API}/goals/{gid}/contributions", headers=h, json={"amount": amount, "date": day})
    assert r.status_code == 201, r.text
    return r.json()


def test_the_api_the_cards_and_the_explanation_show_one_date_and_one_monthly_amount(client):
    p, h = user(client)
    g = goal(client, h)
    for amount, day in ((30_000, "2026-07-01"), (40_000, "2026-08-15"), (50_000, "2026-09-10"), (99_999, "2026-10-05")):
        put(client, h, g["id"], amount, day)
    g = next(x for x in client.get(f"{API}/goals", headers=h).json() if x["id"] == g["id"])
    pr = g["projection"]
    # pace: July..September (the current month never counts) = 120 000 / 3; left 1 000 000 − 319 999
    assert (pr["pace"], pr["paceMonthly"], pr["actualMonthly"], pr["actualMonths"], pr["plannedMonthly"]) == \
        ("actual", 40_000, 40_000, 3, 50_000)
    assert (pr["left"], pr["monthsLeft"], pr["etaMonth"], pr["onTrack"]) == (680_001, 8, "2028-04", False)
    assert pr["requiredMonthly"] == 86_000  # 680 001 / 8 = 85 000,13 → up to 1 000 ₸
    db, s = snapshot(p["email"])
    try:
        view_ = next(x for x in s.goals if str(x.id) == g["id"])
        o = view_.outlook
        assert (o.eta_month, o.required_minor, o.pace_minor) == (pr["etaMonth"], pr["requiredMonthly"] * 100, 40_000_00)
        # «накоплено» in the outlook is goals.current_minor, and the screen shows the same
        assert o.saved_minor == goal_svc.current_minor(db, db.get(Goal, int(g["id"])), s.as_of) == g["saved"] * 100
        r102, r103, r104 = (REGISTRY[x](s) for x in ("R102", "R103", "R104"))
        assert r102.values["required"]["value_minor"] == pr["requiredMonthly"] * 100
        assert r102.values["current"]["value_minor"] == pr["paceMonthly"] * 100 and r102.values["eta"] == pr["etaMonth"]
        assert r103.triggered and r103.values["eta"] == pr["etaMonth"]
        assert "апрель 2028" in r103.summary and "86 000 ₸ в месяц" in r103.summary
        assert r104.values.get("required", {}).get("value_minor", pr["requiredMonthly"] * 100) == pr["requiredMonthly"] * 100
    finally:
        db.close()
    ex = client.get(f"{API}/explain/goal_required", headers=h, params={"ref": g["id"]}).json()
    assert ex["value"] == pr["requiredMonthly"]
    assert next(x for x in ex["steps"] if x["label"].startswith("При нынешнем темпе"))["text"] == "апрель 2028"
    assert next(x for x in ex["inputs"] if x["key"] == "saved")["amount"] == g["saved"]
    saved = client.get(f"{API}/explain/goal_saved", headers=h, params={"ref": g["id"]}).json()
    assert saved["value"] == g["saved"]


def test_a_linked_goal_paces_by_the_net_inflow_of_its_account_without_interest(client):
    p, h = user(client)
    dep = client.post(f"{API}/accounts", headers=h, json={"bank": "K", "name": "Депозит", "kind": "deposit",
                                                           "currency": "KZT", "balance": 400_000}).json()
    for amount, merchant, day in ((60_000, "Пополнение", "2026-08-03"), (60_000, "Пополнение", "2026-09-05"),
                                  (2_000, "Капитализация вознаграждения", "2026-09-20"), (-20_000, "Снятие", "2026-09-25")):
        assert client.post(f"{API}/transactions", headers=h, json={"accountId": dep["id"], "date": day, "amount": amount,
                                                                   "merchant": merchant}).status_code == 201
    g = goal(client, h, accountId=dep["id"])
    pr = g["projection"]
    # history starts on 3 August, so September is the only full month: 60 000 − 20 000, interest left out
    assert (pr["pace"], pr["paceMonthly"], pr["actualMonths"]) == ("actual", 40_000, 1)
    acc = next(a for a in client.get(f"{API}/accounts", headers=h).json() if a["id"] == dep["id"])
    assert g["saved"] == acc["availableKzt"] == 400_000  # saved is the account's balance, as the account screen shows
    assert pr["left"] == 600_000 and pr["etaMonth"] == "2028-01"  # 600 000 / 40 000 = 15 months from October


def test_without_a_pace_there_is_no_date_and_less_than_a_month_of_history_takes_the_plan(client):
    p, h = user(client)
    g = goal(client, h, name="Без взноса", monthly=0)
    assert (g["projection"]["etaMonth"], g["projection"]["onTrack"], g["projection"]["pace"]) == (None, False, "planned")
    g = goal(client, h, name="Только начали")
    put(client, h, g["id"], 10_000, "2026-10-02")  # this month only: no full month yet, the plan is the pace
    g = next(x for x in client.get(f"{API}/goals", headers=h).json() if x["id"] == g["id"])
    assert (g["projection"]["pace"], g["projection"]["paceMonthly"], g["projection"]["actualMonthly"]) == ("planned", 50_000, None)
    g = goal(client, h, name="Давно стоит")
    put(client, h, g["id"], 10_000, "2026-06-01")  # the last three full months had nothing: the real pace is 0
    g = next(x for x in client.get(f"{API}/goals", headers=h).json() if x["id"] == g["id"])
    assert (g["projection"]["pace"], g["projection"]["paceMonthly"], g["projection"]["etaMonth"]) == ("actual", 0, None)
    db, s = snapshot(p["email"])
    try:
        stalled = f"goal:{g['id']}"
        late = [x for x in s.goals if x.outlook.eta_month and x.outlook.eta_month > x.deadline]
        assert stalled not in [f"goal:{x.id}" for x in late]  # no made-up date, so no «late» card for it
        o = next(x for x in s.goals if f"goal:{x.id}" == stalled).outlook
        assert o.required_minor == 112_000_00  # still there: 890 000 / 8 = 111 250, up to 1 000 ₸
        assert REGISTRY["R102"](s).triggered
    finally:
        db.close()


def test_the_monthly_amount_always_reaches_the_target_by_the_deadline():
    rnd = random.Random(13)
    today = date(2026, 10, 20)
    for _ in range(2000):
        target = rnd.randint(1, 50_000_000_00)
        saved = rnd.randint(0, target + 1_000_00)
        pace = rnd.choice([0, rnd.randint(1, 5_000_000_00)])
        deadline = f"{rnd.randint(2026, 2035)}-{rnd.randint(1, 12):02d}"
        r = goal_svc.reach(target, saved, pace, deadline, today)
        assert r["required_minor"] * max(1, r["months_left"]) >= r["left_minor"]
        assert r["required_minor"] % goal_svc.ROUND_MINOR == 0
        assert r["required_minor"] - goal_svc.ROUND_MINOR < -(-r["left_minor"] // max(1, r["months_left"]))
        if r["eta_month"] is not None and not r["reached"]:
            y, m = (int(x) for x in r["eta_month"].split("-"))
            months = (y - today.year) * 12 + m - today.month
            assert months * pace >= r["left_minor"] > (months - 1) * pace
        assert r["on_track"] == (r["eta_month"] is not None and r["eta_month"] <= deadline)


def test_no_second_goal_formula_outside_the_owner():
    """Watchman: the date and the monthly amount of a goal are computed only in services/goals.py (SoT-013)."""
    root = Path(__file__).resolve().parents[1] / "app"
    patterns = [re.compile(r"ceil\([^)\n]*(target_minor|saved_minor|monthly_minor)"),
                re.compile(r"(target_minor|left)\s*-\s*\w+\.saved_minor\)?\s*/+\s*\w*\.?monthly"),
                re.compile(r"/\s*\w+\.monthly_minor")]
    hits = []
    for f in root.rglob("*.py"):
        if f.name == "goals.py" and f.parent.name == "services":
            continue
        for n, row in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if any(p.search(row) for p in patterns):
                hits.append(f"{f.relative_to(root)}:{n}: {row.strip()}")
    assert hits == []
    front = Path(__file__).resolve().parents[2] / "frontend" / "src"
    if front.exists():  # the live screens show projection fields, they do not divide by the monthly amount
        screens = [f for layer in ("pages", "widgets", "features", "entities") for f in (front / layer).rglob("*Goal*.tsx")]
        assert screens, "the goal screens have moved: point this check at them"
        for f in screens:
            assert not re.search(r"/\s*g\.monthly|Math\.ceil\([^)]*monthly", f.read_text(encoding="utf-8")), f.name


def test_the_why_of_a_goal_is_personal(client):
    p, h = user(client)
    g = goal(client, h, name="Долг семьи", why="Чтобы мама не платила проценты")
    assert g["why"] == "Чтобы мама не платила проценты"
    r = client.patch(f"{API}/goals/{g['id']}", headers=h, json={"why": "x" * 141})
    assert r.status_code == 422
    op = person(client, "operator")
    staff = client.get(f"{API}/goals", headers=view(op, p)).json()
    assert [x["why"] for x in staff] == [None]  # staff reading the user's data do not see it
    db, s = snapshot(p["email"])
    try:
        cards = [REGISTRY[x](s) for x in ("R101", "R102", "R103", "A010")]
        assert not any("мама" in (c.summary or "") or "мама" in str(c.values) for c in cards)
        assert not any("мама" in (row or "") for row in db.scalars(select(AuditLog.detail)))
    finally:
        db.close()
    r = client.patch(f"{API}/goals/{g['id']}", headers=h, json={"why": "  "})
    assert r.status_code == 200 and r.json()["why"] is None
    assert client.patch(f"{API}/goals/{g['id']}", headers=h, json={"name": "Долг"}).json()["why"] is None


def test_the_step_reminder_can_be_turned_off(client):
    p, h = user(client)
    g = goal(client, h)
    put(client, h, g["id"], 200_000, "2026-10-18")  # 100 000 → 300 000 of 1 000 000: a step and the 25 % milestone
    cards = client.get(f"{API}/insights/smart", headers=h, params={"surface": "all"}).json()
    step = next(c for c in cards if c["entryId"] == "K210")
    assert "рубеж 25 %" in step["text"] and step["tab"] == "goals"
    st = client.get(f"{API}/insights/settings", headers=h).json()
    assert {"id": "K210", "title": "Шаг к цели", "enabled": True} in st["reminders"]
    r = client.patch(f"{API}/insights/settings", headers=h, json={"reminders": {"K210": False}})
    assert r.status_code == 200 and r.json()["reminders"][0]["enabled"] is False
    cards = client.get(f"{API}/insights/smart", headers=h, params={"surface": "all"}).json()
    assert not any(c["entryId"] == "K210" for c in cards)
    assert client.patch(f"{API}/insights/settings", headers=h, json={"reminders": {"K101": False}}).status_code == 422
    # hidden, it stays away for its 7 days even after another top-up in the same step (no new milestone)
    client.patch(f"{API}/insights/settings", headers=h, json={"reminders": {"K210": True}})
    key = next(c for c in client.get(f"{API}/insights/smart", headers=h, params={"surface": "all"}).json()
               if c["entryId"] == "K210")["key"]
    assert client.post(f"{API}/insights/smart/hide", headers=h, json={"key": key}).status_code == 200
    put(client, h, g["id"], 10_000, "2026-10-19")
    cards = client.get(f"{API}/insights/smart", headers=h, params={"surface": "all"}).json()
    assert not any(c["entryId"] == "K210" for c in cards)
