"""Sources of truth (docs/architecture/sources-of-truth.md): a number shown in several places has one owner, and every
consumer reads the owner's answer. Step 1 of the migration plan: the invariants are written down before any code moves.

Invariants that the known duplicates still break are marked xfail(strict=True) with the plan step that removes the
duplicate: once the step is done the test passes, strict xfail turns that into a failure, and the marker is dropped.

The data: a salary in dollars that came as a transfer ("Перевод от Upwork", category "transfers") and that the user
marked as a salary by hand, spending and a loan payment in tenge, and later a move between the user's own accounts."""
import json
import re
import uuid
from datetime import date
from pathlib import Path
from typing import get_args

import pytest

from app.core.config import as_of
from app.core.db import SessionLocal
from app.domain import context, forecast, income_model, resilience, spend_models
from app.insights import settings as insight_settings
from app.insights.evaluators.plan import r041
from app.insights.snapshot import Snapshot
from app.models import FxRateHistory, Obligation, User
from app.parsers.base import ParsedRow, ParsedStatement
from app.schemas import TxKind
from app.services import allocations, analytics, dti, fx, ledger, matching
from app.services import money_plan as money_plan_svc
from app.services.imports import import_statement
from tests.conftest import API
from tests.test_fx import rates  # noqa: F401 (USD 450 on 2026-10-01, 470 today)

SEPT = (date(2026, 9, 1), date(2026, 9, 30))
SEPT_RATE = 460.0
SALARY_USD = (480_00, 587_50)  # minor units
SALARY_KZT = round(sum(SALARY_USD) * SEPT_RATE)  # 491 050 ₸ in minor units
FRONT_SRC = Path(__file__).resolve().parents[2] / "frontend" / "src"


@pytest.fixture()
def september_rate(rates):  # noqa: F811
    with SessionLocal() as db:
        db.add(FxRateHistory(currency="USD", rate_date=SEPT[0], rate=SEPT_RATE))
        db.commit()
    yield
    with SessionLocal() as db:  # later tests expect no rate history on these days
        db.query(FxRateHistory).filter(FxRateHistory.rate_date.in_([SEPT[0], date(2026, 10, 1), as_of()])).delete()
        db.commit()


@pytest.fixture()
def person(client, september_rate):
    """A fresh user with the September data, deleted afterwards (dollar operations left behind would make the rate
    backfill of other tests ask for more days)."""
    email = f"sot-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": "secret-test-12", "name": "Т"})
    h = {"Authorization": f"Bearer {r.cookies['session']}"}
    with SessionLocal() as db:
        u = db.query(User).filter_by(email=email).one()
        import_statement(db, u, ParsedStatement(bank="Kaspi Bank", account_name="Kaspi USD", currency="USD", rows=[
            ParsedRow(date(2026, 9, 3), SALARY_USD[0], "Перевод от Upwork", currency="USD"),
            ParsedRow(date(2026, 9, 19), SALARY_USD[1], "Перевод от Upwork", currency="USD")]))
    for t in client.get(f"{API}/transactions", headers=h).json():
        assert client.patch(f"{API}/transactions/{t['id']}", headers=h, json={"category": "transfers"}).status_code == 200
        assert client.patch(f"{API}/transactions/{t['id']}/kind", headers=h,
                            json={"kind": "income_salary"}).status_code == 200
    card = client.post(f"{API}/accounts", headers=h, json={"bank": "K", "name": "Карта", "kind": "current",
                                                           "balance": 0}).json()
    for day, amount, merchant, category in [("2026-09-10", -119_836, "Кредит", "credit"),
                                            ("2026-09-12", -45_000, "Магнум", "food")]:
        r = client.post(f"{API}/transactions", headers=h, json={"accountId": card["id"], "date": day, "amount": amount,
                                                                "merchant": merchant, "category": category})
        assert r.status_code in (200, 201), r.text
    yield h, email
    assert client.post(f"{API}/me/delete-account", headers=h, json={"password": "secret-test-12"}).status_code == 200


def _user(db, email: str) -> User:
    return db.query(User).filter_by(email=email).one()


def _september(client, h) -> dict:
    """Every number of September that the screens and engines show, in minor units of tenge."""
    summary = client.get(f"{API}/dashboard/summary", headers=h, params={"month": "2026-09"}).json()
    dti = next(p for p in client.get(f"{API}/obligations/dti-history", headers=h).json() if p["month"] == "2026-09")
    return {"income": round(summary["income"] * 100), "expense": round(summary["expense"] * 100),
            "dti_income": round(dti["income"] * 100), "dti_debt": round(dti["debt"] * 100), "dti": dti["dti"]}


# ---- income of a period: services/analytics.py is the owner

def test_dti_income_is_the_owners_received_income(client, person):
    h, email = person
    got = _september(client, h)
    with SessionLocal() as db:
        u = _user(db, email)
        owner = analytics.received_income(db, u, *SEPT)
        assert owner == SALARY_KZT  # the dollar salary at the rate of its day, the type set by hand counts
        assert got["dti_income"] == owner
        assert Snapshot(db, u).income_minor(*SEPT) == owner  # the smart cards R081, A003, A004


def test_dashboard_income_equals_dti_income_when_all_income_is_earned(client, person):
    h, _ = person
    got = _september(client, h)
    assert got["income"] == got["dti_income"] == SALARY_KZT
    assert got["expense"] == 119_836_00 + 45_000_00


def test_a_move_between_own_accounts_changes_no_number(client, person):
    h, email = person
    before = _september(client, h)
    with SessionLocal() as db:
        u = _user(db, email)
        engine_before = context.monthly_totals(ledger.build_context(db, u, as_of()), 2)["2026-09"]
        import_statement(db, u, ParsedStatement(bank="Kaspi Bank", account_name="Kaspi Gold", currency="KZT", rows=[
            ParsedRow(date(2026, 9, 20), -100_000_00, "Перевод между своими счетами", internal=True)]))
        import_statement(db, u, ParsedStatement(bank="Kaspi Bank", account_name="Kaspi Депозит", currency="KZT", rows=[
            ParsedRow(date(2026, 9, 20), 100_000_00, "Перевод между своими счетами", internal=True)]))
    assert _september(client, h) == before
    with SessionLocal() as db:
        u = _user(db, email)
        assert analytics.received_income(db, u, *SEPT) == SALARY_KZT
        assert Snapshot(db, u).income_minor(*SEPT) == SALARY_KZT
        assert context.monthly_totals(ledger.build_context(db, u, as_of()), 2)["2026-09"] == engine_before


def test_month_result_card_r041_equals_the_overview(client, person):
    h, email = person
    got = _september(client, h)
    with SessionLocal() as db:
        sig = r041(Snapshot(db, _user(db, email)))
    assert sig.values["income"]["value_minor"] == got["income"]
    assert sig.values["expense"]["value_minor"] == got["expense"]


def test_engine_month_totals_equal_the_overview(client, person):
    """context.monthly_totals (resilience index) and the forecast read income and spending by the owner's rules: earned
    income as for debt-to-income, spending as on the overview (a refund lowers it, money from a person is not spending)."""
    h, email = person
    card = next(a for a in client.get(f"{API}/accounts", headers=h).json() if a["name"] == "Карта")
    for day, amount, merchant, category, kind in [("2026-09-14", 10_000, "Перевод от Аси", "transfers", None),
                                                  ("2026-09-15", 5_000, "Возврат Магнум", "food", "expense")]:
        r = client.post(f"{API}/transactions", headers=h, json={"accountId": card["id"], "date": day, "amount": amount,
                                                                "merchant": merchant, "category": category})
        assert r.status_code in (200, 201), r.text
        if kind:
            assert client.patch(f"{API}/transactions/{r.json()['id']}/kind", headers=h, json={"kind": kind}).status_code == 200
    got = _september(client, h)
    assert got["expense"] == (119_836 + 45_000 - 5_000) * 100
    with SessionLocal() as db:
        u = _user(db, email)
        ctx = ledger.build_context(db, u, as_of())
        earned = analytics.received_income(db, u, *SEPT)
    month = context.monthly_totals(ctx, 2)["2026-09"]
    assert earned == SALARY_KZT  # the money from a person is income on the overview, not earned income
    assert round(month["income"] * 100) == earned
    assert round(month["expense"] * 100) == got["expense"]
    assert round(month["debt"] * 100) == got["dti_debt"]
    assert round(forecast._month_expense(ctx, "2026-09") * 100) == got["expense"]
    # the paydays the spending model sees are the salary days, typed by hand in dollars
    paydays = [d for d, _ in spend_models.series(ctx.txs, ctx.as_of).incomes]
    assert paydays == [date(2026, 9, 3), date(2026, 9, 19)]


def test_resilience_falls_back_on_earned_income(client, person):
    """Without confirmed payouts the resilience index takes the income of the last months from the operations: a salary
    typed by hand in dollars counts (it was read as no income at all)."""
    _, email = person
    with SessionLocal() as db:
        ctx = ledger.build_context(db, _user(db, email), as_of())
    assert ctx.income_payouts == []
    assert resilience._monthly_income(ctx) == pytest.approx(SALARY_KZT / 100)  # September only: one month with income
    income = next(c for c in resilience.compute(ctx, 0.0).components if c["key"] == "income")
    assert income["value"] == "1 из 3 мес."


def test_salary_split_proposals_see_a_dollar_salary(client, person):
    h, email = person
    with SessionLocal() as db:
        u = _user(db, email)
        import_statement(db, u, ParsedStatement(bank="Kaspi Bank", account_name="Kaspi USD", currency="USD", rows=[
            ParsedRow(date(2026, 10, 15), 500_00, "Перевод от Upwork", currency="USD")]))
    new = next(t for t in client.get(f"{API}/transactions", headers=h).json() if t["date"] == "2026-10-15")
    assert client.patch(f"{API}/transactions/{new['id']}/kind", headers=h, json={"kind": "income_salary"}).status_code == 200
    with SessionLocal() as db:
        ops = allocations.income_ops(Snapshot(db, _user(db, email)))
    assert int(new["id"]) in {t.id for t in ops}


def test_one_list_of_income_types():
    """domain/operation_types.INCOME_KINDS is the one list: every income type of the API is in it, and no other module
    keeps its own set of income types (a copy once left the interest out of "the payout came")."""
    api_income = {k for k in get_args(TxKind) if k.startswith("income")}
    assert analytics.INCOME_KINDS == api_income
    app_dir = Path(analytics.__file__).resolve().parents[1]
    copies = [str(p.relative_to(app_dir)) for p in app_dir.rglob("*.py")
              if p.name != "operation_types.py" and p.parent.name != "schemas"
              and re.search(r"[\[({][^\])}]*\"income_salary\"", p.read_text(encoding="utf-8"))]
    assert copies == []


@pytest.mark.parametrize("kind, category, amount, received", [
    ("income_salary", "transfers", 100, True), ("income_other", "other", 100, True),
    ("income_interest", "other", 100, True), ("income", "other", 100, True),
    (None, "income", 100, True), (None, "transfers", 100, False), ("transfer_third_party", "income", 100, False),
    ("expense", "income", 100, False), ("income_salary", "income", -100, False)])
def test_what_counts_as_received_income(kind, category, amount, received):
    assert analytics.is_received_income(kind, category, amount) is received


def test_deposit_interest_is_received_income(client, person):
    """The owner's decision (2026-12-10): interest on a deposit is received income, in the totals and in the debt ratio."""
    h, email = person
    with SessionLocal() as db:
        import_statement(db, _user(db, email), ParsedStatement(
            bank="Kaspi Bank", account_name="Kaspi Депозит", currency="KZT",
            rows=[ParsedRow(date(2026, 9, 30), 12_345_00, "Вознаграждение по депозиту")]))
    t = next(t for t in client.get(f"{API}/transactions", headers=h).json() if t["date"] == "2026-09-30")
    assert client.patch(f"{API}/transactions/{t['id']}/kind", headers=h, json={"kind": "income_interest"}).status_code == 200
    got = _september(client, h)
    assert got["dti_income"] == got["income"] == SALARY_KZT + 12_345_00
    with SessionLocal() as db:
        assert analytics.received_income(db, _user(db, email), *SEPT) == SALARY_KZT + 12_345_00


def test_a_payout_counts_as_arrived_by_an_interest_operation(client, person):
    """"The payout came" (services/money_plan.awaited_payouts) reads the same income types: an interest payout the
    user confirmed is not awaited once an operation of the interest type arrived."""
    h, email = person
    day = as_of().day
    r = client.post(f"{API}/income-sources", headers=h, json={"name": "Проценты по депозиту", "amount": 10_000,
                                                              "dayOfMonth": day, "kind": "other"})
    assert r.status_code == 201, r.text
    with SessionLocal() as db:
        assert [i.name for i, _ in money_plan_svc.awaited_payouts(Snapshot(db, _user(db, email)))] == ["Проценты по депозиту"]
        import_statement(db, _user(db, email), ParsedStatement(
            bank="Kaspi Bank", account_name="Kaspi Депозит", currency="KZT",
            rows=[ParsedRow(as_of(), 10_000_00, "Проценты по депозиту")]))
    t = next(t for t in client.get(f"{API}/transactions", headers=h).json() if t["merchant"] == "Проценты по депозиту")
    assert client.patch(f"{API}/transactions/{t['id']}/kind", headers=h, json={"kind": "income_interest"}).status_code == 200
    with SessionLocal() as db:
        assert money_plan_svc.awaited_payouts(Snapshot(db, _user(db, email))) == []


# ---- currency: services/fx.py is the owner

def test_an_operation_converts_alike_in_every_consumer(client, person):
    """An event in another currency is worth tenge at the rate of its day, whoever reads it."""
    _, email = person
    with SessionLocal() as db:
        u = _user(db, email)
        s = Snapshot(db, u)
        ctx = ledger.build_context(db, u, as_of())
        usd = [t for t in s.transactions if t.currency == "USD"]
        assert usd
        for t in usd:
            day, amount = s.day(t), s.amount(t)
            owner = round(amount * fx.factor_on(db, "USD", day))
            assert fx.event_kzt(db, amount, "USD", day) == owner
            assert analytics.in_tenge(db, amount, "USD", day) == owner
            assert s.tenge(t) == owner
            assert matching.kzt_minor(db, t) == -owner
            assert [x.amount for x in ctx.txs if x.on == day and x.currency == "USD"] == [owner / 100]


def test_a_state_now_converts_at_the_latest_rate(september_rate):
    with SessionLocal() as db:
        assert fx.now_kzt(db, 100_00, "USD") == round(100_00 * fx.factor(db, "USD")) == 470_00 * 100
        assert fx.now_kzt(db, 100_00, "KZT") == 100_00


def test_no_event_conversion_turns_a_missing_rate_into_zero():
    with SessionLocal() as db:
        assert fx.factor(db, "JPY") is None  # no rate was ever published in the tests
        assert fx.event_kzt(db, 1_000_00, "JPY", SEPT[0]) is None
        assert fx.now_kzt(db, 1_000_00, "JPY") is None
        assert analytics.in_tenge(db, 1_000_00, "JPY", SEPT[0]) is None


def test_the_engine_leaves_out_an_operation_without_a_rate(client):
    """The forecast and the resilience index do not read an operation without any rate as 0 ₸: it is left out and
    counted, as the month totals count it in `unpriced`."""
    email = f"sot-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": "secret-test-12", "name": "Т"})
    h = {"Authorization": f"Bearer {r.cookies['session']}"}
    try:
        with SessionLocal() as db:
            assert fx.factor(db, "RUB") is None  # the tests publish USD and EUR only
            u = _user(db, email)
            import_statement(db, u, ParsedStatement(bank="Kaspi Bank", account_name="Kaspi RUB", currency="RUB", rows=[
                ParsedRow(date(2026, 9, 10), -5_000_00, "Магазин", currency="RUB")]))
            ctx = ledger.build_context(db, u, as_of())
            assert ctx.unpriced == 1 and [t for t in ctx.txs if t.currency == "RUB"] == []
            assert analytics.month(db, u, "2026-09").unpriced == 1
    finally:
        assert client.post(f"{API}/me/delete-account", headers=h, json={"password": "secret-test-12"}).status_code == 200


def test_only_the_owners_read_raw_rates():
    """Conversions go through services/fx (events and states) or services/accounts (the balance of an account with its
    rate and revaluation); a copy of the "rate of the day, else the latest" rule elsewhere is a new source of truth."""
    app_dir = Path(analytics.__file__).resolve().parents[1]
    allowed = {"services/fx.py", "services/nbk.py", "services/accounts.py"}
    copies = [str(p.relative_to(app_dir)) for p in app_dir.rglob("*.py") if str(p.relative_to(app_dir)) not in allowed
              and re.search(r"\brate_on\(|fx\.latest\(", p.read_text(encoding="utf-8"))]
    assert copies == []


# ---- a plan item in a currency without a rate does not exist (the owner's decision, SoT-008)

PLAN_ITEMS = [("/obligations", {"name": "Netflix", "kind": "subscription", "amount": 10, "dayOfMonth": 5}),
              ("/income-sources", {"name": "Фриланс", "amount": 500, "dayOfMonth": 10}),
              ("/planned-payments", {"name": "Отпуск", "amount": 300, "dueOn": "2026-12-01"})]


@pytest.mark.parametrize("path, body", PLAN_ITEMS)
def test_a_plan_item_cannot_be_created_or_moved_into_a_currency_without_a_rate(client, new_user, path, body):
    with SessionLocal() as db:
        assert fx.factor(db, "RUB") is None  # the tests publish USD and EUR only
    assert client.post(f"{API}{path}", headers=new_user, json={**body, "currency": "RUB"}).status_code == 422
    item = client.post(f"{API}{path}", headers=new_user, json=body)
    assert item.status_code == 201, item.text
    r = client.patch(f"{API}{path}/{item.json()['id']}", headers=new_user, json={"currency": "RUB"})
    assert r.status_code == 422
    got = next(x for x in client.get(f"{API}{path}", headers=new_user).json() if x["id"] == item.json()["id"])
    assert got["currency"] == "KZT"


def test_detected_payments_keep_their_currency_and_skip_one_without_a_rate(client, person):
    """A payment found in the statements is proposed in the currency it is paid in (it was stored as tenge with the
    dollar amount), and never in a currency without a rate."""
    _, email = person
    rows = {"USD": [ParsedRow(date(2026, m, 7), -15_99, "Netflix.com", currency="USD") for m in (7, 8, 9)],
            "RUB": [ParsedRow(date(2026, m, 9), -299_00, "Yandex Plus", currency="RUB") for m in (7, 8, 9)]}
    with SessionLocal() as db:
        u = _user(db, email)
        for cur, ops in rows.items():
            import_statement(db, u, ParsedStatement(bank="Kaspi Bank", account_name=f"Kaspi {cur}", currency=cur, rows=ops))
        found = {o.name: (o.currency, o.amount_minor) for o in db.query(Obligation).filter_by(user_id=u.id, detected=True)}
    assert found.get("Netflix.com") == ("USD", 15_99)
    assert "Yandex Plus" not in found


def test_a_plan_item_without_a_rate_is_a_logged_error_not_a_silent_zero(caplog):
    with SessionLocal() as db, caplog.at_level("ERROR", logger="app.services.fx"):
        assert fx.kzt(db, 1_000_00, "JPY") == 0
    assert any("JPY" in r.getMessage() and r.levelname == "ERROR" for r in caplog.records)


# ---- debt-to-income: one calculation (services/dti, SoT-009)

def _cards(email: str) -> tuple:
    from app.insights.signals import REGISTRY

    with SessionLocal() as db:
        s = Snapshot(db, _user(db, email))
        return REGISTRY["R081"](s), REGISTRY["A004"](s), dti.expected_minor(db, s.user), s.income_floor_minor


def test_the_debt_cards_show_the_screens_point_of_last_month(client, person):
    h, email = person
    point = next(p for p in client.get(f"{API}/obligations/dti-history", headers=h).json() if p["month"] == "2026-09")
    assert (point["status"], point["dti"]) == ("ok", round(119_836_00 / SALARY_KZT, 3))
    r081, a004, _, _ = _cards(email)
    assert r081.ready and r081.values["debtRatio"] == point["dti"]
    assert r081.values["payments"]["value_minor"] == round(point["debt"] * 100)
    assert r081.values["income"]["value_minor"] == round(point["income"] * 100)
    assert r081.triggered is False  # 24 % is below 30 %
    assert a004.ready and a004.triggered is False
    assert a004.values["payments"]["value_minor"] == round(point["debt"] * 100)
    pays = client.get(f"{API}/obligations/dti-payments", headers=h, params={"month": "2026-09"}).json()
    assert [f"transaction:{p['id']}" for p in pays] == r081.evidence_ids


def test_an_incomplete_month_is_measured_against_the_cautious_income(client, person):
    """The owner's decision (2026-12-10): "the month's income is incomplete" below half of the lower bound of the
    confirmed payouts. 491 050 ₸ against 900 000 ₸ cautious is complete; against 1 200 000 ₸ in full it was not."""
    h, email = person
    r = client.post(f"{API}/income-sources", headers=h, json={"name": "Upwork", "amount": 1_200_000, "amountMin": 900_000,
                                                              "dayOfMonth": 3})
    assert r.status_code == 201, r.text
    point = next(p for p in client.get(f"{API}/obligations/dti-history", headers=h).json() if p["month"] == "2026-09")
    assert (point["status"], point["expectedIncome"]) == ("ok", 900_000)
    r081, a004, expected, floor = _cards(email)
    assert expected == floor == 900_000_00
    assert r081.ready and a004.triggered is False
    r = client.patch(f"{API}/income-sources/{r.json()['id']}", headers=h, json={"amountMin": 1_000_000,
                                                                                 "amount": 1_200_000})
    assert r.status_code == 200, r.text
    point = next(p for p in client.get(f"{API}/obligations/dti-history", headers=h).json() if p["month"] == "2026-09")
    assert (point["status"], point["dti"]) == ("incomplete_income", None)  # 491 050 < 500 000
    r081, a004, _, _ = _cards(email)
    assert r081.ready is False and a004.triggered


# ---- debt-to-income: one set of thresholds

def _resilience_dti_status(dti: float) -> str:
    income = 100_000.0
    ctx = ledger.Context(as_of=as_of(), balance=1_000_000.0, obligations=[ledger.Ob("Кредит", "credit", dti * income, 10)],
                         incomes=[], txs=[], cat_names={}, cat_fx={},
                         payouts=[income_model.monthly_payout("Зарплата", income, 5, confirmed=True, detected=False)])
    comp = next(c for c in resilience.compute(ctx, 0.0).components if c["key"] == "dti")
    return comp["status"]


def test_resilience_reads_the_debt_ratio_it_is_given():
    assert _resilience_dti_status(0.1) == "ok" and _resilience_dti_status(0.6) == "risk"


BOUNDS = [(0.0, "ok"), (0.25, "ok"), (0.299, "ok"), (0.30, "warn"), (0.40, "warn"), (0.499, "warn"),
          (0.50, "risk"), (0.60, "risk")]


@pytest.mark.parametrize("ratio, expected", BOUNDS)
def test_debt_ratio_thresholds_are_30_and_50_percent(ratio, expected):
    """The owner's decision (2026-12-10, SoT-007): comfortable below 30 % of income, a risk from 50 %."""
    assert (dti.OK_BELOW, dti.RISK_FROM) == (0.30, 0.50)
    assert dti.level(ratio) == expected


@pytest.mark.parametrize("ratio, expected", BOUNDS)
def test_debt_ratio_thresholds_agree_between_the_index_and_the_screen(ratio, expected):
    assert _resilience_dti_status(ratio) == expected


def test_the_debt_card_starts_from_the_same_threshold():
    """R081 warns above the user's own cap; by default it is the service-wide comfortable bound."""
    assert insight_settings.DEFAULTS["debtCap"]["value"] == dti.OK_BELOW
    assert insight_settings.for_user(None).debtCap == dti.OK_BELOW


# ---- step 8: the screens read the totals from the API instead of adding up rows

def _totals(client, h, **params) -> dict:
    r = client.get(f"{API}/transactions/totals", headers=h, params=params)
    assert r.status_code == 200, r.text
    return {k: round(v * 100) if k != "unconverted" else v for k, v in r.json().items()}


def test_the_list_totals_are_the_overviews_month(client, person):
    h, _ = person
    got = _september(client, h)
    t = _totals(client, h, date_from="2026-09-01", date_to="2026-09-30")
    assert (t["income"], t["expense"], t["own"], t["unconverted"]) == (got["income"], got["expense"], 0, 0)


def test_the_list_totals_follow_the_owners_rules(client, person):
    """A refund typed "expense" lowers spending; an own move counts once and is neither; a filter by account sums only
    its operations."""
    h, _ = person
    card = next(a for a in client.get(f"{API}/accounts", headers=h).json() if a["name"] == "Карта")
    r = client.post(f"{API}/transactions", headers=h, json={"accountId": card["id"], "date": "2026-09-14",
                                                            "amount": 5_000, "merchant": "Магнум возврат",
                                                            "category": "food"})
    assert r.status_code in (200, 201), r.text
    assert client.patch(f"{API}/transactions/{r.json()['id']}/kind", headers=h,
                        json={"kind": "expense"}).status_code == 200
    with SessionLocal() as db:
        u = db.get(User, int(client.get(f"{API}/me", headers=h).json()["id"]))
        import_statement(db, u, ParsedStatement(bank="Kaspi Bank", account_name="Kaspi Gold", currency="KZT", rows=[
            ParsedRow(date(2026, 9, 20), -100_000_00, "Перевод между своими счетами", internal=True)]))
        import_statement(db, u, ParsedStatement(bank="Kaspi Bank", account_name="Kaspi Депозит", currency="KZT", rows=[
            ParsedRow(date(2026, 9, 20), 100_000_00, "Перевод между своими счетами", internal=True)]))
    t = _totals(client, h, date_from="2026-09-01", date_to="2026-09-30")
    assert (t["income"], t["expense"], t["own"]) == (SALARY_KZT, 119_836_00 + 45_000_00 - 5_000_00, 100_000_00)
    assert _september(client, h)["expense"] == t["expense"]
    t = _totals(client, h, account=card["id"])
    assert (t["income"], t["expense"], t["own"]) == (0, 119_836_00 + 45_000_00 - 5_000_00, 0)


def test_the_overview_money_is_the_servers(client, person):
    """/money-plan gives the money of the overview: savings, total, reserve days, by the explain trace."""
    h, _ = person
    client.post(f"{API}/accounts", headers=h, json={"bank": "K", "name": "Депозит", "kind": "deposit",
                                                    "balance": 300_000})
    assert client.patch(f"{API}/me", headers=h, json={"essentialExpenses": 90_000}).status_code == 200
    mp = client.get(f"{API}/money-plan", headers=h).json()
    acc = mp["accounts"]
    assert acc["savings"] == 300_000 and acc["frozen"] == 0 and acc["reserveDaysWithEarly"] is None
    usable = [a for a in client.get(f"{API}/accounts", headers=h).json()
              if a["confirmed"] and a["kind"] and a.get("currentBalanceKzt") is not None]
    assert acc["total"] == sum(a["currentBalanceKzt"] for a in usable)
    trace = client.get(f"{API}/explain/reserve_days", headers=h).json()
    assert acc["reserveDays"] == trace["value"] is not None
    if mp["plan"]:
        assert round(sum(p["amount"] for p in mp["plan"]["payments"]) * 100) == round(mp["plan"]["committed"] * 100)


def test_the_debt_points_carry_the_level(client, person):
    h, _ = person
    point = next(p for p in client.get(f"{API}/obligations/dti-history", headers=h).json() if p["month"] == "2026-09")
    assert point["level"] == dti.level(point["dti"]) == "ok"
    assert (point["okBelow"], point["riskFrom"]) == (dti.OK_BELOW, dti.RISK_FROM)


# the working-mode screens keep no copy of the server's formulas (step 8); the mock server and the demo mode may
# (api/mock*.ts, the demo store and its tabs have no server to ask)
COPIES = [
    (r"(?<![.\w])dtiStatus\s*\(|0\.3\s*\?\s*\"ok\"|<\s*0\.5\s*\?\s*\"warn\"|yAxis:\s*0\.[35]\b",
     "debt-to-income thresholds: read `level` of /obligations/dti-history"),
    (r"(?<![.\w])(monthTotals|cautiousIncome|safeToSpend|reserveDays)\s*\(",
     "a total the server gives (/transactions/totals, /money-plan, /profile/basis)"),
    (r"\.debtLeft\s*\?\?\s*0|\+\s*inTenge\([^)]*debtLeft",
     "the debt left of loans: read GET /loans (services/loans, SoT-014)"),
]


def test_the_working_screens_keep_no_copy_of_the_servers_figures():
    found = []
    screens = [f for layer in ("app/navigator", "pages", "widgets", "features", "entities", "shared/model", "shared/ui") for f in (FRONT_SRC / layer).rglob("*.ts*")]
    assert len(screens) > 50, "the screens have moved: point this check at them"
    for f in [*screens, FRONT_SRC / "shared" / "lib" / "navigator-live.ts"]:
        if ".test." in f.name:
            continue
        text = f.read_text(encoding="utf-8")
        found += [f"{f.relative_to(FRONT_SRC)}: {why}" for rx, why in COPIES if re.search(rx, text)]
    assert not found, found



# ---- step 9: the engine reads the payments and the money of the screens (SoT-011)

def _ctx(email: str):
    with SessionLocal() as db:
        u = _user(db, email)
        ctx = ledger.build_context(db, u, as_of())
        s = Snapshot(db, u, as_of())
        obs = {o.name: o for o in s.obligations}
        due = {name: {m: s.obligation_due_minor(o, m) for m in ctx_months()} for name, o in obs.items()}
        return ctx, s.gap_pool_minor, due, {o.name: bool(o.confirmed) for o in s.obligations}


def ctx_months() -> list[str]:
    return [ledger.month_key(ledger.add_months(as_of().replace(day=1), k)) for k in range(4)]


def test_the_engine_owes_what_the_limit_owes_month_by_month(client, person):
    """An override of a future month, a payment already partly paid this month: the engine and the daily limit read
    one owner (Snapshot.obligation_due_minor)."""
    h, email = person
    r = client.post(f"{API}/obligations", headers=h, json={"name": "Аренда", "kind": "rent", "amount": 150_000,
                                                           "dayOfMonth": 28})
    assert r.status_code == 201, r.text
    ob = r.json()
    nxt = ctx_months()[1]
    assert client.put(f"{API}/overrides/obligation/{ob['id']}/{nxt}", headers=h,
                      json={"amount": 90_000}).status_code == 200
    ctx, _, due, _ = _ctx(email)
    eng = next(o for o in ctx.obligations if o.name == "Аренда")
    for m in ctx_months():
        assert round(eng.due(m) * 100) == due["Аренда"][m], m
    assert round(eng.due(nxt) * 100) == 90_000_00  # before step 9 the engine took the entered 150 000 ₸


def test_a_found_payment_counts_in_the_forecast_and_is_marked(client, person):
    """The owner's decision (2026-12-10, SoT-011): a payment found in the statements and not confirmed stays in the
    forecast, marked."""
    h, email = person
    ob = client.post(f"{API}/obligations", headers=h, json={"name": "Найденный", "kind": "subscription", "amount": 5_000,
                                                            "dayOfMonth": 2}).json()
    with SessionLocal() as db:
        db.get(Obligation, int(ob["id"])).confirmed = False
        db.commit()
    ctx, _, due, confirmed = _ctx(email)
    eng = next(o for o in ctx.obligations if o.name == "Найденный")
    assert confirmed["Найденный"] is False and eng.confirmed is False
    assert [round(eng.due(m) * 100) for m in ctx_months()] == [due["Найденный"][m] for m in ctx_months()]
    pays = client.get(f"{API}/forecast/balance", headers=h, params={"days": 40}).json()["payments"]
    assert any(p["name"] == "Найденный" and p["confirmed"] is False for p in pays)


def _link_goal(client, h, account_name):
    """A goal linked to the account: its money is for the goal, out of the money of a gap."""
    acc = next(a for a in client.get(f"{API}/accounts", headers=h).json() if a["name"] == account_name)
    r = client.post(f"{API}/goals", headers=h, json={"name": "Отпуск", "target": 1_000_000, "saved": 0, "monthly": 0,
                                                    "deadline": "2027-12", "accountId": acc["id"]})
    assert r.status_code == 201, r.text
    return acc["id"]


def test_the_engine_starts_from_the_money_available_in_a_gap(client, person):
    """Frozen money, a goal account and a dollar account: the engine's balance is Snapshot.gap_pool_minor."""
    h, email = person
    for body in [{"bank": "K", "name": "Депозит", "kind": "deposit", "balance": 500_000, "frozenUntil": "2027-03-01",
                  "frozenAmount": 300_000},
                 {"bank": "K", "name": "На отпуск", "kind": "savings", "balance": 200_000},
                 {"bank": "K", "name": "Доллары", "kind": "current", "currency": "USD", "balance": 1_000}]:
        r = client.post(f"{API}/accounts", headers=h, json=body)
        assert r.status_code == 201, r.text
    goal_acc = _link_goal(client, h, "На отпуск")
    ctx, (pool, foreign), _, _ = _ctx(email)
    accounts = {a["name"]: a for a in client.get(f"{API}/accounts", headers=h).json()}
    assert round(ctx.balance * 100) == pool and round(ctx.fx_cash * 100) == foreign
    assert foreign == round(accounts["Доллары"]["availableKzt"] * 100) > 0
    expected = sum(round(a["availableKzt"] * 100) for a in accounts.values()
                   if a["confirmed"] and a["kind"] and a.get("availableKzt") is not None and a["id"] != goal_acc)
    assert pool == expected  # 200 000 ₸ on the deposit counts, the 300 000 ₸ frozen and the goal account do not


def test_the_stress_cushion_and_the_index_cushion_start_from_the_same_money(client, person):
    """The owner's decision (2026-12-10, SoT-011): «Запас прочности» counts the money of a gap like the forecast and the
    index; an account for goals is out of both."""
    h, email = person
    for body in [{"bank": "K", "name": "Карта 2", "kind": "current", "balance": 600_000},
                 {"bank": "K", "name": "На отпуск", "kind": "savings", "balance": 400_000}]:
        assert client.post(f"{API}/accounts", headers=h, json=body).status_code == 201
    _link_goal(client, h, "На отпуск")
    assert client.patch(f"{API}/me", headers=h, json={"essentialExpenses": 200_000}).status_code == 200
    from app.stress import service as stress_svc

    with SessionLocal() as db:
        cushion = json.loads(json.dumps(stress_svc.cushion(Snapshot(db, db.query(User).filter_by(email=email).one()))))
    idx = client.get(f"{API}/resilience", headers=h).json()
    trace = client.get(f"{API}/explain/cushion_months", headers=h).json()
    ctx, (pool, _), _, _ = _ctx(email)
    assert round(cushion["cash"] * 100) == pool == round(ctx.balance * 100)
    assert pool == 600_000_00  # the 400 000 ₸ for the holiday is set aside, as in the index
    assert trace["value"] == cushion["monthsCash"]
    assert "На отпуск" not in json.dumps(trace, ensure_ascii=False)
    # the same money over the same monthly expenses: the index's runway and the cushion agree on whole months
    assert int(cushion["monthsCash"]) == int(idx["runwayMonths"]) == 3


def test_one_model_of_the_cash_gap():
    """SoT-018: the chance of a cash gap and every "what if" come from domain/montecarlo alone. The month model of
    stress/ is left only for the cushion with property; it has no gap statistics and no router reads it."""
    app = Path(__file__).resolve().parents[1] / "app"
    engine_src = (app / "stress" / "engine.py").read_text(encoding="utf-8")
    assert "def gap_stats" not in engine_src and "def draw" not in engine_src
    month_model = {p.relative_to(app).as_posix() for p in app.rglob("*.py")
                   if re.search(r"from app\.stress import .*\bengine\b|stress\.engine", p.read_text(encoding="utf-8"))}
    assert month_model <= {"stress/service.py"}
    routers = "".join(p.read_text(encoding="utf-8") for p in (app / "routers").glob("*.py"))
    assert "app.stress" not in routers and "scenario_catalog import calc" not in routers
    for owner in ("domain/plan_summary.py", "services/decisions.py"):
        src = (app / owner).read_text(encoding="utf-8")
        assert "mc.simulate(" in src and "app.stress" not in src
