"""Schema check of the catalogue file. Returns a list of {path, message}; never raises on bad records."""
import re

KINDS = ("opportunity", "shock", "decision", "macro")
PREVALENCE = ("mass", "common", "niche")
SPECIALIST = ("legal", "tax", "financial")
AREAS = ("income", "expense", "liquidity", "debt", "assets", "other")
DIRECTIONS = ("up", "down", "both", None)
UNITS = ("kzt", "percent", "months")
TARGETS = ("income", "expense", "debt", "fx")  # asset effects need the user's property and are not part of the catalogue
# where the app finds a starting value of a parameter in the person's own data (the value is not in the catalogue;
# see app/scenario_catalog/defaults.py). A person can always overwrite it
DEFAULT_SOURCES = ("utilities_month", "subscriptions_month", "rent_income_month", "savings_available", "transport_month",
                   "fx_pass_through")
SCOPES = ("income", "account")  # what the person may pick for the scenario: an income source, an account
FX_CURRENCIES = ("USD", "EUR", "RUB")
CHANGES = ("add", "remove", "scale")
PERIODS = ("once", "month")
ID_RE = re.compile(r"^cat-\d{3}$")
KEY_RE = re.compile(r"^[a-z][a-z0-9_]{0,23}$")


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) != float("inf")


def _check_calc(calc, path: str, kind: str, err: list) -> None:
    def bad(p, m):
        err.append({"path": f"{path}.{p}" if p else path, "message": m})

    if not isinstance(calc, dict):
        return bad("", "calc: объект или null")
    params, effects = calc.get("params"), calc.get("effects")
    if not isinstance(params, list) or not params:
        return bad("params", "params: непустой список параметров, которые вводит пользователь")
    keys: set[str] = set()
    for i, p in enumerate(params):
        q = f"params[{i}]"
        if not isinstance(p, dict) or not isinstance(p.get("key"), str) or not KEY_RE.match(p["key"]):
            bad(q, "У параметра нужен key: строчные латинские буквы, цифры, _")
            continue
        if p["key"] in keys:
            bad(q, f"Параметр «{p['key']}» повторяется")
        keys.add(p["key"])
        if not isinstance(p.get("label_ru"), str) or not p["label_ru"].strip():
            bad(f"{q}.label_ru", "Нужна подпись параметра")
        if p.get("unit") not in UNITS:
            bad(f"{q}.unit", f"unit: одно из {', '.join(UNITS)}")
        for f in ("min", "max"):
            if p.get(f) is not None and not _num(p[f]):
                bad(f"{q}.{f}", f"{f}: число или null")
        if _num(p.get("min")) and _num(p.get("max")) and p["min"] > p["max"]:
            bad(f"{q}.min", "min больше max")
        if "default" in p:
            bad(f"{q}.default", "Значений по умолчанию нет: суммы вводит пользователь; начальное значение берётся из данных (default_from)")
        if "default_from" in p and p["default_from"] not in DEFAULT_SOURCES:
            bad(f"{q}.default_from", f"default_from: одно из {', '.join(DEFAULT_SOURCES)}")
        if not isinstance(p.get("required"), bool):
            bad(f"{q}.required", "required: true или false")
    scope = calc.get("scope", [])
    if not isinstance(scope, list) or any(x not in SCOPES for x in scope):
        bad("scope", f"scope: список из {', '.join(SCOPES)}")
    if not isinstance(effects, list) or not effects:
        return bad("effects", "effects: непустой список эффектов")
    for i, e in enumerate(effects):
        q = f"effects[{i}]"
        if not isinstance(e, dict):
            bad(q, "Эффект должен быть объектом")
            continue
        if e.get("target") not in TARGETS:
            bad(f"{q}.target", f"target: одно из {', '.join(TARGETS)}")
        if e.get("change") not in CHANGES:
            bad(f"{q}.change", f"change: одно из {', '.join(CHANGES)}")
        if e.get("period") not in PERIODS:
            bad(f"{q}.period", f"period: одно из {', '.join(PERIODS)}")
        if e.get("sign") not in (1, -1):
            bad(f"{q}.sign", "sign: 1 или -1")
        has_fixed = "fixed" in e
        if has_fixed == ("params" in e):
            bad(q, "Нужно ровно одно из: fixed (доля по определению сценария) или params (список параметров)")
        elif has_fixed:
            if e.get("change") != "remove" or not _num(e["fixed"]) or not 0 < e["fixed"] <= 1:
                bad(f"{q}.fixed", "fixed допустим только у remove, число больше 0 и не больше 1")
        else:
            ps = e.get("params")
            if not isinstance(ps, list) or not ps or any(x not in keys for x in ps):
                bad(f"{q}.params", "params: список ключей параметров этого сценария")
            if not _num(e.get("factor")) or e["factor"] <= 0:
                bad(f"{q}.factor", "factor: положительное число (перевод единиц: % → доля, год → месяц)")
        if "pass_param" in e and (e.get("target") != "fx" or e["pass_param"] not in keys
                                  or next(p for p in params if p["key"] == e["pass_param"])["unit"] != "percent"):
            bad(f"{q}.pass_param", "pass_param: ключ параметра в процентах, только у эффекта курса")
        for f in ("duration_param", "delay_param"):
            if f in e and (e[f] not in keys or next(p for p in params if p["key"] == e[f])["unit"] != "months"):
                bad(f"{q}.{f}", f"{f}: ключ параметра в месяцах")
        if "after_duration" in e and (e["after_duration"] is not True or e.get("period") != "once" or "duration_param" not in e):
            bad(f"{q}.after_duration", "after_duration: true только у разового эффекта, у которого есть duration_param")
        if e.get("target") == "fx" and (e.get("change") != "scale" or e.get("period") != "month"):
            bad(q, "Эффект курса: change scale, period month; валюту выбирает человек")
        if e.get("target") == "income" and e.get("change") == "remove" and not has_fixed:
            bad(q, "Доля потери дохода задаётся определением сценария, не числом из каталога")
    if not isinstance(calc.get("assumptions_ru"), list) or not calc["assumptions_ru"] or not all(
            isinstance(a, str) and a.strip() for a in calc["assumptions_ru"]):
        bad("assumptions_ru", "Нужен список допущений расчёта: что не учитывается")


def validate_record(rec, tags: set[str], known_ids: set[str]) -> list[dict]:
    err: list[dict] = []

    def bad(path, msg):
        err.append({"path": path, "message": msg})

    if not isinstance(rec, dict):
        return [{"path": "", "message": "Запись должна быть объектом"}]
    if not isinstance(rec.get("id"), str) or not ID_RE.match(rec["id"]):
        bad("id", "id вида cat-001")
    elif not isinstance(rec.get("no"), int) or rec["id"] != f"cat-{rec['no']:03d}":
        bad("no", "no: номер в списке, совпадает с id")
    if rec.get("catalog") is not True:
        bad("catalog", "catalog: true")
    if not isinstance(rec.get("title_ru"), str) or not rec["title_ru"].strip() or len(rec["title_ru"]) > 200:
        bad("title_ru", "Заголовок: непустая строка до 200 символов")
    if rec.get("kind") not in KINDS:
        bad("kind", f"kind: одно из {', '.join(KINDS)}")
    if not isinstance(rec.get("category"), str) or not rec["category"].strip() or len(rec["category"]) > 200:
        bad("category", "category: непустая строка до 200 символов")
    if not isinstance(rec.get("category_no"), int):
        bad("category_no", "category_no: целое число")
    req = rec.get("requires")
    if not isinstance(req, list) or any(t not in tags for t in req):
        bad("requires", "requires: список тегов профиля из справочника тегов")
    if not isinstance(rec.get("conditions_ru"), str):
        bad("conditions_ru", "conditions_ru: строка")
    if not isinstance(rec.get("impact_ru"), str):
        bad("impact_ru", "impact_ru: строка")
    imp = rec.get("impact")
    if not isinstance(imp, list) or not imp or any(
            not isinstance(i, dict) or i.get("area") not in AREAS or i.get("dir") not in DIRECTIONS for i in imp):
        bad("impact", "impact: список {area, dir}")
    if rec.get("prevalence") not in PREVALENCE:
        bad("prevalence", f"prevalence: одно из {', '.join(PREVALENCE)}")
    if not isinstance(rec.get("needs_specialist"), bool):
        bad("needs_specialist", "needs_specialist: true или false")
    elif rec["needs_specialist"] != bool(rec.get("specialist")) or any(s not in SPECIALIST for s in rec.get("specialist", [])):
        bad("specialist", "specialist: список из legal, tax, financial; он есть ровно у сценариев со звёздочкой")
    if "investment_disclaimer" in rec and rec["investment_disclaimer"] is not True:
        bad("investment_disclaimer", "investment_disclaimer: true или отсутствует")
    for ref in rec.get("overlaps", []):
        if ref not in known_ids or ref == rec.get("id"):
            bad("overlaps", f"overlaps: неизвестный сценарий «{ref}»")
    if rec.get("effects") != []:
        bad("effects", "У каталожной записи effects пуст: расчёт задаётся в calc")
    if "probability_hint" in rec:
        bad("probability_hint", "Распространённость не вероятность: probability_hint в каталоге не задаётся")
    if rec.get("calc") is not None:
        _check_calc(rec["calc"], "calc", rec.get("kind"), err)
    elif "calc" not in rec:
        bad("calc", "calc: объект или null")
    return err


def validate_file(data) -> dict:
    """{ok, total, errors: [{id, index, path, message}]} for the whole file."""
    if not isinstance(data, dict) or not isinstance(data.get("scenarios"), list):
        return {"ok": False, "total": 0, "errors": [{"id": None, "index": None, "path": "scenarios", "message": "Нужен объект со списком scenarios"}]}
    errors: list[dict] = []
    tags = {t.get("id") for t in data.get("tags", []) if isinstance(t, dict)}
    cats = {c.get("no") for c in data.get("categories", []) if isinstance(c, dict)}
    ids = [r.get("id") for r in data["scenarios"] if isinstance(r, dict)]
    known = set(ids)
    seen: set = set()
    for i, rec in enumerate(data["scenarios"]):
        rid = rec.get("id") if isinstance(rec, dict) else None
        for e in validate_record(rec, tags, known):
            errors.append({"id": rid, "index": i, **e})
        if rid in seen:
            errors.append({"id": rid, "index": i, "path": "id", "message": f"id «{rid}» повторяется"})
        seen.add(rid)
        if isinstance(rec, dict) and rec.get("category_no") not in cats:
            errors.append({"id": rid, "index": i, "path": "category_no", "message": "Категории нет в списке categories"})
    return {"ok": not errors and bool(data["scenarios"]), "total": len(data["scenarios"]), "errors": errors}
