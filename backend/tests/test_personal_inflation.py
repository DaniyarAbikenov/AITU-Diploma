"""«Ваша инфляция»: what part of the spending is counted, and no figure without spending."""
from datetime import date

from app.core.db import SessionLocal
from app.services import macro
from app.services.ledger import Context, Tx

TODAY = date(2026, 10, 20)


def figure(*txs: Tx) -> dict:
    ctx = Context(as_of=TODAY, balance=0, obligations=[], incomes=[], txs=list(txs), cat_names={}, cat_fx={}, cpi_now=8.7)
    with SessionLocal() as db:
        return macro.personal_inflation(db, ctx, "m")


def test_shares_rates_and_coverage(client):
    out = figure(Tx(TODAY, -6000, "food"), Tx(TODAY, -1000, "cafe"), Tx(TODAY, -3000, "other"),
                 # neither consumption nor a gap in it
                 Tx(TODAY, -50_000, "savings", topup=True), Tx(TODAY, -40_000, "credit"), Tx(TODAY, 90_000, "income"),
                 Tx(TODAY, -5000, "other", kind="transfer_third_party"))
    assert out["coverage"] == 0.7
    assert out["uncategorizedMinor"] == 300_000
    first = out["contributions"][0]
    assert first["categoryId"] == "food" and first["share"] == round(6 / 7, 4)
    assert first["pp"] == round(first["share"] * first["rate"], 1)
    assert out["personal"] is not None


def test_no_spending_no_figure(client):
    out = figure()
    assert out["personal"] is None and out["coverage"] == 0.0 and out["contributions"] == []
    assert out["official"] > 0


def test_only_unsorted_spending(client):
    out = figure(Tx(TODAY, -3000, "other"))
    assert out["personal"] is None and out["uncategorizedMinor"] == 300_000
