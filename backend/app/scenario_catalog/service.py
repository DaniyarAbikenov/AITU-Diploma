"""The catalogue for a signed-in person: the list, the profile tags the app can see, and a calculation from typed values."""
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.engine.income_model import monthly_payout
from app.insights.snapshot import Snapshot
from app.models import ScenarioEntry
from app.scenario_catalog import calc, defaults, loader
from app.services import fx
from app.services import plan_money as pm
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


def _calc_view(d: dict, s: Snapshot | None, currency: str, account_id: str | None) -> dict:
    """The parameters with the starting values from the person's own data, and what they may choose besides the numbers."""
    rate = fx.factor(s.db, currency) if s is not None else 1.0
    acc = None
    if s is not None and account_id:
        acc = next((a for a in defaults.accounts_of(s) if a["id"] == account_id), None)
    params = []
    for p in d["calc"]["params"]:
        item = {"key": p["key"], "label": p["label_ru"], "unit": p["unit"], "min": p["min"], "max": p["max"],
                "required": p["required"], "hint": p.get("hint_ru"), "default": None, "defaultReason": None}
        if s is not None and rate and p.get("default_from"):
            v = defaults.of(s, p["default_from"], rate, acc)
            if v is not None and (p["unit"] != "kzt" or currency in fx.SUPPORTED):
                item["default"], item["defaultReason"] = v, defaults.REASONS[p["default_from"]]
        params.append(item)
    return {"params": params, "assumptions": d["calc"]["assumptions_ru"], "scope": d["calc"].get("scope", []),
            "money": any(p["unit"] == "kzt" for p in d["calc"]["params"]) or any(e["target"] == "fx" for e in d["calc"]["effects"]),
            "fx": any(e["target"] == "fx" for e in d["calc"]["effects"])}


def detail(db: Session, sid: str, s: Snapshot | None = None, currency: str = "KZT", account_id: str | None = None) -> dict | None:
    r = db.get(ScenarioEntry, sid)
    if r is None or r.source != loader.SOURCE or not r.active:
        return None
    d = r.data
    out = _item(r)
    out["calc"] = None if d.get("calc") is None else _calc_view(d, s, currency, account_id)
    if s is not None and d.get("calc") is not None:
        out["choices"] = choices(s)
        out["applicability"] = applicability(s, d["requires"], [])
    return out


def choices(s: Snapshot) -> dict:
    """What a scenario may be about: income sources (with the currency they are paid in) and accounts, currencies with a rate."""
    incomes = [{"id": str(i.id), "name": i.name, "currency": i.currency or "KZT", "confirmed": i.confirmed,
                "monthly": round(_income_monthly(s, i) / 100)} for i in s.incomes]
    return {"currencies": [c for c in fx.SUPPORTED if fx.factor(s.db, c) is not None], "incomes": incomes,
            "accounts": defaults.accounts_of(s)}


def _income_monthly(s: Snapshot, i) -> float:
    """What a source brings a month in tenge minor, as the plan counts it: a confirmed one in the middle of its range,
    an unconfirmed one by its probability."""
    p = monthly_payout(i.name, pm.inc_minor(s.db, i) / 100, i.day_of_month, i.confirmed, i.detected,
                       pm.inc_low(s.db, i) / 100 if i.amount_min_minor else None,
                       pm.inc_high(s.db, i) / 100 if i.amount_max_minor else None, i.currency or "KZT")
    return (p.mid if i.confirmed else p.expected) * 100


def applicability(s: Snapshot, requires: list[str], marked: list[str]) -> list[dict]:
    """Each condition of the scenario: does the app see it in the data, did the person mark it, or is it not met."""
    meta = {t["id"]: t for t in loader.meta()["tags"]}
    seen = {a["tag"]: a["reason"] for a in auto_tags(s)}
    out = []
    for t in requires:
        auto = bool(meta.get(t, {}).get("auto"))
        met = t in seen or (not auto and t in marked)
        out.append({"tag": t, "label": meta.get(t, {}).get("label_ru", t), "auto": auto, "met": met,
                    "reason": seen.get(t) or ("вы отметили «это про меня»" if met else None)})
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


@dataclass
class Request:
    """What the person typed and chose for one scenario."""
    params: dict = field(default_factory=dict)
    currency: str | None = None  # the currency of the money amounts; by default the income source's or the account's, else tenge
    income_id: str | None = None
    account_id: str | None = None
    tags: list[str] = field(default_factory=list)  # conditions the person marked as theirs (the app cannot see them)


def _pick(rec: ScenarioEntry, s: Snapshot, req: Request) -> tuple[calc.Opts, dict]:
    """Checks the choices against the scenario and the person's data and turns them into options of the calculation."""
    scope = rec.data["calc"].get("scope", [])
    income = account = None
    if req.income_id:
        if "income" not in scope:
            raise calc.ParamError("К этому сценарию нельзя выбрать источник дохода")
        src = next((i for i in s.incomes if str(i.id) == str(req.income_id)), None)
        if src is None:
            raise calc.ParamError("Источник дохода не найден")
        income = {"id": str(src.id), "name": src.name, "currency": src.currency or "KZT", "monthly": _income_monthly(s, src) / 100}
    if req.account_id:
        if "account" not in scope:
            raise calc.ParamError("К этому сценарию нельзя выбрать счёт")
        account = next((a for a in defaults.accounts_of(s) if a["id"] == str(req.account_id)), None)
        if account is None:
            raise calc.ParamError("Счёт не найден или не подтверждён: подтвердите его и укажите остаток")
    currency = req.currency or (income or account or {}).get("currency") or "KZT"
    if currency not in fx.SUPPORTED:
        raise calc.ParamError("Валюта: тенге, доллар, евро или рубль")
    rate = fx.factor(s.db, currency)
    if rate is None:
        raise calc.ParamError(f"Нет официального курса {currency}: выберите тенге или дождитесь курсов НБ")
    return calc.Opts(currency, rate, income, account), {"income": income, "account": account}


def _check_applicable(rec: ScenarioEntry, s: Snapshot, tags: list[str]) -> list[dict]:
    """A scenario about something the person does not have is refused: its numbers would be about nobody."""
    rows_ = applicability(s, rec.data["requires"], tags)
    miss = [r for r in rows_ if not r["met"]]
    if miss:
        parts = [f"«{r['label']}»" + (" — приложение этого не видит в ваших данных" if r["auto"] else " — отметьте «это про меня», если это так")
                 for r in miss]
        raise calc.ParamError("Сценарий применим не ко всем: нужно " + "; ".join(parts))
    return rows_


def prepare(s: Snapshot, rec: ScenarioEntry, req: Request) -> dict:
    """Effects of one scenario with what was chosen. Raises calc.ParamError for anything that does not fit."""
    d = rec.data
    if d.get("calc") is None:
        raise calc.ParamError("Для этого сценария расчёта нет: он в каталоге как справка")
    appl = _check_applicable(rec, s, req.tags)
    opts, chosen = _pick(rec, s, req)
    effects = calc.build_effects(d["calc"], req.params, opts)
    if not effects:
        raise calc.ParamError("Введите хотя бы одну сумму: иначе сценарий ничего не меняет")
    vals = calc.read_params(d["calc"], req.params)
    acc = chosen["account"]
    if acc is not None and vals.get("principal") is not None:  # money cannot go from an account that has less
        have = acc["availableKzt"] / opts.rate
        if vals["principal"] > have + 0.5:
            raise calc.ParamError(f"«{d['calc']['params'][0]['label_ru'].split(',')[0]}»: на счёте «{acc['name']}» доступно только "
                                  f"{have:,.0f} {opts.currency}".replace(",", " "))
    return {"effects": effects, "opts": opts, "chosen": chosen, "applicability": appl, "params": {k: v for k, v in vals.items() if v is not None}}


def _meta(rec: ScenarioEntry, prep: dict) -> dict:
    d = rec.data
    return {"currency": prep["opts"].currency, "incomeName": (prep["chosen"]["income"] or {}).get("name"),
            "accountName": (prep["chosen"]["account"] or {}).get("name"), "applicability": prep["applicability"],
            "params": prep["params"], "assumptions": d["calc"]["assumptions_ru"], "kind": rec.kind,
            "needsSpecialist": d["needs_specialist"], "specialist": d.get("specialist", []),
            "investment": bool(d.get("investment_disclaimer"))}


def run(s: Snapshot, rec: ScenarioEntry, req: Request | dict) -> dict:
    """Raises calc.ParamError for values that do not fit."""
    req = req if isinstance(req, Request) else Request(params=req)
    prep = prepare(s, rec, req)
    sc = {"id": rec.id, "title": rec.title_ru, "description": "", "effects": prep["effects"], "needsVerification": ""}
    stress.config.validate_scenario(sc)
    out = stress.run_scenario(s, sc)
    out.update(_meta(rec, prep))
    return out


def _metrics(r: dict) -> dict:
    return {k: r.get(k) for k in ("cushionMonths", "runwayMonths", "gapProbability", "limit", "level", "missing")}


def compare(db: Session, s: Snapshot, items: list[tuple[ScenarioEntry, Request]]) -> dict:
    """Scenarios one by one and all together against the base. Scenarios that overlap are not added up."""
    if len(items) < 2:
        raise calc.ParamError("Для сравнения нужно хотя бы два сценария")
    ids = [r.id for r, _ in items]
    if len(set(ids)) != len(ids):
        raise calc.ParamError("Один сценарий нельзя взять дважды")
    for r, _ in items:
        clash = [x for x in r.data.get("overlaps", []) if x in ids]
        if clash:
            names = {x.id: x.title_ru for x, _ in items}
            raise calc.ParamError(f"Сценарии пересекаются, их нельзя складывать: «{r.title_ru}» и «{names[clash[0]]}»")
    preps = [(r, prepare(s, r, req)) for r, req in items]
    singles = []
    for r, prep in preps:
        sc = {"id": r.id, "title": r.title_ru, "description": "", "effects": prep["effects"], "needsVerification": ""}
        stress.config.validate_scenario(sc)
        out = stress.run_scenario(s, sc)
        singles.append({"id": r.id, "title": r.title_ru, **_metrics(out), **{k: v for k, v in _meta(r, prep).items() if k in ("currency", "incomeName", "accountName", "params")},
                        "effects": out["effects"]})
    effects = [e for _, p in preps for e in p["effects"]]
    sc = {"id": "combo", "title": " + ".join(r.title_ru for r, _ in preps), "description": "", "effects": effects, "needsVerification": ""}
    stress.config.validate_scenario(sc)
    combined = stress.run_scenario(s, sc)
    combined["items"] = singles
    combined["assumptions"] = [a for _, p in preps for a in []]
    combined["scenarios"] = [{"id": r.id, "title": r.title_ru, "assumptions": r.data["calc"]["assumptions_ru"],
                              "needsSpecialist": r.data["needs_specialist"], "specialist": r.data.get("specialist", []),
                              "investment": bool(r.data.get("investment_disclaimer"))} for r, _ in preps]
    combined["notes"] = combined["notes"] + ["Сценарии складываются: потеря дохода и надбавки считаются от обычного месяца, а не друг от друга."]
    return combined
