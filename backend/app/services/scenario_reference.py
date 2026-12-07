"""Validation of the scenario and event reference uploaded as JSON. Returns a report, never raises on bad records."""
import re
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ScenarioEntry

KINDS = ("opportunity", "shock", "decision", "macro")
TARGETS = ("income", "expense", "asset", "debt")
CHANGES = ("add", "remove", "scale")
PERIODS = ("once", "daily", "weekly", "monthly", "yearly")
CONFIDENCE = ("low", "medium", "high")
ID_RE = re.compile(r"^[a-z][a-z0-9_.-]{1,79}$")
TEXT_FIELDS = ("risks_ru", "needs_verification_ru")


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) != float("inf")


def _int0(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and v >= 0


def _strs(v) -> bool:
    return isinstance(v, list) and all(isinstance(x, str) and x.strip() for x in v)


def validate_record(rec, known_ids: set[str]) -> tuple[list[dict], list[dict]]:
    """(errors, warnings): each {path, message}."""
    err: list[dict] = []
    warn: list[dict] = []

    def bad(path, msg):
        err.append({"path": path, "message": msg})

    if not isinstance(rec, dict):
        return [{"path": "", "message": "Запись должна быть объектом"}], []
    if not isinstance(rec.get("id"), str) or not ID_RE.match(rec["id"]):
        bad("id", "id: строчные латинские буквы, цифры, . _ -, начинается с буквы, 2–80 символов")
    if not isinstance(rec.get("title_ru"), str) or not rec["title_ru"].strip():
        bad("title_ru", "Нужен непустой заголовок на русском")
    elif len(rec["title_ru"]) > 200:
        bad("title_ru", "Заголовок длиннее 200 символов")
    if rec.get("kind") not in KINDS:
        bad("kind", f"kind: одно из {', '.join(KINDS)}")
    if not isinstance(rec.get("category"), str) or not rec["category"].strip():
        bad("category", "Нужна категория")
    if "requires" in rec and not _strs(rec["requires"]):
        bad("requires", "requires: список строк")
    if "includes" in rec:
        if not _strs(rec["includes"]):
            bad("includes", "includes: список id сценариев")
        else:
            for ref in rec["includes"]:
                if ref == rec.get("id"):
                    bad("includes", "Сценарий не может включать сам себя")
                elif ref not in known_ids:
                    warn.append({"path": "includes", "message": f"Сценарий «{ref}» не найден ни в файле, ни в справочнике"})
    effects = rec.get("effects")
    if not isinstance(effects, list) or (not effects and rec.get("kind") != "macro" and not rec.get("includes")):
        bad("effects", "effects: нужен список эффектов (пустой допустим только у macro или составного сценария)")
        effects = []
    for i, e in enumerate(effects):
        p = f"effects[{i}]"
        if not isinstance(e, dict):
            bad(p, "Эффект должен быть объектом")
            continue
        if e.get("target") not in TARGETS:
            bad(f"{p}.target", f"target: одно из {', '.join(TARGETS)}")
        if e.get("change") not in CHANGES:
            bad(f"{p}.change", f"change: одно из {', '.join(CHANGES)}")
        lo, hi = e.get("amount_min"), e.get("amount_max")
        if not _num(lo) or not _num(hi):
            bad(f"{p}.amount_min", "amount_min и amount_max: числа")
        elif lo > hi:
            bad(f"{p}.amount_min", "amount_min больше amount_max")
        if e.get("period") not in PERIODS:
            bad(f"{p}.period", f"period: одно из {', '.join(PERIODS)}")
        for f in ("duration_months", "start_delay_months"):
            if f in e and not _int0(e[f]):
                bad(f"{p}.{f}", f"{f}: целое число месяцев, не меньше 0")
    ph = rec.get("probability_hint")
    if ph is not None and not (_num(ph) and 0 <= ph <= 1):
        bad("probability_hint", "probability_hint: число от 0 до 1")
    uc = rec.get("upfront_cost_kzt")
    if uc is not None and not (_num(uc) and uc >= 0):
        bad("upfront_cost_kzt", "upfront_cost_kzt: число не меньше 0")
    for f in TEXT_FIELDS:
        v = rec.get(f)
        if v is not None and not (isinstance(v, str) or _strs(v)):
            bad(f, f"{f}: строка или список строк")
    if rec.get("kind") == "decision" and not rec.get("needs_verification_ru"):
        warn.append({"path": "needs_verification_ru", "message": "У решения нет пометки «что проверить»"})
    if "sources" in rec and not _strs(rec["sources"]):
        bad("sources", "sources: список строк (ссылки или названия источников)")
    if rec.get("confidence") is not None and rec["confidence"] not in CONFIDENCE:
        bad("confidence", f"confidence: одно из {', '.join(CONFIDENCE)}")
    unknown = set(rec) - {"id", "title_ru", "kind", "category", "requires", "effects", "probability_hint", "upfront_cost_kzt",
                          "risks_ru", "needs_verification_ru", "sources", "confidence", "includes"}
    for f in sorted(unknown):
        warn.append({"path": f, "message": f"Неизвестное поле «{f}» будет сохранено, но расчёты его не читают"})
    return err, warn


def validate_batch(db: Session, payload) -> dict:
    """payload: a list of records or {"scenarios": [...]}. Report: total, valid, items[{index,id,errors,warnings}]."""
    records = payload.get("scenarios") if isinstance(payload, dict) else payload
    if not isinstance(records, list):
        return {"total": 0, "valid": 0, "ok": False, "items": [],
                "fileError": "Ожидался список записей или объект {\"scenarios\": [...]}", "records": []}
    existing = set(db.scalars(select(ScenarioEntry.id).where(ScenarioEntry.source != "catalog")).all())
    catalog_ids = set(db.scalars(select(ScenarioEntry.id).where(ScenarioEntry.source == "catalog")).all())
    in_file = {r["id"] for r in records if isinstance(r, dict) and isinstance(r.get("id"), str)}
    seen: set[str] = set()
    items, good = [], []
    for i, rec in enumerate(records):
        err, warn = validate_record(rec, existing | in_file)
        rid = rec.get("id") if isinstance(rec, dict) and isinstance(rec.get("id"), str) else None
        if rid in catalog_ids:
            err.append({"path": "id", "message": f"id «{rid}» занят встроенным каталогом сценариев"})
        if rid and rid in seen:
            err.append({"path": "id", "message": f"id «{rid}» повторяется в файле"})
        if rid:
            seen.add(rid)
        items.append({"index": i, "id": rid, "errors": err, "warnings": warn, "isNew": rid not in existing if rid else None})
        if not err:
            good.append(rec)
    return {"total": len(records), "valid": len(good), "ok": len(good) == len(records) and bool(records), "items": items,
            "records": good}


def apply(db: Session, records: list[dict], who_id: int) -> tuple[int, int]:
    """Writes valid records: new ones are created, existing ones get the next version. Returns (created, updated)."""
    created = updated = 0
    now = datetime.now(timezone.utc)
    for rec in records:
        row = db.get(ScenarioEntry, rec["id"])
        if row is None:
            db.add(ScenarioEntry(id=rec["id"], kind=rec["kind"], category=rec["category"], title_ru=rec["title_ru"], data=rec,
                                 active=True, version=1, updated_at=now, updated_by=who_id))
            created += 1
        else:
            row.kind, row.category, row.title_ru, row.data = rec["kind"], rec["category"], rec["title_ru"], rec
            row.version += 1
            row.updated_at, row.updated_by = now, who_id
            updated += 1
    return created, updated
