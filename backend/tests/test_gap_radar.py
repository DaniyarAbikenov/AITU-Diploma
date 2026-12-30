"""Early gap radar: the money calendar to the second upcoming payday (synthetic users, «today» = 14 Dec 2026)."""
from datetime import date

from app.core import calclog
from app.core.config import settings
from app.insights.signals import REGISTRY
from app.insights.snapshot import Snapshot
from app.models import DailyNeed, PlannedPayment
from app.services import gap_radar, sysvars
from tests.conftest import API
from tests.test_signals import K, w  # noqa: F401 (fixture)

TODAY = date(2026, 12, 14)


def snap(w):  # noqa: F811
    w.db.commit()
    return Snapshot(w.db, w.u, TODAY)


def need(w, per_day):  # noqa: F811
    w.db.add(DailyNeed(user_id=w.u.id, name="Еда", amount_minor=per_day * K, period="day"))
    w.db.flush()


def test_control_example_small_gap_before_payday(w):  # noqa: F811
    """Balance 32 981, needs 7 000 a day until the payday on the 19th (35 000) → a small gap of 2 019 on the 18th."""
    w.account(balance=32_981)
    w.income(19, 300_000)
    need(w, 7_000)
    r = gap_radar.build(snap(w))
    g = r.gap
    assert r.paydays == [date(2026, 12, 19), date(2027, 1, 19)] and r.until == date(2027, 1, 18)
    assert g.day == date(2026, 12, 18) and g.shortfall_minor == 2_019 * K and g.stretch_due_minor == 35_000 * K
    assert g.level == "small" and not g.lasts and g.next_income == date(2026, 12, 19) and r.soon
    assert gap_radar.message(g) == "18 декабря не хватит около 2 000 ₸ на платежи и повседневные траты, а зарплата придёт 19-го"


def test_gap_after_the_payday_names_the_payment_and_the_next_income(w, no_estimated_needs):  # noqa: F811
    w.account(balance=10_000)
    w.income(19, 300_000)
    w.obligation(20, 295_000)
    w.db.add(PlannedPayment(user_id=w.u.id, name="Годовая страховка", amount_minor=55_000 * K, due_on=date(2027, 1, 16),
                            repeat="yearly"))
    s = snap(w)
    assert s.sts.deficit_minor == 0  # the limit's own horizon is fine
    g = gap_radar.build(s).gap
    assert g.day == date(2027, 1, 16) and g.shortfall_minor == 40_000 * K and g.level == "medium"
    assert g.reason == "Годовая страховка" and g.next_income == date(2027, 1, 19)
    assert gap_radar.message(g) == ("16 января не хватит около 40 000 ₸: в этот день Годовая страховка 55 000 ₸, "
                                    "а зарплата придёт 19-го")
    sig = REGISTRY["R023"](s)
    assert sig.triggered and not sig.critical and sig.values["firstDeficitDay"] == "2027-01-16"
    assert sig.summary.startswith("16 января не хватит") and sig.values["level"] == "medium"
    n = gap_radar.notification(gap_radar.of(s))
    assert n["kind"] == "gap_ahead" and n["level"] == "warn" and n["id"] == "gap:2027-01-16:40000"


def test_gap_that_outlasts_the_payday_is_deep(w, no_estimated_needs):  # noqa: F811
    w.account(balance=1_000)
    w.income(19, 100_000)
    w.obligation(15, 200_000)
    s = snap(w)
    g = gap_radar.build(s).gap
    assert g.day == date(2026, 12, 15) and g.lasts and g.level == "deep"
    assert gap_radar.notification(gap_radar.of(s))["level"] == "danger" and REGISTRY["R023"](s).critical


def test_without_income_the_calendar_runs_for_two_fixed_horizons(w, no_estimated_needs):  # noqa: F811
    w.account(balance=50_000)
    r = gap_radar.build(snap(w))
    assert r.paydays == [] and r.until == date(2027, 2, 11) and r.gap is None
    assert REGISTRY["R023"](snap(w)).triggered is False
    w.obligation(10, 60_000)
    g = gap_radar.build(snap(w)).gap
    assert g.day == date(2027, 1, 10) and g.next_income is None and "подтверждённого дохода до этого дня нет" in gap_radar.message(g)


def test_levels_follow_the_system_variables(w):  # noqa: F811
    assert gap_radar.level_of(5, 100, False, 10, 50) == ("small", 5.0)
    assert gap_radar.level_of(10, 100, False, 10, 50)[0] == "medium"
    assert gap_radar.level_of(50, 100, False, 10, 50)[0] == "medium"
    assert gap_radar.level_of(51, 100, False, 10, 50)[0] == "deep"
    assert gap_radar.level_of(1, 100, True, 10, 50)[0] == "deep"
    w.account(balance=32_981)
    w.income(19, 300_000)
    need(w, 7_000)
    sysvars.put(w.db, gap_radar.SMALL_VAR, 5, None, category="threshold")
    try:
        assert gap_radar.build(snap(w)).gap.level == "medium"  # 5.8 % is no longer small
    finally:
        sysvars.put(w.db, gap_radar.SMALL_VAR, gap_radar.SMALL_PCT, None)
        w.db.commit()


def test_about_rounds_to_hundreds_or_thousands():
    assert gap_radar.about(2_019 * K) == 2_000 * K and gap_radar.about(40_499 * K) == 40_000 * K
    assert gap_radar.about(12 * K) == 100 * K and gap_radar.about(9_960 * K) == 10_000 * K


def test_radar_writes_its_steps_to_the_log(w):  # noqa: F811
    w.account(balance=32_981)
    w.income(19, 300_000)
    need(w, 7_000)
    s = snap(w)
    with calclog.collect() as lg:
        gap_radar.build(s)
    top = lg.last("radar")
    assert top["output"]["shortfall"] == 2_019 and [x["name"] for x in top["steps"]][-2:] == ["calendar", "gap"]
    assert lg.steps[0]["name"] == "safe_to_spend"  # the first stretch is the limit itself


def test_radar_endpoint_and_its_log(client, new_user, monkeypatch, no_estimated_needs):
    h = new_user
    client.post(f"{API}/accounts", headers=h, json={"bank": "Kaspi Bank", "name": "Gold", "kind": "current",
                                                    "balance": 5_000, "balanceAsOf": "2026-10-19"})
    ob = client.post(f"{API}/obligations", headers=h, json={"name": "Аренда", "kind": "rent", "amount": 120_000,
                                                            "dayOfMonth": 25}).json()
    client.post(f"{API}/obligations/{ob['id']}/confirm", headers=h)
    r = client.get(f"{API}/radar", headers=h, params={"log": "1"}).json()
    assert r["ready"] and r["gap"]["date"] == "2026-10-25" and r["gap"]["shortfall"] == 115_000
    assert r["log"]["steps"][-1]["name"] == "radar" and r["log"]["steps"][-1]["output"]["shortfall"] == 115_000
    monkeypatch.setattr(settings, "production", True)
    assert "log" not in client.get(f"{API}/radar", headers=h, params={"log": "1"}).json()


def test_k023_card_on_the_overview_for_a_gap_after_the_payday(w, no_estimated_needs):  # noqa: F811
    from app.insights import engine

    w.account(balance=10_000)
    w.income(19, 300_000)
    w.obligation(20, 295_000)
    w.db.add(PlannedPayment(user_id=w.u.id, name="Годовая страховка", amount_minor=55_000 * K, due_on=date(2027, 1, 16)))
    cards = engine.build_cards(snap(w), {})
    k = next(c for c in cards if c.entry_id == "K023")
    assert k.tab == "home" and "16 января не хватит около 40" in k.text and not k.critical
    assert not any(c.entry_id in ("K022", "K024") for c in cards)  # the limit's own horizon has no gap
