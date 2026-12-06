"""The catalogue for a signed-in person: the list, the profile tags the app can see, and a calculation from typed values."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.insights.snapshot import Snapshot
from app.models import ScenarioEntry
from app.scenario_catalog import calc, loader
from app.stress import service as stress

LOAN_KINDS = stress.LOAN_KINDS


def rows(db: Session) -> list[ScenarioEntry]:
    return list(db.scalars(select(ScenarioEntry).where(ScenarioEntry.source == loader.SOURCE, ScenarioEntry.active.is_(True))
                           .order_by(ScenarioEntry.id)))


def _item(r: ScenarioEntry) -> dict:
    d = r.data
    return {"id": r.id, "no": d["no"], "title": r.title_ru, "kind": r.kind, "categoryNo": d["category_no"],
            "requires": d["requires"], "conditions": d["conditions_ru"], "impact": d["impact"], "impactText": d["impact_ru"],
            "prevalence": d["prevalence"], "prevalenceText": d["prevalence_ru"], "needsSpecialist": d["needs_specialist"],
            "specialist": d.get("specialist", []), "investment": bool(d.get("investment_disclaimer")),
            "overlaps": d.get("overlaps", []), "hasCalc": d.get("calc") is not None}


def listing(db: Session) -> dict:
    m = loader.meta()
    return {"version": m["version"], "prevalenceNote": m["prevalence_note_ru"],
            "categories": [{"no": c["no"], "title": c["title_ru"], "note": c["note_ru"]} for c in m["categories"]],
            "tags": [{"id": t["id"], "label": t["label_ru"], "auto": t["auto"]} for t in m["tags"]],
            "scenarios": [_item(r) for r in rows(db)]}


def detail(db: Session, sid: str) -> dict | None:
    r = db.get(ScenarioEntry, sid)
    if r is None or r.source != loader.SOURCE or not r.active:
        return None
    d = r.data
    out = _item(r)
    out["calc"] = None if d.get("calc") is None else {
        "params": [{"key": p["key"], "label": p["label_ru"], "unit": p["unit"], "min": p["min"], "max": p["max"],
                    "required": p["required"], "hint": p.get("hint_ru")} for p in d["calc"]["params"]],
        "assumptions": d["calc"]["assumptions_ru"]}
    return out


def auto_tags(s: Snapshot) -> list[dict]:
    """Profile tags the app knows from the person's data, each with the reason."""
    out: list[dict] = []

    def add(tag: str, reason: str):
        out.append({"tag": tag, "reason": reason})

    if any(i.kind == "salary" for i in s.confirmed_incomes):
        add("job", "есть подтверждённый доход «зарплата»")
    kinds = {a.kind for a in stress.assets_of(s)}
    if "vehicle" in kinds:
        add("car", "в «Имуществе» есть транспорт")
    if "property" in kinds:
        add("realty", "в «Имуществе» есть недвижимость")
    live = [o for o in s.obligations if o.confirmed and o.active_in(s.month)]
    if any(o.kind in LOAN_KINDS for o in live):
        add("debt", "есть кредит или рассрочка в обязательных платежах")
    if any(o.kind == "rent" for o in live):
        add("renter", "в обязательных платежах есть аренда жилья")
    if (s.liquid_minor or 0) + (s.savings_available_minor or 0) > 0:
        add("savings", "на счетах есть деньги")
    return out


def run(s: Snapshot, rec: ScenarioEntry, values: dict) -> dict:
    """Raises calc.ParamError for values that do not fit."""
    d = rec.data
    if d.get("calc") is None:
        raise calc.ParamError("Для этого сценария расчёта нет: он в каталоге как справка")
    effects = calc.build_effects(d["calc"], values)
    if not effects:
        raise calc.ParamError("Введите хотя бы одну сумму: иначе сценарий ничего не меняет")
    sc = {"id": rec.id, "title": rec.title_ru, "description": "", "effects": effects, "needsVerification": ""}
    stress.config.validate_scenario(sc)
    out = stress.run_scenario(s, sc)
    out["params"] = {k: v for k, v in calc.read_params(d["calc"], values).items() if v is not None}
    out["assumptions"] = d["calc"]["assumptions_ru"]
    out["kind"] = rec.kind
    out["needsSpecialist"] = d["needs_specialist"]
    out["specialist"] = d.get("specialist", [])
    out["investment"] = bool(d.get("investment_disclaimer"))
    return out
