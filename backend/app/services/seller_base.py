"""The seller base: a shared list «merchant name -> category» from OpenStreetMap, used only as a hint.

It never decides a category. A name found here is shown in the review queue as «Возможно, это: …» (merchant_hints.leader,
basis "base"), after the administrator's decision, the people's votes and the catalogue seed, and the person accepts
or rejects it like any hint. So nothing moves in totals, limits or forecasts until the person says yes.

Source: OpenStreetMap, © OpenStreetMap contributors, ODbL (https://www.openstreetmap.org/copyright). The file is built
outside the application (name -> key() of merchant_hints -> category by the tags of the places) and checked here only
by the thresholds below: the tests of docs/architecture/seller-base.md measured about 92 % of the names with two or more
places agreeing with what people had chosen, and about 67 % for names with one place, so one place is not enough."""
import csv
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import SellerBase
from app.services.merchant_hints import VOTABLE

DATA = Path(__file__).resolve().parent.parent / "data" / "seller_base.csv"
MIN_RECORDS = 2  # a name found in one place only says nothing about the next place of that name
MIN_SHARE = 0.9  # of the places of the name, in the leading category
MAX_KEY = 120


def rows_from(path: Path) -> list[SellerBase]:
    """The rows of a file that pass the thresholds; one row per key (the first wins, the file is sorted by key)."""
    from app.services.merchant_hints import key as merchant_key  # here: merchant_hints imports this module

    out: dict[str, SellerBase] = {}
    with open(path, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            key, cat = (r.get("name_key") or "").strip(), (r.get("category_id") or "").strip()
            try:
                share, records = float(r["share"]), int(r["records"])
            except (KeyError, ValueError):
                continue
            usable = r.get("usable", "True") != "False"  # the shipped file has only usable rows and no column
            if (not usable or not key or len(key) > MAX_KEY or cat not in VOTABLE or records < MIN_RECORDS
                    or share < MIN_SHARE or key in out or merchant_key(key) != key):  # a key the app would not make
                continue
            out[key] = SellerBase(key=key, category_id=cat, share_permille=round(share * 1000), records=records)
    return list(out.values())


def load(db: Session, path: Path = DATA) -> int:
    """Replace the table by the file. Safe to repeat. Returns the number of rows."""
    rows = rows_from(path)
    db.execute(delete(SellerBase))
    db.add_all(rows)
    db.commit()
    return len(rows)


def ensure_loaded(db: Session) -> None:
    """Fill an empty table from the shipped file (every start); a newer file is loaded by `python -m app.seller_base_cli`."""
    if DATA.exists() and db.scalar(select(SellerBase.key).limit(1)) is None:
        load(db)


def lookup(db: Session, keys: set[str]) -> dict[str, str]:
    """Merchant key -> category, for the keys the base knows."""
    if not keys:
        return {}
    return dict(db.execute(select(SellerBase.key, SellerBase.category_id).where(SellerBase.key.in_(keys))).all())
