"""Loads catalog.json into `scenario_entries` (source "catalog"). Safe to run any number of times: a record is
created once, rewritten only when its content changed (then its version goes up) and never duplicated. The admin's
on/off switch of a record survives a reload. Records that vanish from the file are kept and reported, not deleted."""
import json
import logging
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ScenarioEntry
from app.scenario_catalog.schema import validate_file

log = logging.getLogger(__name__)
PATH = Path(__file__).with_name("catalog.json")
SOURCE = "catalog"
COL = 60  # width of scenario_entries.category; the full title is in the record


@lru_cache(maxsize=1)
def _file() -> dict:
    return json.loads(PATH.read_text(encoding="utf-8"))


def meta() -> dict:
    """The file without the records: categories with their notes, profile tags, the prevalence note."""
    d = _file()
    return {k: v for k, v in d.items() if k != "scenarios"}


def load_catalog(db: Session, data: dict | None = None) -> dict:
    """Report: {ok, total, created, updated, unchanged, missing, errors}. Nothing is written when the file is invalid."""
    data = _file() if data is None else data
    check = validate_file(data)
    report = {"ok": check["ok"], "total": check["total"], "created": 0, "updated": 0, "unchanged": 0, "missing": [],
              "errors": check["errors"]}
    if not check["ok"]:
        return report
    rows = {r.id: r for r in db.scalars(select(ScenarioEntry).where(ScenarioEntry.source == SOURCE))}
    now = datetime.now(timezone.utc)
    for rec in data["scenarios"]:
        row = rows.get(rec["id"])
        if row is None:
            clash = db.get(ScenarioEntry, rec["id"])
            if clash is not None:  # the id is taken by an admin's record: do not overwrite someone else's data
                report["errors"].append({"id": rec["id"], "index": None, "path": "id", "message": "id занят записью админа"})
                report["ok"] = False
                continue
            db.add(ScenarioEntry(id=rec["id"], kind=rec["kind"], category=rec["category"][:COL], title_ru=rec["title_ru"], data=rec,
                                 active=True, version=1, updated_at=now, source=SOURCE))
            report["created"] += 1
        elif row.data == rec and row.kind == rec["kind"] and row.title_ru == rec["title_ru"] and row.category == rec["category"][:COL]:
            report["unchanged"] += 1
        else:
            row.kind, row.category, row.title_ru, row.data = rec["kind"], rec["category"][:COL], rec["title_ru"], rec
            row.version += 1
            row.updated_at = now
            report["updated"] += 1
    report["missing"] = sorted(set(rows) - {r["id"] for r in data["scenarios"]})
    db.commit()
    return report


def load_at_startup(db: Session) -> None:
    """Called when the app starts: a broken file must not stop the server, it is logged."""
    try:
        r = load_catalog(db)
    except Exception:  # noqa: BLE001 - the app must come up even if the catalogue cannot be read
        db.rollback()
        log.exception("Scenario catalogue was not loaded")
        return
    if not r["ok"]:
        log.error("Scenario catalogue is invalid, nothing loaded: %s", r["errors"][:3])
    elif r["created"] or r["updated"]:
        log.info("Scenario catalogue: %s created, %s updated, %s unchanged", r["created"], r["updated"], r["unchanged"])
