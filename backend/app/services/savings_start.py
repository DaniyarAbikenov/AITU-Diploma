"""«С чего начать экономить»: where the money goes by place, the repeating charges, and one step at a time.

The figure is counted only from what was really spent in the last full months, without moves between own accounts and
without needs: `for the top PLACES places (a subscription is not a place) the gap between the usual month and the
person's own calm month + subscriptions the person has not decided to keep`. The calm month is the lower quartile of
the place's monthly spending (a month without it counts as 0): a sum the person has already lived within, so it is not
a percentage chosen for everyone. With fewer than `calm_min_months` full months it falls back to `cut_share`, and the
line says so. Places are
operations grouped by `merchant_hints.key` (the same names, however a bank writes them); what has no name (a bank, a
marketplace, a person) stays in its category only. Nothing here moves money and nothing is promised: it says «около».
"""
from collections import Counter, defaultdict
from datetime import date, timedelta
from statistics import median

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.domain.months import add_months
from app.insights.snapshot import Snapshot
from app.models import (
    MerchantAlias,
    SavingsSkip,
    SpendGroup,
    SpendTarget,
    SubscriptionDecision,
    SystemVariable,
    User,
)
from app.services import analytics, categories, fx, merchant_hints, path, subscription_perks, sysvars

VARIABLES = {
    "savings_start.months": (3, "«С чего начать экономить»: сколько полных месяцев смотреть", "мес."),
    "savings_start.cut_share": (0.2, "Насколько сократить топ мест в расчёте (доля)", None),
    "savings_start.calm_min_months": (3, "Сколько полных месяцев нужно, чтобы взять «спокойный месяц» вместо доли", "мес."),
    "savings_start.calm_quantile": (0.25, "«Спокойный месяц»: какая доля месяцев по месту была ниже (квартиль)", None),
    "savings_start.min_months": (2, "Меньше месяцев данных: сумму не показываем", "мес."),
    "savings_start.max_xp_steps_per_day": (2, "Шагов с XP в день, не больше", None),
    "savings_start.check_after_days": (35, "Через сколько дней проверять отменённую подписку", "дн."),
}
PLACES = 5
STEP_XP = 3
HIDDEN = "-"
# needs, and money that is not spending on a place; food stays: groceries are places too
NOT_PLACES = ("transfers", "savings", "income")
COFFEE = ("kofe", "kofiks", "starbuks", "tomo", "kava", "bariista", "barista")
RECUR_TIMES, RECUR_GAP, RECUR_SPREAD = 3, (26, 35), 0.10
# a purchase made every month is still a purchase: these stay places, however regular
SHOPPING = {"food", "cafe", "transport", "shopping"}


def ensure_variables(db: Session) -> None:
    for key, (value, title, unit) in VARIABLES.items():
        if db.scalar(select(SystemVariable).where(SystemVariable.key == key)) is None:
            sysvars.put(db, key, value, None, category="threshold", title_ru=title, unit=unit,
                        note="временное значение по умолчанию")
    db.commit()


def var(db: Session, key: str):
    return sysvars.get(db, f"savings_start.{key}", VARIABLES[f"savings_start.{key}"][0])


# ---- the spending the figure is counted from

def _excluded(db: Session, user_id: int) -> set[str]:
    return (categories.essential_ids(db, user_id) - {"food"}) | set(NOT_PLACES)


def _ops(s: Snapshot, start: date, end: date) -> list[tuple]:
    """(operation, day, tenge minor) of spending in the window: needs, own moves and unrated foreign money aside."""
    out_of = _excluded(s.db, s.user.id)
    out = []
    for t in s.transactions:
        d = s.day(t)
        if not (start <= d <= end) or s.is_own_transfer(t) or t.category_id in out_of:
            continue
        spent = 0 if t.unplanned else analytics.spending(t.user_kind, s.amount(t), t.savings_topup)
        kzt = fx.event_kzt(s.db, spent, t.currency, d) if spent else None
        if kzt:
            out.append((t, d, kzt))
    return out


def _window(s: Snapshot) -> tuple[date, date, list[str]]:
    """The last full months and the ones of them that have any operation (as «YYYY-MM»)."""
    first = s.as_of.replace(day=1)
    start = add_months(first, -int(var(s.db, "months")))
    end = first - timedelta(days=1)
    seen = {(d.year, d.month) for d in (s.day(t) for t in s.transactions) if start <= d <= end}
    return start, end, [f"{y}-{m:02d}" for y, m in sorted(seen)]


def calm_level(by_month: dict[str, int], months: list[str], quantile: float) -> int:
    """The calm month of a place: the lower quartile of its spending over `months` (a month without it is 0). The
    minimum would be a holiday or a month with data missing; the quartile is a level the person reached often."""
    vals = sorted(by_month.get(m, 0) for m in months)
    if not vals:
        return 0
    pos = (len(vals) - 1) * quantile
    lo = int(pos)
    hi = min(lo + 1, len(vals) - 1)
    return int(vals[lo] + (vals[hi] - vals[lo]) * (pos - lo))


def _aliases(db: Session, user_id: int) -> dict[str, MerchantAlias]:
    return {a.key: a for a in db.scalars(select(MerchantAlias).where(MerchantAlias.user_id == user_id))}


def _place_of(t, aliases: dict[str, MerchantAlias]) -> tuple[str | None, MerchantAlias | None]:
    k = merchant_hints.key(t.merchant)
    a = aliases.get(k) if k else None
    return (a.group_key if a else k), a


def _collect(ops: list[tuple], aliases) -> dict[str, dict]:
    found: dict[str, dict] = {}
    for t, d, v in ops:
        k, a = _place_of(t, aliases)
        if k is None or k == HIDDEN:
            continue
        p = found.setdefault(k, {"total": 0, "visits": 0, "names": Counter(), "keys": set(), "label": None,
                                 "months": defaultdict(int), "cats": Counter(), "checks": []})
        p["total"] += v
        p["visits"] += 1 if v > 0 else 0
        if v > 0:
            p["checks"].append(v)
        p["names"][t.merchant.strip()] += 1
        p["keys"].add(merchant_hints.key(t.merchant))
        p["months"][f"{d.year}-{d.month:02d}"] += v
        p["cats"][t.category_id] += 1
        if a and a.label:
            p["label"] = a.label
    return found


def recurring(s: Snapshot, aliases) -> list[dict]:
    """Charges that come back: one place, almost one sum, about a month apart, three times or more. A charge of the
    category «Подписки» needs two. Needs (rent, loans, utilities) never count."""
    by: dict[str, list[tuple]] = defaultdict(list)
    for t, d, v in _ops(s, s.as_of - timedelta(days=120), s.as_of):
        k, _ = _place_of(t, aliases)
        if k and k != HIDDEN and v > 0:
            by[k].append((d, v, t))
    out = []
    for k, rows in by.items():
        rows.sort(key=lambda r: r[0])
        typical = int(median(v for _, v, _ in rows))
        same = [r for r in rows if abs(r[1] - typical) <= typical * RECUR_SPREAD]
        gaps = [(b[0] - a[0]).days for a, b in zip(same, same[1:], strict=False)]
        monthly = bool(gaps) and all(RECUR_GAP[0] <= g <= RECUR_GAP[1] for g in gaps)
        subscription = sum(1 for _, _, t in rows if t.category_id == "subscriptions") * 2 > len(rows)
        if not subscription and rows[-1][2].category_id in SHOPPING:
            continue
        if not monthly or len(same) != len(rows) or len(same) < (2 if subscription else RECUR_TIMES):
            continue
        out.append({"key": k, "name": rows[-1][2].merchant.strip(), "monthlyMinor": typical,
                    "lastOn": rows[-1][0]})
    return sorted(out, key=lambda x: -x["monthlyMinor"])


def _decisions(db: Session, user_id: int) -> dict[str, SubscriptionDecision]:
    return {x.key: x for x in db.scalars(select(SubscriptionDecision).where(SubscriptionDecision.user_id == user_id))}


def _groups(db: Session, user_id: int) -> list[SpendGroup]:
    return list(db.scalars(select(SpendGroup).where(SpendGroup.user_id == user_id).order_by(SpendGroup.id)))


def _targets(db: Session, user_id: int) -> list[SpendTarget]:
    return list(db.scalars(select(SpendTarget).where(SpendTarget.user_id == user_id).order_by(SpendTarget.id)))


def _money(minor: int) -> float:
    return minor / 100


def _round_thousand(minor: float) -> int:
    return int(round(minor / 100_000)) * 100_000


# ---- the screen

def overview(s: Snapshot) -> dict:
    db, user = s.db, s.user
    start, end, seen = _window(s)
    months = len(seen)
    aliases = _aliases(db, user.id)
    ops = _ops(s, start, end)
    spent = sum(v for _, _, v in ops)
    per = max(months, 1)
    found = _collect(ops, aliases)
    decisions = _decisions(db, user.id)
    subs = [x for x in recurring(s, aliases) if (d := decisions.get(x["key"])) is None or d.decision != "not"]
    sub_keys = {x["key"] for x in subs}
    month_ops = _ops(s, s.as_of.replace(day=1), s.as_of)
    now = _collect(month_ops, aliases)
    now_cat = Counter()
    for t, _, v in month_ops:
        now_cat[t.category_id] += v
    targets = {(t.kind, t.ref): t for t in _targets(db, user.id)}
    names = categories.names(db, user.id)

    def target(kind: str, ref: str, spent_now: int) -> dict | None:
        t = targets.get((kind, ref))
        return None if t is None else {"id": t.id, "limit": _money(t.limit_minor), "spent": _money(spent_now)}

    ranked = sorted(((k, p) for k, p in found.items() if p["total"] > 0), key=lambda x: -x[1]["total"])
    calm_on = months >= int(var(db, "calm_min_months"))
    quantile = float(var(db, "calm_quantile"))
    places = [{"key": k, "name": p["label"] or p["names"].most_common(1)[0][0],
               "monthly": _money(p["total"] // per), "visits": p["visits"],
               "calm": _money(calm_level(p["months"], seen, quantile)) if calm_on else None,
               "check": _money(int(median(p["checks"]))) if p["checks"] else None,
               "subscription": p["cats"].most_common(1)[0][0] == "subscriptions",
               "average": _money(p["total"] // max(p["visits"], 1)), "share": p["total"] / spent if spent else 0,
               "keys": sorted(p["keys"]),
               "byMonth": [{"month": m, "amount": _money(v)} for m, v in sorted(p["months"].items())],
               "target": target("place", k, now.get(k, {}).get("total", 0))}
              for k, p in ranked if k not in sub_keys]
    by_cat = Counter()
    for t, _, v in ops:
        by_cat[t.category_id] += v
    cats = [{"id": c, "name": names.get(c, c), "monthly": _money(v // per), "share": v / spent if spent else 0,
             "target": target("category", c, now_cat.get(c, 0))}
            for c, v in by_cat.most_common() if v > 0]
    unnamed = sum(v for t, _, v in ops if merchant_hints.key(t.merchant) is None)

    check_after = int(var(db, "check_after_days"))
    wins = []
    for x in subs:
        d = decisions.get(x["key"])
        still = bool(d and d.decision == "cancel" and (s.as_of - d.on).days >= check_after and x["lastOn"] > d.on)
        wins.append({"key": x["key"], "name": x["name"], "monthly": _money(x["monthlyMinor"]),
                     "decision": d.decision if d else None, "stillCharged": still,
                     "perk": None if d and d.decision == "cancel" else subscription_perks.for_charge(x["name"])})

    share = float(var(db, "cut_share"))
    potential = None
    lines: list[dict] = []
    if months >= int(var(db, "min_months")):
        total = 0.0
        # a subscription is decided on its own below, a place is something one can spend less at
        for p in [p for p in places if not p["subscription"]][:PLACES]:
            if p["calm"] is not None:
                part = max(0.0, p["monthly"] - p["calm"]) * 100
                if part <= 0:
                    continue  # already at the calm level: nothing to ask for
                visits = round(part / (p["check"] * 100)) if p["check"] else None
                line = {"basis": "calm", "calm": p["calm"], "visits": visits or None}
            else:
                part = p["monthly"] * 100 * share
                line = {"basis": "share", "calm": None, "visits": None}
            total += part
            lines.append({"name": p["name"], "monthly": p["monthly"], "part": _money(round(part)), **line})
        for w in wins:
            if w["decision"] is None or w["stillCharged"]:
                total += w["monthly"] * 100
                lines.append({"name": w["name"], "monthly": w["monthly"], "part": w["monthly"], "basis": "subscription",
                              "calm": None, "visits": None})
        potential = _money(_round_thousand(total))
    for p in places:  # only the lines above needed these
        del p["check"], p["subscription"]

    coffee = [p for p in places if any(w in k for k in p["keys"] for w in COFFEE)]
    groups = []
    for g in _groups(db, user.id):
        mine = [p for p in places if set(p["keys"]) & set(g.keys)]
        groups.append({"id": g.id, "label": g.label, "keys": g.keys,
                       "monthly": sum(p["monthly"] for p in mine),
                       "target": target("group", str(g.id), sum(now.get(p["key"], {}).get("total", 0) for p in mine))})
    suggestion = None
    if len(coffee) >= 2 and not groups:
        suggestion = {"label": "Кофейни", "keys": sorted({k for p in coffee for k in p["keys"]}),
                      "monthly": sum(p["monthly"] for p in coffee)}

    out = {"potential": potential, "months": months, "cutShare": share, "potentialLines": lines,
           "places": places, "categories": cats, "quickWins": wins, "groups": groups,
           "coffeeSuggestion": suggestion, "uncoveredShare": unnamed / spent if spent else 0}
    out.update(_steps(s, out))
    out["weekly"] = weekly_on(db, user)
    return out


# ---- steps and XP

def _key(step: str) -> str:
    return f"sv:{step}"[:40]


def _queue(data: dict) -> list[dict]:
    """Every step this person has, in order; `met` = the data shows it is done."""
    def place(p: dict) -> dict:
        return {"id": f"place:{p['key']}"[:37], "kind": "place", "ref": p["key"], "name": p["name"],
                "visits": p["visits"], "amount": p["monthly"], "suggested": round(p["calm"] if p["calm"] is not None else p["monthly"] * (1 - data["cutShare"]), -2),
                "met": p["target"] is not None}

    top = data["places"][:PLACES]
    steps = [place(p) for p in top[:1]]
    if data["quickWins"]:
        waiting = [w for w in data["quickWins"] if w["decision"] is None]
        steps.append({"id": "subs", "kind": "subs", "ref": None, "name": None, "visits": len(data["quickWins"]),
                      "amount": sum(w["monthly"] for w in data["quickWins"]), "suggested": None, "met": not waiting})
    steps += [place(p) for p in top[1:]]
    group = data["groups"][0] if data["groups"] else data["coffeeSuggestion"]
    if group:
        ids = group.get("id")
        steps.append({"id": "group:coffee", "kind": "group", "ref": str(ids) if ids else None, "name": group["label"],
                      "visits": None, "amount": group["monthly"],
                      "suggested": round(group["monthly"] * (1 - data["cutShare"]), -2),
                      "met": bool(group.get("target")), "keys": group["keys"]})
    if steps:
        steps.append({"id": "weekly", "kind": "weekly", "ref": None, "name": None, "visits": None, "amount": None,
                      "suggested": None, "met": False})
    return steps


def _steps(s: Snapshot, data: dict) -> dict:
    awards = path.awards_of(s.db, s.user)
    skipped = {x.step for x in s.db.scalars(select(SavingsSkip).where(SavingsSkip.user_id == s.user.id,
                                                                     SavingsSkip.on == s.as_of))}
    queue = _queue(data) if data["potential"] is not None else []
    done = [q for q in queue if q["met"] or _key(q["id"]) in awards]
    left = [q for q in queue if q not in done]
    left.sort(key=lambda q: q["id"] in skipped)  # stable: skipped ones go last, in their order
    step = None
    if left:
        step = {k: v for k, v in left[0].items() if k != "met"}
        step |= {"xp": STEP_XP, "index": len(done) + 1, "total": len(queue)}
    return {"step": step, "done": [{"id": q["id"], "kind": q["kind"], "name": q["name"]} for q in done]}


def settle(db: Session, user: User, said: str | None = None) -> int:
    """Pays for the steps the data now shows as done (and `said`, taken on the person's word). Returns the XP."""
    s = Snapshot(db, user)
    data = overview(s)
    awards = path.awards_of(db, user)
    limit = int(var(db, "max_xp_steps_per_day"))
    paid = 0
    for q in _queue(data):
        key = _key(q["id"])
        if key in awards or not (q["met"] or q["id"] == said):
            continue
        today = sum(1 for k, a in awards.items() if k.startswith("sv:") and a.awarded_on == s.as_of and a.xp)
        xp = STEP_XP if today < limit else 0  # over the cap the step is still done
        if path._pay(db, user, awards, key, xp, s.as_of):
            paid += xp
    db.commit()
    return paid


# ---- the weekly look: a line in the notification centre

WEEKLY_OFF = "weekly:off"


def weekly_on(db: Session, user: User) -> bool:
    if _key("weekly") not in path.awards_of(db, user):
        return False
    return db.scalar(select(SavingsSkip.id).where(SavingsSkip.user_id == user.id, SavingsSkip.step == WEEKLY_OFF)) is None


def set_weekly(db: Session, user: User, on: bool) -> None:
    off = db.scalar(select(SavingsSkip).where(SavingsSkip.user_id == user.id, SavingsSkip.step == WEEKLY_OFF))
    if on and off is not None:
        db.delete(off)
    elif not on and off is None:
        db.add(SavingsSkip(user_id=user.id, step=WEEKLY_OFF, on=Snapshot(db, user).as_of))
    db.commit()


def week_spent(s: Snapshot) -> int:
    """Tenge minor spent in the last seven days, needs and own moves aside."""
    return sum(v for _, _, v in _ops(s, s.as_of - timedelta(days=6), s.as_of))


# ---- what the person says

def skip(db: Session, user: User, step: str) -> None:
    s = Snapshot(db, user)
    row = db.scalar(select(SavingsSkip).where(SavingsSkip.user_id == user.id, SavingsSkip.step == step))
    if row is None:
        db.add(SavingsSkip(user_id=user.id, step=step, on=s.as_of))
    else:
        row.on = s.as_of
    db.commit()


def set_target(db: Session, user: User, kind: str, ref: str, limit_minor: int) -> None:
    if kind == "group" and not any(str(g.id) == ref for g in _groups(db, user.id)):
        raise ApiError(404, "Группа не найдена")
    row = db.scalar(select(SpendTarget).where(SpendTarget.user_id == user.id, SpendTarget.kind == kind,
                                              SpendTarget.ref == ref))
    if row is None:
        db.add(SpendTarget(user_id=user.id, kind=kind, ref=ref, limit_minor=limit_minor,
                           created_on=Snapshot(db, user).as_of))
    else:
        row.limit_minor = limit_minor
    db.commit()


def drop(db: Session, user: User, model, row_id: int) -> None:
    row = db.get(model, row_id)
    if row is None or row.user_id != user.id:
        raise ApiError(404, "Не найдено")
    if model is SpendGroup:
        db.execute(delete(SpendTarget).where(SpendTarget.user_id == user.id, SpendTarget.kind == "group",
                                             SpendTarget.ref == str(row_id)))
    db.delete(row)
    db.commit()


def decide(db: Session, user: User, key: str, decision: str | None) -> None:
    row = db.scalar(select(SubscriptionDecision).where(SubscriptionDecision.user_id == user.id,
                                                       SubscriptionDecision.key == key))
    if decision is None:
        if row is not None:
            db.delete(row)
    elif row is None:
        db.add(SubscriptionDecision(user_id=user.id, key=key, decision=decision, on=Snapshot(db, user).as_of))
    elif row.decision != decision:
        row.decision, row.on = decision, Snapshot(db, user).as_of
    db.commit()


def alias(db: Session, user: User, keys: list[str], group_key: str, label: str | None) -> None:
    """Writes «these are one place» (or HIDDEN: not a place) for each key."""
    mine = _aliases(db, user.id)
    for k in keys:
        row = mine.get(k)
        if row is None:
            db.add(MerchantAlias(user_id=user.id, key=k, group_key=group_key, label=label))
        else:
            row.group_key, row.label = group_key, label
    db.commit()


def add_group(db: Session, user: User, label: str, keys: list[str]) -> int:
    row = SpendGroup(user_id=user.id, label=label, keys=keys)
    db.add(row)
    db.commit()
    return row.id
