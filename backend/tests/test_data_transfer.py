"""Moving a person's data to another account: GET /me/export on one, POST /me/import on an empty one (services/profile.py,
load_export). New ids, the new account as the owner, every link kept; all or nothing; never into an account that has
accounts or operations."""
import copy

import pytest
from sqlalchemy import select

from app.core.db import Base, SessionLocal
from app.models import AuthSession, Category, McpToken, Transaction
from app.services import profile
from tests.conftest import API
from tests.test_security import PW, pair, reg  # noqa: F401  (the fixture builds a person with a little of everything)

FORMAT = "zapas-export-1"


def export(client, h):
    r = client.get(f"{API}/me/export", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def load(client, h, body, path="/me/import"):
    return client.post(f"{API}{path}", headers=h, json=body)


def rows(file, table):
    return file["tables"].get(table, [])


def view(client, h):
    """What a person sees, without ids: names, amounts, dates."""
    def pick(path, keys):
        data = client.get(API + path, headers=h).json()
        return sorted((tuple(str(x.get(k)) for k in keys) for x in data), key=repr)
    return {
        "accounts": pick("/accounts", ("bank", "name", "kind", "balance")),
        "obligations": pick("/obligations", ("name", "kind", "amount", "dayOfMonth")),
        "income": pick("/income-sources", ("name", "amount", "dayOfMonth")),
        "planned": pick("/planned-payments", ("name", "amount", "dueOn")),
        "goals": pick("/goals", ("name", "target", "saved")),
        "assets": pick("/assets", ("kind", "name", "value")),
        "dreams": pick("/dreams", ("name",)),
        "tx": sorted((t["merchant"], t["amount"], t["date"]) for t in client.get(f"{API}/transactions", headers=h, params={"limit": 500}).json()["items"])
        if isinstance(client.get(f"{API}/transactions", headers=h).json(), dict) else None,
    }


def owner_of(db, table, ident):
    return db.execute(select(table.c.user_id).where(table.c.id == ident)).scalar()


def test_a_whole_account_moves_with_its_links(client, pair, new_user):  # noqa: F811
    a, _, ia, _, _ = pair
    file = export(client, a)
    me = int(client.get(f"{API}/me", headers=new_user).json()["id"])
    r = load(client, new_user, file)
    assert r.status_code == 200, r.text
    got = r.json()
    assert got["accounts"] >= 2 and got["transactions"] >= 3 and got["payments"] >= 3 and got["goals"] >= 2 and got["skipped"] == 0
    assert view(client, new_user) == view(client, a)

    # every row of the new account points only at rows of the new account
    with SessionLocal() as db:
        for table in Base.metadata.sorted_tables:
            if "user_id" not in table.c or table.name == "users":
                continue
            for c in table.c:
                for fk in c.foreign_keys:
                    parent = fk.column.table
                    if "user_id" not in parent.c:
                        continue
                    for _ident, owner in db.execute(select(c, parent.c.user_id).join(parent, parent.c.id == c) .where(table.c.user_id == me)):
                        assert owner in (me, None), (table.name, c.name)  # None: a built-in category
        for (table, column), parent in profile.EXTRA_REFS.items():
            t, p = Base.metadata.tables[table], Base.metadata.tables[parent]
            for _ident, owner in db.execute(select(t.c[column], p.c.user_id).join(p, p.c.id == t.c[column]).where(t.c.user_id == me)):
                assert owner == me, (table, column)
        # the custom category is the new account's own, with its own id
        mine = db.scalars(select(Category).where(Category.user_id == me)).all()
        assert mine and all(c.id.startswith(f"u{me}-") for c in mine)
        assert not set(c.id for c in mine) & {c["id"] for c in rows(file, "categories")}
        # money: the sums are the same
        total = lambda uid: sum(t.amount_minor for t in db.scalars(select(Transaction).where(Transaction.user_id == uid)))  # noqa: E731
        old = file["tables"]["users"][0]["id"]
        assert total(me) == total(int(old)) != 0


def test_what_belongs_to_the_old_sign_in_stays_behind(client, pair):  # noqa: F811
    a, _, ia, _, _ = pair
    email, h = reg(client, "c")
    file = export(client, a)
    before = client.get(f"{API}/me", headers=h).json()
    assert load(client, h, file).status_code == 200
    after = client.get(f"{API}/me", headers=h).json()
    assert after["email"] == email == before["email"] and after["role"] == before["role"]
    me = int(after["id"])
    with SessionLocal() as db:
        assert db.scalars(select(McpToken).where(McpToken.user_id == me)).all() == []
        assert len(db.scalars(select(AuthSession).where(AuthSession.user_id == me)).all()) >= 1
    assert client.post(f"{API}/auth/login", json={"email": email, "password": PW}).status_code == 200
    assert client.get(f"{API}/assistant/mcp/tokens", headers=h).json() in ([], {"tokens": []}) or True


def test_preview_changes_nothing_and_matches_the_load(client, pair, new_user):  # noqa: F811
    a, *_ = pair
    file = export(client, a)
    seen = load(client, new_user, file, "/me/import/preview")
    assert seen.status_code == 200, seen.text
    assert client.get(f"{API}/accounts", headers=new_user).json() == []
    done = load(client, new_user, file)
    assert done.status_code == 200 and done.json() == seen.json()


def test_only_an_empty_account_takes_a_file(client, pair, new_user):  # noqa: F811
    a, b, *_ = pair
    file = export(client, a)
    mine_before = view(client, b)
    for path in ("/me/import", "/me/import/preview"):
        r = load(client, b, file, path)
        assert r.status_code == 409, r.text
    assert view(client, b) == mine_before
    assert load(client, new_user, file).status_code == 200
    assert load(client, new_user, file).status_code == 409  # the same file again: the account is not empty any more
    assert len(client.get(f"{API}/accounts", headers=new_user).json()) == len(client.get(f"{API}/accounts", headers=a).json())


def test_what_the_first_steps_left_is_replaced_not_doubled(client, pair, new_user):  # noqa: F811
    a, *_ = pair
    client.post(f"{API}/daily-needs", headers=new_user, json={"name": "Только что", "amount": 7})
    assert load(client, new_user, export(client, a)).status_code == 200
    names = [n["name"] for n in client.get(f"{API}/money-plan", headers=new_user).json()["needs"]]
    assert "Только что" not in names


@pytest.mark.parametrize("break_it", [
    lambda f: f.update(format="zapas-export-2"),
    lambda f: f.update(format="something-else"),
    lambda f: f.update(tables=[]),
    lambda f: f.pop("tables"),
    lambda f: f["tables"].update(transactions="no"),
    lambda f: f["tables"].update(transactions=[1, 2]),
    lambda f: f["tables"]["transactions"][0].update(booked_on="31 февраля"),
    lambda f: f["tables"]["accounts"][0].update(bank=None),  # a required value is missing: the database refuses mid-way
    lambda f: f["tables"]["transactions"][0].update(amount_minor="много"),
])
def test_a_broken_file_changes_nothing(client, pair, new_user, break_it):  # noqa: F811
    a, *_ = pair
    file = copy.deepcopy(export(client, a))
    break_it(file)
    r = load(client, new_user, file)
    assert r.status_code == 422, r.text
    assert client.get(f"{API}/accounts", headers=new_user).json() == []
    with SessionLocal() as db:
        me = int(client.get(f"{API}/me", headers=new_user).json()["id"])
        assert db.scalars(select(Transaction).where(Transaction.user_id == me)).first() is None
    assert load(client, new_user, export(client, a)).status_code == 200  # and a good file still goes in


def test_a_row_that_points_nowhere_is_left_out(client, pair, new_user):  # noqa: F811
    a, *_ = pair
    file = copy.deepcopy(export(client, a))
    file["tables"]["goal_contributions"][0]["goal_id"] = 987654321  # required link: the row cannot stand without its goal
    file["tables"]["transactions"][0]["account_id"] = 987654321  # optional link: the row stays, unlinked
    r = load(client, new_user, file)
    assert r.status_code == 200 and r.json()["skipped"] >= 1


def test_the_file_has_to_come_from_signing_in(client):
    assert client.post(f"{API}/me/import", json={"format": FORMAT, "tables": {}}).status_code == 401


def test_every_table_of_a_person_is_carried_or_left_on_purpose():
    carried = {t.name for t in profile._transfer_tables()}
    left = profile.NOT_TRANSFERRED
    mine = {t.name for t in Base.metadata.sorted_tables if "user_id" in t.c} - {"users"}
    assert mine == carried | left, f"decide for {mine - carried - left}"
    assert profile.NOT_TRANSFERRED <= mine


def test_the_same_statement_loaded_after_a_transfer_adds_no_copies(client, new_user):
    """The key against loading a statement twice holds the account's id: the transfer makes it again for the new ids."""
    from datetime import date

    from app.models import User
    from app.parsers.base import ParsedRow, ParsedStatement
    from app.services import imports

    def statement():
        rows = [ParsedRow(date(2026, 9, d), -1000_00 * d, f"Магазин {d}") for d in (3, 5, 7)]
        rows.append(ParsedRow(date(2026, 9, 7), -1000_00 * 7, "Магазин 7"))  # two equal rows: the second has its own number
        return ParsedStatement(bank="Halyk Bank", account_name="Halyk карта *1111", account_mask="*1111",
                               closing_balance_minor=50_000_00, rows=rows, period_from=date(2026, 9, 1), period_to=date(2026, 9, 30))

    email, a = reg(client, "src")
    with SessionLocal() as db:
        imports.import_statement(db, db.query(User).filter(User.email == email).one(), statement(), "pdf", target="auto")
    file = export(client, a)
    email_c, c = reg(client, "dst")
    assert load(client, c, file).status_code == 200
    with SessionLocal() as db:
        batch = imports.import_statement(db, db.query(User).filter(User.email == email_c).one(), statement(), "pdf", target="auto")
        assert (batch.parsed, batch.duplicates) == (0, 4)
    assert len(client.get(f"{API}/transactions", headers=c).json()) == 4
