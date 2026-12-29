"""Loans and instalments (services/loans.py, SoT-014): the planned and the early part of every loan payment, the debt
left, and the loan of a payment whose description fits several loans.

The data: two Kaspi instalments whose payments are all called «Каспи Кредит» (28 562 ₸ and 15 000 ₸, both due on the
15th), a debt of 200 000 ₸ on the phone typed on 1 September, and early repayments on top of the planned payments.
"Today" is 2026-10-20 (tests/conftest.py)."""
from datetime import date

import pytest

from app.core.db import SessionLocal
from app.domain import forecast
from app.insights.snapshot import Snapshot
from app.models import Transaction, User
from app.services import analytics, dti, ledger, loans
from tests.conftest import API

PHONE, LAPTOP = 28_562, 15_000


def ok(r, code=200):
    assert r.status_code == code, r.text
    return r.json()


@pytest.fixture()
def kaspi(client, new_user):
    h = new_user
    card = ok(client.post(f"{API}/accounts", headers=h, json={"bank": "Kaspi", "name": "Gold", "kind": "current",
                                                               "balance": 1_000_000}), 201)
    phone = ok(client.post(f"{API}/obligations", headers=h, json={
        "name": "Рассрочка телефон", "kind": "installment", "amount": PHONE, "dayOfMonth": 15,
        "debtLeft": 200_000, "debtLeftOn": "2026-09-01", "principal": 342_744}), 201)
    laptop = ok(client.post(f"{API}/obligations", headers=h, json={
        "name": "Рассрочка ноутбук", "kind": "installment", "amount": LAPTOP, "dayOfMonth": 15}), 201)
    for ob in (phone, laptop):
        ok(client.post(f"{API}/obligations/{ob['id']}/match-rules", headers=h, json={"pattern": "каспи кредит"}), 201)

    def pay(day: str, amount: int, merchant: str = "Каспи Кредит") -> str:
        r = ok(client.post(f"{API}/transactions", headers=h, json={"accountId": card["id"], "date": day,
                                                                   "amount": -amount, "merchant": merchant,
                                                                   "category": "credit"}), 201)
        return r["id"]

    return h, phone["id"], laptop["id"], pay


def user_of(db, h, client) -> User:
    me = client.get(f"{API}/me", headers=h).json()
    return db.query(User).filter_by(email=me["email"]).one()


def loan(client, h, ob_id):
    return next(x for x in ok(client.get(f"{API}/loans", headers=h))["items"] if x["id"] == ob_id)


def test_same_named_payments_go_to_the_loan_whose_amount_they_match(client, kaspi):
    h, phone, laptop, pay = kaspi
    a, b = pay("2026-09-15", PHONE), pay("2026-09-14", LAPTOP)
    assert [p["transactionId"] for p in loan(client, h, phone)["payments"]] == [a]
    assert [p["transactionId"] for p in loan(client, h, laptop)["payments"]] == [b]


def test_a_payment_matching_no_loan_is_asked_once_and_the_pick_is_kept(client, kaspi):
    h, phone, laptop, pay = kaspi
    pay("2026-09-15", PHONE)
    odd = pay("2026-09-25", 50_000)
    got = ok(client.get(f"{API}/loans", headers=h))
    assert [(x["transactionId"], sorted(x["loans"])) for x in got["unassigned"]] == [(odd, sorted([phone, laptop]))]
    ok(client.post(f"{API}/obligations/{phone}/payments", headers=h, json={"transactionId": odd}), 201)
    # another change rebuilds the links: the pick stays
    ok(client.patch(f"{API}/obligations/{laptop}", headers=h, json={"name": "Рассрочка ноутбук Lenovo"}))
    got = ok(client.get(f"{API}/loans", headers=h))
    assert got["unassigned"] == []
    assert odd in [p["transactionId"] for p in loan(client, h, phone)["payments"]]


def test_an_early_repayment_lowers_the_debt_and_not_the_ability_to_pay(client, kaspi):
    h, phone, laptop, pay = kaspi
    pay("2026-09-15", PHONE)
    pay("2026-09-15", LAPTOP)
    odd = pay("2026-09-25", 50_000)
    ok(client.post(f"{API}/obligations/{phone}/payments", headers=h, json={"transactionId": odd}), 201)
    x = loan(client, h, phone)
    assert (x["plannedPaid"], x["extraPaid"], x["debtLeft"]) == (PHONE, 50_000, 200_000 - PHONE - 50_000)
    # 121 438 ₸ left at 28 562 ₸ a month, October's payment still to come: 5 payments, the last in February
    assert x["closesAt"] == "2027-02"
    with SessionLocal() as db:
        u = user_of(db, h, client)
        m = dti.month(db, u, "2026-09")
        assert (m.debt, m.extra) == ((PHONE + LAPTOP) * 100, 50_000 * 100)  # planned only
        assert sum(p.amount for p in m.payments) == m.debt
        t = analytics.month(db, u, "2026-09")
        assert t.debt_extra == 50_000 * 100
        assert t.expense == (PHONE + LAPTOP) * 100  # an early repayment is not spending
        assert sum(t.by_category.values()) == t.expense
        # the forecast reads spending by the same rule
        ctx = ledger.build_context(db, u, date(2026, 10, 20))
        assert round(forecast._month_expense(ctx, "2026-09") * 100) == t.expense
        # cards read it too
        s = Snapshot(db, u)
        sept = db.query(Transaction).filter(Transaction.user_id == u.id, Transaction.booked_on >= date(2026, 9, 1),
                                            Transaction.booked_on <= date(2026, 9, 30))
        assert sum(s.spent(t2) or 0 for t2 in sept) == t.expense
    tot = ok(client.get(f"{API}/transactions/totals", headers=h,
                        params={"date_from": "2026-09-01", "date_to": "2026-09-30"}))
    assert (tot["expense"], tot["debtExtra"]) == (PHONE + LAPTOP, 50_000)
    summary = ok(client.get(f"{API}/dashboard/summary", headers=h, params={"month": "2026-09"}))
    assert (summary["expense"], summary["debtExtra"]) == (PHONE + LAPTOP, 50_000)


def test_one_payment_above_the_plan_is_split_and_the_parts_add_up(client, kaspi):
    h, phone, _laptop, pay = kaspi
    big = pay("2026-09-15", 40_000)
    ok(client.post(f"{API}/obligations/{phone}/payments", headers=h, json={"transactionId": big}), 201)
    p = loan(client, h, phone)["payments"][0]
    assert (p["planned"], p["extra"], p["planned"] + p["extra"]) == (PHONE, 40_000 - PHONE, p["paid"])


def test_an_early_repayment_does_not_pay_the_coming_instalment(client, kaspi):
    h, phone, _laptop, pay = kaspi
    early = pay("2026-10-05", 30_000)
    ok(client.post(f"{API}/obligations/{phone}/payments", headers=h, json={"transactionId": early}), 201)
    ob = next(o for o in ok(client.get(f"{API}/obligations", headers=h)) if o["id"] == phone)
    assert ob["paidByMonth"].get("2026-10", 0) == 0
    assert ob["leftByMonth"].get("2026-10", PHONE) == PHONE
    assert loan(client, h, phone)["extraThisMonth"] == 30_000
    with SessionLocal() as db:
        u = user_of(db, h, client)
        o = next(x for x in Snapshot(db, u).obligations if str(x.id) == phone)
        assert Snapshot(db, u).obligation_left_minor(o, "2026-10") == PHONE * 100  # the limit still keeps it


def test_a_payment_close_to_the_plan_is_the_planned_one_even_days_early(client, kaspi):
    h, phone, _laptop, pay = kaspi
    t = pay("2026-09-03", PHONE + 400)  # within 5 %, 12 days before the due day
    p = loan(client, h, phone)["payments"][0]
    assert (p["transactionId"], p["planned"], p["extra"]) == (t, PHONE, 400)


def test_payments_before_the_typed_day_do_not_lower_the_debt_again(client, kaspi):
    h, phone, _laptop, pay = kaspi
    pay("2026-08-15", PHONE)
    pay("2026-09-15", PHONE)
    assert loan(client, h, phone)["debtLeft"] == 200_000 - PHONE
    # typing the same debt again keeps its day; a new debt is true today
    ok(client.patch(f"{API}/obligations/{phone}", headers=h, json={"debtLeft": 200_000}))
    assert loan(client, h, phone)["debtTypedOn"] == "2026-09-01"
    ok(client.patch(f"{API}/obligations/{phone}", headers=h, json={"debtLeft": 150_000}))
    x = loan(client, h, phone)
    assert (x["debtTypedOn"], x["debtLeft"]) == ("2026-10-20", 150_000)
    r = client.patch(f"{API}/obligations/{phone}", headers=h, json={"debtLeft": 1, "debtLeftOn": "2026-12-01"})
    assert r.status_code == 422


def test_a_credit_with_a_rate_pays_interest_first(client, new_user):
    h = new_user
    card = ok(client.post(f"{API}/accounts", headers=h, json={"bank": "K", "name": "C", "kind": "current",
                                                               "balance": 0}), 201)
    ob = ok(client.post(f"{API}/obligations", headers=h, json={
        "name": "Кредит наличными", "kind": "credit", "amount": 50_000, "dayOfMonth": 10, "interestRate": 24,
        "debtLeft": 1_000_000, "debtLeftOn": "2026-09-01"}), 201)
    ok(client.post(f"{API}/obligations/{ob['id']}/match-rules", headers=h, json={"pattern": "погашение кредита"}), 201)
    ok(client.post(f"{API}/transactions", headers=h, json={"accountId": card["id"], "date": "2026-09-10",
                                                           "amount": -50_000, "merchant": "Погашение кредита",
                                                           "category": "credit"}), 201)
    x = loan(client, h, ob["id"])
    # 2 % of 1 000 000 is interest, the rest lowers the debt
    assert (x["interest"], x["debtLeft"], x["debtEstimated"]) == (20_000, 970_000, True)
    assert loans.months_to_close(970_000, 50_000, 24) == 25  # ln(1 / (1 − 0,02·19,4)) / ln 1,02 ≈ 24,8


def test_the_debt_left_has_one_owner(client, kaspi):
    """The currency position and assets read plan_money.debt_left_minor: the same debt as GET /loans."""
    h, phone, _laptop, pay = kaspi
    pay("2026-09-15", PHONE)
    with SessionLocal() as db:
        u = user_of(db, h, client)
        from app.services import plan_money as pm
        o = next(x for x in Snapshot(db, u).obligations if str(x.id) == phone)
        assert pm.debt_left_minor(db, o) == loan(client, h, phone)["debtLeft"] * 100


def test_other_obligations_keep_the_most_specific_mask(client, new_user):
    """Only loans are told apart by amount: a rent and a utility with the same mask behave as before."""
    h = new_user
    card = ok(client.post(f"{API}/accounts", headers=h, json={"bank": "K", "name": "C", "kind": "current",
                                                               "balance": 0}), 201)
    a = ok(client.post(f"{API}/obligations", headers=h, json={"name": "Аренда", "kind": "rent", "amount": 100_000,
                                                              "dayOfMonth": 1}), 201)
    b = ok(client.post(f"{API}/obligations", headers=h, json={"name": "ЖКУ", "kind": "utility", "amount": 20_000,
                                                              "dayOfMonth": 1}), 201)
    ok(client.post(f"{API}/obligations/{a['id']}/match-rules", headers=h, json={"pattern": "перевод*иван"}), 201)
    ok(client.post(f"{API}/obligations/{b['id']}/match-rules", headers=h, json={"pattern": "перевод"}), 201)
    ok(client.post(f"{API}/transactions", headers=h, json={"accountId": card["id"], "date": "2026-10-01",
                                                           "amount": -20_000, "merchant": "Перевод Иван",
                                                           "category": "other"}), 201)
    assert ok(client.get(f"{API}/loans", headers=h))["unassigned"] == []
    obs = {o["id"]: o for o in ok(client.get(f"{API}/obligations", headers=h))}
    assert (obs[a["id"]]["linkedOperations"], obs[b["id"]]["linkedOperations"]) == (1, 0)


def test_loan_card_has_schedule_next_payment_and_penalty(client, kaspi):
    h, phone, laptop, pay = kaspi
    x = loan(client, h, phone)
    assert x["lateFee"] is None and x["lateRateDay"] is None and x["lateExample"] is None  # not stated: never invented
    assert x["next"]["date"] == "2026-10-15" or x["next"]["date"].startswith("2026-1")
    rows = x["schedule"]
    assert rows and rows[-1]["left"] == 0
    assert all(r["interest"] == 0 for r in rows)  # an instalment has no interest
    assert [r["n"] for r in rows] == list(range(1, len(rows) + 1))
    assert sum(r["principal"] for r in rows) == x["debtLeft"]
    ok(client.patch(f"{API}/obligations/{phone}", headers=h, json={"lateFee": 5_000, "lateRateDay": 0.5}))
    y = loan(client, h, phone)
    assert y["lateFee"] == 5_000 and y["lateRateDay"] == 0.5
    assert y["lateExample"] == pytest.approx(5_000 + PHONE * 0.5 / 100 * 10, abs=1)
    ok(client.patch(f"{API}/obligations/{phone}", headers=h, json={"lateFee": None}))
    assert loan(client, h, phone)["lateFee"] is None


def test_prepay_what_if_shortens_the_term(client, kaspi):
    h, phone, laptop, pay = kaspi
    r = ok(client.post(f"{API}/loans/{phone}/prepay", headers=h, json={"amount": 50_000}))
    assert r["monthsAfter"] < r["monthsBefore"] and r["paid"] == 50_000
    # a loan without a typed debt cannot be calculated
    assert client.post(f"{API}/loans/{laptop}/prepay", headers=h, json={"amount": 1000}).status_code == 422


def test_prepay_on_a_day_says_whether_the_money_lasts(client, kaspi):
    h, phone, laptop, pay = kaspi
    day = "2026-10-30"
    small = ok(client.post(f"{API}/loans/{phone}/prepay", headers=h, json={"amount": 1_000, "on": day}))
    assert small["gap"]["until"] > day and small["gap"]["minDate"]
    assert small["monthsAfter"] <= small["monthsBefore"]
    huge = ok(client.post(f"{API}/loans/{phone}/prepay", headers=h, json={"amount": 50_000_000, "on": day}))
    # the whole debt leaves the account: the lowest point is lower, and the forecast still says there is no gap
    assert huge["gap"]["minBalance"] < small["gap"]["minBalance"]
    assert huge["gap"]["firstNegative"] is None and huge["gap"]["firstNegativeWithout"] is None
    # without the day there is no check, as before
    assert ok(client.post(f"{API}/loans/{phone}/prepay", headers=h, json={"amount": 1_000}))["gap"] is None


def test_two_loans_that_fit_alike_are_a_question_not_a_guess(client, new_user):
    h = new_user
    card = ok(client.post(f"{API}/accounts", headers=h, json={"bank": "Kaspi", "name": "Gold", "kind": "current",
                                                               "balance": 500_000}), 201)
    a, b = (ok(client.post(f"{API}/obligations", headers=h, json={
        "name": name, "kind": "installment", "amount": 20_000, "dayOfMonth": day, "debtLeft": 100_000,
        "debtLeftOn": "2026-09-01"}), 201) for name, day in (("Холодильник", 15), ("Пылесос", 16)))
    for ob in (a, b):
        ok(client.post(f"{API}/obligations/{ob['id']}/match-rules", headers=h, json={"pattern": "каспи кредит"}), 201)
    tx = ok(client.post(f"{API}/transactions", headers=h, json={"accountId": card["id"], "date": "2026-09-15",
                                                                "amount": -20_000, "merchant": "Каспи Кредит",
                                                                "category": "credit"}), 201)
    got = ok(client.get(f"{API}/loans", headers=h))
    assert [(x["transactionId"], sorted(x["loans"])) for x in got["unassigned"]] == [(tx["id"], sorted([a["id"], b["id"]]))]
    # due days far apart tell the loans apart again
    ok(client.patch(f"{API}/obligations/{b['id']}", headers=h, json={"dayOfMonth": 28}))
    assert ok(client.get(f"{API}/loans", headers=h))["unassigned"] == []


def test_the_import_report_asks_about_the_payments_of_this_statement(client, new_user):

    from app.parsers.base import ParsedRow, ParsedStatement
    from app.services import statements
    from app.services.imports import import_statement

    h = new_user
    for name in ("Холодильник", "Пылесос"):
        ob = ok(client.post(f"{API}/obligations", headers=h, json={
            "name": name, "kind": "installment", "amount": 20_000, "dayOfMonth": 15, "debtLeft": 100_000,
            "debtLeftOn": "2026-09-01"}), 201)
        ok(client.post(f"{API}/obligations/{ob['id']}/match-rules", headers=h, json={"pattern": "каспи кредит"}), 201)
    with SessionLocal() as db:
        u = user_of(db, h, client)
        rows = [ParsedRow(date(2026, 10, 15), -20_000 * 100, "Каспи Кредит"), ParsedRow(date(2026, 10, 16), -3_000 * 100, "MAGNUM")]
        b = import_statement(db, u, ParsedStatement(bank="Kaspi Bank", account_name="Kaspi Gold", rows=rows,
                                                    closing_balance_minor=0, period_from=date(2026, 10, 1),
                                                    period_to=date(2026, 10, 19)))
        db.commit()
        r = statements.report(b, db=db)
    q, = r.loanQuestions
    assert (q.amount, q.merchant, len(q.loans)) == (20_000, "Каспи Кредит", 2)
    assert {x.name for x in q.loans} == {"Холодильник", "Пылесос"} and all(x.payment == 20_000 for x in q.loans)
