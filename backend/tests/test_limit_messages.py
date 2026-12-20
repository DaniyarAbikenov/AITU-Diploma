"""Layer 3 of the daily limit: the catalogue of messages, which one is picked, the tags behind them and that none of it
changes a figure (research/safe-limit/spec-v2.md). «Today» is 2026-10-20."""
import re
from datetime import date, timedelta

import pytest

from app.insights.snapshot import Snapshot
from app.models import Account, DailyNeed
from app.services import limit_inputs, limit_messages
from tests.conftest import API
from tests.test_signals import K, T, w  # noqa: F401 (fixture)

MESSAGES = limit_messages.catalog()["messages"]
TAGS = {None, "overdue", "income_late", "payments_heavy", "housing_heavy", "on_credit", "many_small", "data_gap", "windfall",
        "savings_vs_debt", "irregular", "no_income", "tight", "alimony_wait", "credit_spend", "unplanned", "trim", "defer_all",
        "defer_part"}
KNOWN = {"until", "days", "limit", "free", "needs", "deficit", "deficit_on", "runway", "liquid", "overdue", "overdue_name",
         "overdue_on", "late_name", "late_on", "pay_share", "top_name", "top_amount", "housing_share", "overdraft_name",
         "overdraft", "peak_from", "peak_to", "peak_count", "peak_sum", "extra_income", "overspend", "windfall",
         "windfall_on", "windfall_in", "windfall_held", "windfall_all", "alimony_name", "credit_spent", "unplanned_name",
         "unplanned_sum", "loan_name", "loan_rate", "deposit_rate", "rate_base", "rate_cost",
         "trim_to", "trim_usual", "trim_stated", "trim_above", "trim_weeks", "trim_part", "trim_left",
         "defer_names", "defer_sum", "defer_on", "defer_left"}


def snap(w):  # noqa: F811
    w.db.commit()
    return Snapshot(w.db, w.u, T)


def said(w):  # noqa: F811
    s = snap(w)
    return limit_messages.message(s, limit_inputs.find(s))


# ---- the catalogue
def test_every_message_is_whole():
    assert len({m["id"] for m in MESSAGES}) == len(MESSAGES)
    for m in MESSAGES:
        assert m["tag"] in TAGS and set(m["modes"]) <= set(limit_messages.MODES) and m["modes"]
        assert limit_messages.fields(m) <= KNOWN, m["id"]
        assert m["action"]["label"] and re.fullmatch(r"[a-z]+(\?[a-z=&0-9]+)?(#[a-z-]+)?", m["action"]["target"])
        assert len(m["text"]) <= 260


def test_tone_and_forbidden_words():
    """The lists of spec.md: no judgement, no orders, no new debt, no legal advice before it is checked by a person."""
    bad = ("должны", "обязаны", "безответственно", "наконец", "срочно", "превысили", "банкрот", "закон", "микрокредит",
           "займите", "оформите", "ломбард", "крипт", "ставки на", "коллектор", "ардфм", "не платите", "норма")
    for m in MESSAGES:
        text = (m["title"] + " " + m["text"] + " " + m["action"]["label"]).lower()
        assert not [b for b in bad if re.search(r"(?<!\w)" + re.escape(b), text)], m["id"]
        assert "!" not in text and "—" not in text
        if set(m["modes"]) <= {"needs", "survival"}:
            assert "лимит" not in text, m["id"]


def test_the_plain_messages_cover_both_short_modes():
    for mode in ("needs", "survival"):
        known = dict.fromkeys(KNOWN - {"runway"}, "1")
        assert limit_messages.pick([], mode, known)["tag"] is None
    assert limit_messages.pick([], "normal", dict.fromkeys(KNOWN, "1")) is None


def test_order_and_missing_figures():
    known = dict.fromkeys(KNOWN, "1")
    assert limit_messages.pick(["tight", "payments_heavy", "overdue"], "normal", known)["id"] == "overdue"
    assert limit_messages.pick(["tight", "overdue"], "normal", {**{k: "1" for k in KNOWN if k != "overdue_on"}})["id"] == "tight"
    assert limit_messages.pick(["data_gap", "payments_heavy", "windfall"], "normal", known)["id"] == "windfall"  # it changed the figure
    assert limit_messages.pick(["data_gap"], "normal", {k: "1" for k in KNOWN if k != "extra_income"})["id"] == "data_gap_spend"


# ---- the situations
def test_heavy_payments(w):  # noqa: F811
    w.account(balance=300_000)
    w.income(19, 300_000)
    w.obligation(25, 180_000, kind="education", name="Учёба")
    m = said(w)
    assert m["id"] == "payments_heavy" and m["title"] == "Платежи занимают 60% дохода"
    assert "«Учёба», 180 000 ₸" in m["text"] and m["disclaimer"] is None


def test_heavy_housing_alone(w):  # noqa: F811
    w.account(balance=300_000)
    w.income(19, 350_000)
    w.obligation(25, 150_000)
    assert said(w)["title"] == "Жильё занимает 43% дохода"


def test_needs_and_survival_name_the_shortage_and_the_days(w):  # noqa: F811
    a = w.account(balance=250_000)
    w.obligation(25, 280_000)
    m = said(w)
    assert m["id"] == "needs" and "не хватает" in m["text"] and "25 октября" in m["text"] and m["disclaimer"]
    a.balance_minor = 20_000 * K
    s = snap(w)
    m = said(w)
    assert m["id"] == "survival" and limit_messages.days(s.sts.runway_days) in m["text"]


def spent(w, a, weeks):  # noqa: F811
    """Food a day by week, the latest week first; «today» is 20 October, the data ends yesterday."""
    for k, v in enumerate(weeks):
        for i in range(7):
            w.tx(a, T - timedelta(days=1 + 7 * k + i), -v, cat="food")


def short_of_money(w, stated=7_000, pay=60_000, balance=100_000):  # noqa: F811
    """The payday is 2 November: 13 days, the payment on the 12th of them."""
    a = w.account(balance=balance)
    w.income(2, 400_000)
    w.obligation(31, pay, kind="credit", name="Кредит")
    if stated:
        w.db.add(DailyNeed(user_id=w.u.id, name="Повседневные траты", amount_minor=stated * K, period="day"))
    return a


def test_smaller_needs_are_proposed_before_the_creditor(w):  # noqa: F811
    a = short_of_money(w)
    assert said(w)["id"] == "needs"  # no history: nothing to lean on
    spent(w, a, [2_000, 2_500, 4_500, 4_600, 4_700])
    s = snap(w)
    m = said(w)
    assert s.sts.mode == "needs" and s.sts.deficit_minor == 51_000 * K
    # (100 000 − 60 000) ÷ 13 = 3 076 a day
    assert m["id"] == "trim_week" and "до 3 000 ₸" in m["title"] and "2 из 5 последних недель" in m["text"]
    assert m["action"]["target"] == "payments#needs"


def test_what_is_usually_spent_is_enough(w):  # noqa: F811
    a = short_of_money(w)
    spent(w, a, [2_800, 2_700, 2_900])
    m = said(w)
    assert m["id"] == "trim_usual" and "около 2 800 ₸" in m["text"] and "в расчёте 7 000 ₸" in m["text"]


def test_never_a_week_that_low_only_lowers_the_shortage(w):  # noqa: F811
    a = short_of_money(w)
    spent(w, a, [4_000, 4_000, 4_000])
    m = said(w)
    assert m["id"] == "trim_part" and "12 000 ₸ вместо 51 000 ₸" in m["text"] and "кредитору" in m["text"]


def test_nothing_is_proposed_below_the_subsistence_minimum(w):  # noqa: F811
    a = short_of_money(w, pay=85_000)  # 1 153 a day would be left
    spent(w, a, [1_000, 1_000, 1_000])
    assert said(w)["id"] == "needs"


def test_needs_taken_from_the_history_can_be_smaller_too(w):  # noqa: F811
    a = short_of_money(w, stated=None)
    spent(w, a, [2_000, 4_500, 4_600])
    assert said(w)["id"] == "trim_week"


def test_overdue_comes_before_everything(w):  # noqa: F811
    w.account(balance=250_000)
    o = w.obligation(25, 280_000, kind="credit", name="Кредит")
    o.overdue_minor, o.certificate_on = 48_000 * K, date(2026, 10, 10)
    m = said(w)
    assert m["id"] == "overdue_short" and "от 10 октября" in m["text"] and "48 000 ₸" in m["text"]


def test_overdraft(w):  # noqa: F811
    w.account(balance=200_000)
    w.account(name="Карта", balance=-15_000)
    m = said(w)
    assert m["id"] == "on_credit" and "«Карта» минус 15 000 ₸" in m["text"]


def test_many_small_names_the_busy_days(w):  # noqa: F811
    w.account(balance=400_000)
    w.income(19, 400_000)
    for n, day in enumerate((3, 4, 5, 12, 15)):
        w.obligation(day, 10_000 + n, kind="subscription", name=f"Сервис {n}")
    m = said(w)
    assert m["id"] == "many_small" and "С 3 ноября по 5 ноября" in m["text"] and "платежей: 3" in m["text"]


def months_of(w, a, income, spend):  # noqa: F811
    for m in (7, 8, 9):
        w.tx(a, date(2026, m, 19), 200_000, cat="income", merchant="Зарплата")
        if income:
            w.tx(a, date(2026, m, 10), income, cat="income", merchant="Перевод")
        w.tx(a, date(2026, m, 11), -spend, cat="shopping")


def test_income_out_of_the_plan_asks_one_question(w):  # noqa: F811
    a = w.account(balance=400_000)
    w.income(19, 200_000)
    months_of(w, a, 60_000, 200_000)
    m = said(w)
    assert m["id"] == "data_gap_income" and "60 000 ₸ в месяц" in m["text"] and m["text"].endswith("?")


def test_spending_above_the_income_for_three_months(w):  # noqa: F811
    a = w.account(balance=400_000)
    w.income(19, 200_000)
    months_of(w, a, 0, 260_000)
    m = said(w)
    assert m["id"] == "data_gap_spend" and "60 000 ₸ в месяц" in m["text"]


def test_windfall_is_one_off_and_not_the_salary(w):  # noqa: F811
    a = w.account(balance=400_000)
    w.income(25, 300_000)
    w.tx(a, date(2026, 9, 25), 300_000, cat="income", merchant="ТОО Ромашка")  # near the payday
    assert "windfall" not in limit_inputs.tags(snap(w))
    w.tx(a, date(2026, 10, 10), 200_000, cat="income", merchant="Премия")
    m = said(w)
    assert m["id"] == "windfall" and m["text"].startswith("10 октября пришло 200 000 ₸")


def test_savings_next_to_a_dearer_loan_needs_both_rates(w):  # noqa: F811
    w.account(balance=400_000)
    w.income(19, 900_000)
    dep = w.account(name="Вклад", kind="savings", balance=1_000_000)
    o = w.obligation(25, 40_000, kind="credit", name="Кредит", debt_left=400_000 * K)
    o.interest_rate, o.debt_left_on = 30, T
    assert "savings_vs_debt" not in limit_inputs.tags(snap(w))  # the rate of the deposit is not known: not guessed
    w.db.get(Account, dep.id).interest_rate = 14
    m = said(w)
    assert m["id"] == "savings_vs_debt" and "около 64 000 ₸ в год" in m["text"] and "30%" in m["text"]


def test_no_income_says_how_long_the_money_lasts(w):  # noqa: F811
    w.account(balance=90_000)
    m = said(w)
    assert m["id"] == "no_income" and "на 53 дня" in m["text"]  # 90 000 ÷ 1 695


def test_the_words_never_change_the_limit(w, monkeypatch):  # noqa: F811
    w.account(balance=250_000)
    w.obligation(25, 280_000)
    before = snap(w).sts
    monkeypatch.setattr(limit_inputs, "find", lambda s: {})
    assert snap(w).sts == before


def test_the_plan_carries_the_message(client, new_user):
    assert client.get(f"{API}/money-plan", headers=new_user).json()["plan"] is None  # nothing to say without accounts
    client.post(f"{API}/accounts", headers=new_user, json={"bank": "Kaspi Bank", "name": "Gold", "kind": "current",
                                                           "balance": 90_000, "balanceAsOf": str(T - timedelta(days=1))})
    p = client.get(f"{API}/money-plan", headers=new_user).json()["plan"]
    assert p["message"]["id"] == "no_income" and p["message"]["action"]["target"] == "payments#incomes"
    assert "no_income" in p["tags"]
