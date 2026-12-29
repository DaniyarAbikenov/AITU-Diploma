"""The seller base (services/seller_base.py, docs/architecture/seller-base.md): a reference list from OpenStreetMap used
only as the last source of a hint.

Invariants:
- only names with two or more places and 90 % in one spending category are loaded;
- the base never decides: the operation stays in the review queue in «Другое» until the person accepts the hint;
- people's votes, the catalogue seed and the person's own rule come before the base;
- the shipped file loads and holds only valid rows."""
import csv

import pytest
from sqlalchemy import select

from app.core.db import SessionLocal
from app.models import SellerBase
from app.services import merchant_hints as mh
from app.services import seller_base
from tests.test_merchant_hints import (
    load,
    ops,
    person,
    shop,
    vote,  # noqa: F401  (a vote of another person)
)


def write(path, rows):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["name_key", "category_id", "share", "records", "usable"])
        w.writerows(rows)


def test_only_names_that_pass_the_thresholds_are_loaded(tmp_path):
    p = tmp_path / "b.csv"
    write(p, [("alfa", "food", "1.0", "5", "True"), ("beta", "food", "1.0", "1", "True"),
              ("gamma", "food", "0.85", "9", "True"), ("delta", "food", "1.0", "9", "False"),
              ("epsilon", "transfers", "1.0", "9", "True"), ("alfa", "cafe", "1.0", "9", "True"),
              ("zz", "finance", "1.0", "9", "True"), ("eta", "cafe", "0.9", "2", "True")])
    got = {r.key: (r.category_id, r.share_permille, r.records) for r in seller_base.rows_from(p)}
    assert got == {"alfa": ("food", 1000, 5), "eta": ("cafe", 900, 2)}


def test_the_shipped_file_is_valid():
    rows = seller_base.rows_from(seller_base.DATA)
    assert len(rows) > 2000
    assert all(r.category_id in mh.VOTABLE and r.records >= 2 and r.share_permille >= 900 for r in rows)
    assert len({r.key for r in rows}) == len(rows)
    assert all(mh.key(r.key) == r.key for r in rows)  # a key the application would make itself


def test_an_empty_table_is_filled_from_the_shipped_file(client):
    with SessionLocal() as db:
        seller_base.ensure_loaded(db)
        assert db.scalar(select(SellerBase.key).limit(1)) is not None


def put(name: str, category: str):
    with SessionLocal() as db:
        db.merge(SellerBase(key=mh.key(name), category_id=category, share_permille=1000, records=7))
        db.commit()


def test_a_name_of_the_base_is_a_hint_and_changes_nothing(client):
    name = shop()
    put(name, "cafe")
    h, email = person(client)
    load(email, [(4, -3500, name)])
    got = next(x for x in ops(client, h) if x["merchant"] == name)
    assert got["hint"] == {"categoryId": "cafe", "share": None, "basis": "base"}
    assert got["needsReview"] and got["categoryId"] == "other"  # nothing is decided until the person says yes


def test_the_persons_own_rule_and_the_people_come_before_the_base(client):
    name = shop()
    put(name, "cafe")
    for _ in range(5):
        vote(client, name, "shopping")
    h, email = person(client)
    load(email, [(4, -3500, name)])
    got = next(x for x in ops(client, h) if x["merchant"] == name)
    assert got["hint"]["basis"] == "people" and got["hint"]["categoryId"] == "shopping"


def test_a_name_the_base_does_not_know_has_no_hint(client):
    h, email = person(client)
    name = shop()
    load(email, [(4, -3500, name)])
    assert next(x for x in ops(client, h) if x["merchant"] == name)["hint"] is None


@pytest.mark.parametrize("name", ["Перевод Иванов Иван", "Kaspi Gold", "Halyk Bank"])
def test_people_and_banks_never_get_a_key_so_the_base_never_names_them(name):
    assert mh.key(name) is None or mh.key(name) not in {r.key for r in seller_base.rows_from(seller_base.DATA)}
