"""Masks of obligations: matching, links without duplicates, imports, calculations, ownership, schema upgrade."""
import uuid
from datetime import date

import pytest
from sqlalchemy import create_engine, inspect, select, text

from app.core.db import Base, SessionLocal
from app.models import Obligation, ObligationLink, User
from app.parsers.base import ParsedRow, ParsedStatement
from app.services import imports, matching
from tests.conftest import API

KT = "Услуги Қазақтелеком по лицевому счету 000000"


def ok(r, code=200):
    assert r.status_code == code, r.text
    return r.json()


@pytest.fixture()
def h(client):
    email = f"match-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": "secret-test-12", "name": "Т"})
    return {"Authorization": f"Bearer {r.cookies['session']}", "x-email": email}


def _account(client, h, balance=100000):
    return ok(client.post(f"{API}/accounts", headers=h, json={"bank": "K", "name": "G", "kind": "current", "balance": balance,
                                                             "balanceAsOf": "2026-10-20"}), 201)["id"]


def _tx(client, h, acc, merchant=KT, amount=-8000, on="2026-10-18", **kw):
    return ok(client.post(f"{API}/transactions", headers=h, json={"accountId": acc, "date": on, "amount": amount,
                                                                 "merchant": merchant, **kw}), 201)["id"]


def _ob(client, h, name="Интернет", amount=8000, day=25):
    return ok(client.post(f"{API}/obligations", headers=h, json={"name": name, "kind": "utility", "amount": amount,
                                                                "dayOfMonth": day}), 201)["id"]


def _mask(client, h, ob, pattern, code=201):
    return ok(client.post(f"{API}/obligations/{ob}/match-rules", headers=h, json={"pattern": pattern}), code)


def _payments(client, h, ob):
    return ok(client.get(f"{API}/obligations/{ob}/payments", headers=h))


@pytest.mark.parametrize("mask,hit", [("қазақтелеком", True), ("ҚАЗАҚТЕЛЕКОМ", True), ("услуги*лицевому счету", True),
                                      ("  Услуги   Қазақтелеком ", True), ("лицевому*услуги", False), ("*000000*", True),
                                      ("Beeline", False), ("услуги%", False), (".*", None), ("**", None), ("ab", None)])
def test_mask(mask, hit):
    if hit is None:
        with pytest.raises(ValueError):
            matching.mask_key(mask)
    else:
        assert matching.matches(matching.mask_key(mask), matching.normalize(KT)) is hit


def test_mask_parts_do_not_overlap_and_text_is_normalized():
    assert not matching.matches(matching.mask_key("abc*bcd"), "abcd")
    assert matching.matches(matching.mask_key("чай ёлка"), matching.normalize("Чай Елка"))


@pytest.mark.parametrize("day,on,month", [(25, "2026-10-08", "2026-10"), (1, "2026-10-30", "2026-11"), (28, "2026-12-02", "2026-11"),
                                          (31, "2026-02-27", "2026-02"), (1, "2026-12-30", "2027-01"), (15, "2026-10-31", "2026-10")])
def test_payment_month(day, on, month):
    assert matching.period_of(day, date.fromisoformat(on)) == month


def test_rules_link_existing_and_new_operations_once(client, h):
    acc, ob = _account(client, h), _ob(client, h)
    old = _tx(client, h, acc, on="2026-09-24")
    out = _mask(client, h, ob, "қазақтелеком")
    assert [r["operations"] for r in out["matchRules"]] == [1] and out["paidByMonth"] == {"2026-09": 8000}
    _mask(client, h, ob, "лицевому счету")  # a second rule over the same operation: still one link
    new = _tx(client, h, acc)
    assert [p["transactionId"] for p in _payments(client, h, ob)] == [new, old]
    rows = ok(client.get(f"{API}/transactions", headers=h))
    assert {r["obligationName"] for r in rows} == {"Интернет"}
    assert client.post(f"{API}/obligations/{ob}/match-rules", headers=h, json={"pattern": " ҚАЗАҚТЕЛЕКОМ "}).status_code == 409
    assert client.post(f"{API}/obligations/{ob}/match-rules", headers=h, json={"pattern": "a*"}).status_code == 422


def test_editing_and_deleting_a_rule_relinks(client, h):
    acc, ob = _account(client, h), _ob(client, h)
    _tx(client, h, acc)
    rule = _mask(client, h, ob, "Beeline")["matchRules"][0]["id"]
    assert _payments(client, h, ob) == []
    ok(client.patch(f"{API}/obligations/{ob}/match-rules/{rule}", headers=h, json={"pattern": "Қазақтелеком"}))
    assert len(_payments(client, h, ob)) == 1
    assert ok(client.delete(f"{API}/obligations/{ob}/match-rules/{rule}", headers=h))["matchRules"] == []
    assert _payments(client, h, ob) == []


def test_the_more_specific_mask_wins(client, h):
    acc, a, b = _account(client, h), _ob(client, h, "Все услуги"), _ob(client, h, "Интернет")
    t = _tx(client, h, acc)
    _mask(client, h, a, "Услуги")
    assert len(_payments(client, h, a)) == 1
    p = ok(client.post(f"{API}/obligations/match-preview", headers=h, json={"pattern": "Қазақтелеком", "obligationId": b}))
    assert p["items"][0]["linkedTo"] == "Все услуги"
    _mask(client, h, b, "Қазақтелеком")
    assert _payments(client, h, a) == [] and [x["transactionId"] for x in _payments(client, h, b)] == [t]
    ok(client.patch(f"{API}/obligations/{b}", headers=h, json={"rejected": True}))  # falls back to the other rule
    assert len(_payments(client, h, a)) == 1
    ok(client.patch(f"{API}/obligations/{b}", headers=h, json={"rejected": False}))
    ok(client.delete(f"{API}/obligations/{b}", headers=h))
    assert len(_payments(client, h, a)) == 1


def test_rejected_link_stays_rejected_until_restored(client, h):
    acc, ob = _account(client, h), _ob(client, h)
    t = _tx(client, h, acc)
    _mask(client, h, ob, "Қазақтелеком")
    ok(client.post(f"{API}/obligations/{ob}/payments/{t}/reject", headers=h))
    _tx(client, h, acc, on="2026-10-19")  # any change runs the rules again
    _mask(client, h, ob, "Услуги Қазақ")
    by = {p["transactionId"]: p["rejected"] for p in _payments(client, h, ob)}
    assert by[t] is True and sorted(by.values()) == [False, True]
    ok(client.post(f"{API}/obligations/{ob}/payments/{t}/restore", headers=h))
    assert not any(p["rejected"] for p in _payments(client, h, ob))
    assert client.post(f"{API}/obligations/{ob}/payments/999999/reject", headers=h).status_code == 404


def test_only_live_expenses_are_linked(client, h):
    acc, ob = _account(client, h), _ob(client, h)
    _mask(client, h, ob, "Қазақтелеком")
    _tx(client, h, acc, amount=500)  # money back is not a payment
    t = _tx(client, h, acc)
    assert [p["transactionId"] for p in _payments(client, h, ob)] == [t]
    ok(client.post(f"{API}/transactions/{t}/void", headers=h))
    assert _payments(client, h, ob) == []
    ok(client.post(f"{API}/transactions/{t}/restore", headers=h))
    assert len(_payments(client, h, ob)) == 1
    ok(client.patch(f"{API}/transactions/{t}/kind", headers=h, json={"kind": "transfer_own"}))
    p = ok(client.post(f"{API}/obligations/match-preview", headers=h, json={"pattern": "Қазақтелеком"}))
    assert _payments(client, h, ob) == [] and (p["total"], p["skipped"]) == (0, 2)
    ok(client.patch(f"{API}/transactions/{t}/kind", headers=h, json={"kind": "expense"}))
    assert len(_payments(client, h, ob)) == 1
    ok(client.delete(f"{API}/transactions/{t}", headers=h))
    assert _payments(client, h, ob) == []


def test_operation_of_a_planned_item_is_not_linked_twice(client, h):
    acc, ob = _account(client, h), _ob(client, h)
    _mask(client, h, ob, "Қазақтелеком")
    t = _tx(client, h, acc)
    plan = ok(client.post(f"{API}/planned-payments", headers=h, json={"name": "Роутер", "amount": 8000, "dueOn": "2026-10-18"}), 201)
    ok(client.post(f"{API}/planned-payments/{plan['id']}/settle", headers=h, json={"transactionId": t}))
    assert _payments(client, h, ob) == []
    ok(client.delete(f"{API}/planned-payments/{plan['id']}", headers=h))
    assert len(_payments(client, h, ob)) == 1


def test_import_links_new_rows_and_does_not_propose_a_duplicate(client, h):
    ob = _ob(client, h)
    _mask(client, h, ob, "Қазақтелеком")
    rows = [ParsedRow(date(2026, m, 18), -800000, KT, category="housing") for m in (7, 8, 9, 10)]
    parsed = ParsedStatement(bank="kaspi", account_name="Gold", rows=rows)
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == h["x-email"]))
        imports.import_statement(db, u, parsed)
        imports.import_statement(db, u, parsed)  # the same statement again
        assert matching.sync(db, u) == 0
        assert len(db.scalars(select(ObligationLink).where(ObligationLink.user_id == u.id)).all()) == 4
        assert [o.name for o in db.scalars(select(Obligation).where(Obligation.user_id == u.id))] == ["Интернет"]


def test_paid_payment_is_not_deducted_again(client, h):
    acc = _account(client, h)
    ob = _ob(client, h)  # due on the 25th, today is the 20th
    plan = lambda: ok(client.get(f"{API}/money-plan", headers=h))["plan"]["committed"]  # noqa: E731
    assert plan() == 8000
    t = _tx(client, h, acc, amount=-3000)
    _mask(client, h, ob, "Қазақтелеком")
    o = ok(client.get(f"{API}/obligations", headers=h))[0]
    assert (o["paidByMonth"], o["leftByMonth"]) == ({"2026-10": 3000}, {"2026-10": 5000}) and plan() == 5000
    _tx(client, h, acc, amount=-4500, on="2026-10-19")  # 7 500 of 8 000: the bill was a bit smaller
    assert ok(client.get(f"{API}/obligations", headers=h))[0]["leftByMonth"] == {"2026-10": 0} and plan() == 0
    ok(client.post(f"{API}/obligations/{ob}/payments/{t}/reject", headers=h))
    assert plan() == 3500


def test_forecast_uses_what_is_left(client, h):
    from app.services.ledger import build_context

    acc, ob = _account(client, h), _ob(client, h)
    _tx(client, h, acc)
    _mask(client, h, ob, "Қазақтелеком")
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == h["x-email"]))
        ctx = build_context(db, u, date(2026, 10, 20))
    assert ctx.obligations[0].due("2026-10") == 0 and ctx.obligations[0].due("2026-11") == 8000
    assert ctx.var_all.sum() == 0  # a linked payment is not variable spending


def _pick(client, h, ob, t, code=201):
    return ok(client.post(f"{API}/obligations/{ob}/payments", headers=h, json={"transactionId": t}), code)


def _cands(client, h, ob, **params):
    return ok(client.get(f"{API}/obligations/{ob}/payment-candidates", headers=h, params=params))


def test_pick_an_existing_operation(client, h):
    acc, ob = _account(client, h), _ob(client, h)
    old, t = _tx(client, h, acc, on="2026-09-18"), _tx(client, h, acc, merchant="Перевод Нурлану", amount=-5000)
    income = _tx(client, h, acc, amount=700)
    c = _cands(client, h, ob)
    assert c["total"] == 2 and [x["transactionId"] for x in c["items"]] == [t, old]  # only money out, newest first
    assert _cands(client, h, ob, q="нурл")["total"] == 1 and _cands(client, h, ob, limit=1, offset=1)["items"][0]["transactionId"] == old
    before = len(ok(client.get(f"{API}/transactions", headers=h)))
    out = _pick(client, h, ob, t)
    assert (out["linkedOperations"], out["leftByMonth"]) == (1, {"2026-10": 3000})
    _pick(client, h, ob, t)  # the same again: one link
    p = _payments(client, h, ob)
    assert len(p) == 1 and p[0]["manual"] and len(ok(client.get(f"{API}/transactions", headers=h))) == before
    assert [x["linked"] for x in _cands(client, h, ob)["items"]] == [True, False]
    _pick(client, h, ob, income, 422)
    _pick(client, h, ob, "999999", 404)
    ok(client.post(f"{API}/obligations/{ob}/payments/{t}/reject", headers=h))
    assert _payments(client, h, ob) == []  # no mask would bring it back: nothing to remember


def test_picked_link_wins_over_masks(client, h):
    acc, a, b = _account(client, h), _ob(client, h, "Интернет"), _ob(client, h, "Телефон")
    t = _tx(client, h, acc)
    rule = _mask(client, h, a, "Қазақтелеком")["matchRules"][0]["id"]
    assert _cands(client, h, b)["items"][0]["linkedTo"] == "Интернет"
    assert _pick(client, h, b, t)["linkedOperations"] == 1
    _mask(client, h, a, "Услуги Қазақтелеком по лицевому")  # masks run again and leave it alone
    assert _payments(client, h, a) == [] and len(_payments(client, h, b)) == 1
    ok(client.delete(f"{API}/obligations/{a}/match-rules/{rule}", headers=h))
    assert len(_payments(client, h, b)) == 1
    ok(client.post(f"{API}/obligations/{b}/payments/{t}/reject", headers=h))
    assert len(_payments(client, h, a)) == 1  # free again: the mask takes it


def test_picking_forgets_a_rejection_and_unlink_remembers_it(client, h):
    acc, ob = _account(client, h), _ob(client, h)
    t = _tx(client, h, acc)
    _mask(client, h, ob, "Қазақтелеком")
    ok(client.post(f"{API}/obligations/{ob}/payments/{t}/reject", headers=h))
    _pick(client, h, ob, t)
    assert [(p["manual"], p["rejected"]) for p in _payments(client, h, ob)] == [(True, False)]
    ok(client.post(f"{API}/obligations/{ob}/payments/{t}/reject", headers=h))
    assert [(p["manual"], p["rejected"]) for p in _payments(client, h, ob)] == [(False, True)]


def test_picked_operation_leaves_for_a_planned_item_or_void(client, h):
    acc, ob = _account(client, h), _ob(client, h)
    t = _tx(client, h, acc)
    _pick(client, h, ob, t)
    ok(client.post(f"{API}/transactions/{t}/void", headers=h))
    assert _payments(client, h, ob) == []
    ok(client.post(f"{API}/transactions/{t}/restore", headers=h))
    assert len(_payments(client, h, ob)) == 1
    plan = ok(client.post(f"{API}/planned-payments", headers=h, json={"name": "Роутер", "amount": 8000, "dueOn": "2026-10-18"}), 201)
    ok(client.post(f"{API}/planned-payments/{plan['id']}/settle", headers=h, json={"transactionId": t}))
    assert _payments(client, h, ob) == []


def test_search_by_mask(client, h):
    acc = _account(client, h)
    t = _tx(client, h, acc)
    _tx(client, h, acc, merchant="Magnum")
    for q in ("қазақтелеком", "услуги*счету", "ҚАЗАҚ"):
        assert [x["id"] for x in ok(client.get(f"{API}/transactions", headers=h, params={"q": q}))] == [t]
    p = ok(client.post(f"{API}/obligations/match-preview", headers=h, json={"pattern": "услуги*счету"}))
    assert p["total"] == 1 and p["items"][0]["transactionId"] == t and p["items"][0]["linkedTo"] is None
    assert ok(client.post(f"{API}/obligations/match-preview", headers=h, json={"pattern": "**"}))["error"]


def test_ownership_and_erase(client, h, new_user):
    acc, ob = _account(client, h), _ob(client, h)
    t = _tx(client, h, acc)
    rule = _mask(client, h, ob, "Қазақтелеком")["matchRules"][0]["id"]
    other = _ob(client, h, "Другой")
    calls = [("post", f"/obligations/{ob}/match-rules", {"pattern": "abc"}), ("get", f"/obligations/{ob}/payments", None),
             ("patch", f"/obligations/{ob}/match-rules/{rule}", {"pattern": "abc"}),
             ("delete", f"/obligations/{ob}/match-rules/{rule}", None),
             ("post", f"/obligations/{ob}/payments/{t}/reject", None)]
    for method, path, body in calls:
        r = client.request(method, API + path, headers=new_user, json=body)
        assert r.status_code == 404, (method, path)
    assert client.delete(f"{API}/obligations/{other}/match-rules/{rule}", headers=h).status_code == 404
    assert ok(client.post(f"{API}/obligations/match-preview", headers=new_user, json={"pattern": "Қазақтелеком"}))["total"] == 0
    ok(client.delete(f"{API}/me", headers=h))
    with SessionLocal() as db:
        assert db.scalar(select(ObligationLink).where(ObligationLink.transaction_id == int(t))) is None


def test_upgrade_of_an_existing_database(tmp_path):
    """Tables are added to a database created before masks; its rows stay."""
    from app.core.migrate import add_missing_columns

    e = create_engine(f"sqlite:///{tmp_path}/old.db")
    old = [t for t in Base.metadata.sorted_tables if t.name not in ("obligation_links", "obligation_match_rules")]
    Base.metadata.create_all(e, tables=old)
    with e.begin() as c:
        c.execute(text("INSERT INTO users (id, email, name, city, currency, password_hash, created_at) "
                       "VALUES (1, 'a@b.c', 'A', '', 'KZT', 'x', '2026-01-01')"))
    Base.metadata.create_all(e)
    add_missing_columns(e)
    assert {"obligation_links", "obligation_match_rules"} <= set(inspect(e).get_table_names())
    with e.begin() as c:
        assert c.execute(text("SELECT count(*) FROM users")).scalar() == 1
        ins = "INSERT INTO obligation_links (user_id, obligation_id, transaction_id, rejected, created_at) VALUES (1, {}, 1, {}, '2026-01-01')"
        c.execute(text(ins.format(1, 0)))
        c.execute(text("ALTER TABLE obligation_links DROP COLUMN manual"))  # the first version of the table
    assert add_missing_columns(e) == ["obligation_links.manual"]
    with e.begin() as c:
        assert c.execute(text("SELECT manual FROM obligation_links")).scalar() == 0
        c.execute(text(ins.format(2, 1)))  # a rejected pair does not block the live one
        with pytest.raises(Exception, match="UNIQUE"):
            c.execute(text(ins.format(3, 0)))


def test_a_payment_can_be_marked_paid_by_hand_and_past_months_show_what_was_not_found(client):
    """Tests run on 20 October."""
    email = f"mark-{uuid.uuid4().hex[:8]}@example.com"
    h = {"Authorization": f"Bearer {client.post(f'{API}/auth/register', json={'email': email, 'password': 'secret-test-12', 'name': 'T'}).cookies['session']}"}
    a = client.post(f"{API}/accounts", headers=h, json={"bank": "Kaspi Bank", "name": "Gold", "kind": "current", "balance": 500_000,
                                                      "balanceAsOf": "2026-10-19"}).json()
    o = client.post(f"{API}/obligations", headers=h, json={"name": "Аренда квартиры", "kind": "rent", "amount": 100_000, "dayOfMonth": 25}).json()
    paid = client.post(f"{API}/transactions", headers=h, json={"accountId": a["id"], "date": "2026-08-25", "amount": -100_000,
                                                             "merchant": "Хозяин квартиры"}).json()["id"]
    client.post(f"{API}/obligations/{o['id']}/payments", headers=h, json={"transactionId": paid})
    client.post(f"{API}/transactions", headers=h, json={"accountId": a["id"], "date": "2026-09-10", "amount": -500, "merchant": "Хлеб"})
    client.post(f"{API}/transactions", headers=h, json={"accountId": a["id"], "date": "2026-04-02", "amount": -500, "merchant": "Хлеб"})

    def history():
        r = client.get(f"{API}/obligations/payment-history?months=4", headers=h)
        assert r.status_code == 200, r.text
        return {m["month"]: m["items"][0]["status"] for m in r.json()}

    assert history() == {"2026-10": "upcoming", "2026-09": "unpaid", "2026-08": "paid", "2026-07": "unknown"}
    older = client.get(f"{API}/obligations/payment-history?months=8", headers=h).json()
    assert {m["month"]: m["items"][0]["status"] for m in older}["2026-04"] == "unpaid"  # older than the snapshot window
    plan = client.get(f"{API}/money-plan", headers=h).json()["plan"]
    assert plan["committed"] == 100_000
    r = client.put(f"{API}/obligations/{o['id']}/paid-months/2026-10", headers=h)
    assert r.status_code == 200 and r.json()["markedPaid"] == ["2026-10"] and r.json()["leftByMonth"]["2026-10"] == 0, r.text
    client.put(f"{API}/obligations/{o['id']}/paid-months/2026-10", headers=h)  # repeated: still one mark
    client.put(f"{API}/obligations/{o['id']}/paid-months/2026-09", headers=h)
    assert history() == {"2026-10": "marked", "2026-09": "marked", "2026-08": "paid", "2026-07": "unknown"}
    assert client.get(f"{API}/money-plan", headers=h).json()["plan"]["committed"] == 0
    assert client.put(f"{API}/obligations/{o['id']}/paid-months/2027-02", headers=h).status_code == 422
    assert client.put(f"{API}/obligations/{o['id']}/paid-months/2026-13", headers=h).status_code in (400, 422)
    r = client.delete(f"{API}/obligations/{o['id']}/paid-months/2026-10", headers=h)
    assert r.json()["markedPaid"] == ["2026-09"]
    assert client.get(f"{API}/money-plan", headers=h).json()["plan"]["committed"] == 100_000
    assert client.delete(f"{API}/obligations/{o['id']}", headers=h).status_code == 200
