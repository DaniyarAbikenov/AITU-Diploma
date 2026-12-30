"""«Распределить зарплату»: what the person decided to do with one payout (models/plan.SalarySplit).

A split is a list of items {key, type, id, name, mode, value, amountMinor, word, done}. Goals and heavy payments are
contributions by word (`word`), so the goal holds them. Everything else (the reserve, the own items, a goal that reads an
account) has no other record: it is held back from the daily limit (`Snapshot.split_held`) until the person marks it done
or the period of the payout ends. Nothing here moves money."""
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.money import to_major, to_minor
from app.insights.snapshot import Snapshot
from app.models import AllocationRule, Goal, IncomeAllocation, SalarySplit, User
from app.services import goals as goal_svc
from app.services import money_plan as mp
from app.services import sinking

MAX_OWN = 20


def of(s: Snapshot, payout_on: date) -> SalarySplit | None:
    return s.db.scalar(select(SalarySplit).where(SalarySplit.user_id == s.user.id, SalarySplit.payout_on == payout_on))


def current(s: Snapshot) -> SalarySplit | None:
    """The split of the period that is still running."""
    return s.db.scalar(select(SalarySplit).where(SalarySplit.user_id == s.user.id, SalarySplit.until >= s.as_of)
                       .order_by(SalarySplit.payout_on.desc()).limit(1))


def _key(kind: str, ident: int | str | None) -> str:
    return kind if ident is None else f"{kind}:{ident}"


def _word_goal(db: Session, x: dict) -> Goal | None:
    """The goal that holds a contribution by word of this item."""
    if not x["word"]:
        return None
    return db.scalar(select(Goal).where((Goal.planned_id if x["type"] == "planned" else Goal.id) == int(x["id"])))


def counted(s: Snapshot, split: SalarySplit | None) -> int:
    """What this split takes off the available money now: given back while the person changes it."""
    total, held = 0, dict(s.word_held_by_goal)
    for x in split.items if split else []:
        if x["done"]:
            continue
        g = _word_goal(s.db, x)
        if not x["word"]:
            total += x["amountMinor"]
        elif g is not None:
            take = min(x["amountMinor"], held.get(g.id, 0))
            held[g.id] = held.get(g.id, 0) - take
            total += take
    return total


def _amount(received: int, mode: str, value: int) -> int:
    return received * value // 10_000 if mode == "percent" else value


def _defaults(s: Snapshot, received: int, usual: dict, reserve_need: int, goals: list[dict]) -> dict[str, dict]:
    """What the window opens with, by key: the last kept split, else the person's rules, else the usual share."""
    kept = s.db.scalar(select(SalarySplit).where(SalarySplit.user_id == s.user.id)
                       .order_by(SalarySplit.payout_on.desc()).limit(1))
    if kept is not None and kept.keep:
        return {x["key"]: x for x in kept.items if x["type"] != "planned"}
    out: dict[str, dict] = {}

    def put(key: str, amount: int, mode: str = "fixed", value: int | None = None, name: str = "") -> None:
        if amount > 0:
            out[key] = {"key": key, "type": key.split(":")[0], "name": name, "mode": mode,
                        "value": amount if value is None else value}

    rules = list(s.db.scalars(select(AllocationRule).where(AllocationRule.user_id == s.user.id)
                              .order_by(AllocationRule.position)))
    if rules:
        for n, r in enumerate(rules, 1):
            if r.kind == "tax":
                put(_key("own", n), _amount(received, r.mode, r.value), r.mode, r.value, r.name)
            elif r.kind == "reserve":
                put("reserve", _amount(received, r.mode, r.value), r.mode, r.value)
            else:
                for g in mp.distribute(_amount(received, r.mode, r.value), goals):
                    put(_key("goal", g["id"]), g["amountMinor"])
        return out
    for g in usual["goals"]:
        put(_key("goal", g["id"]), g["amountMinor"])
    put("reserve", min(reserve_need, usual["reserveMinor"]))
    return out


def rows(s: Snapshot, received: int, usual: dict, heavy: list[dict], split: SalarySplit | None) -> list[dict]:
    """The rows of the window: the reserve, the goals, the heavy payments, the own items."""
    funds = {f.goal_id for f in s.sinking_funds} | {h["goal"].id for h in heavy if h["goal"]}
    targets = mp.targets(s)
    goals = [t for t in targets if t["type"] == "goal" and int(t["id"]) not in funds]
    need = next((t["needMinor"] for t in targets if t["type"] == "reserve"), 0)
    chosen = ({x["key"]: x for x in split.items if not x["done"]} if split else _defaults(s, received, usual, need, goals))

    def row(key: str, name: str, ident: str | None = None, fallback: int = 0, **extra) -> dict:
        x = chosen.get(key)
        mode, value = (x["mode"], x["value"]) if x else ("fixed", fallback)
        return {"key": key, "type": key.split(":")[0], "id": ident, "name": name, "mode": mode, "value": value,
                "amountMinor": _amount(received, mode, value), **extra}

    # what this split has already put into the goal is in the row's own field
    mine = {x["key"]: x["amountMinor"] for x in split.items if x["word"]} if split else {}
    out = [row("reserve", "Резерв")] if need or "reserve" in chosen else []
    views = {g.id: g for g in s.goals}
    ids = [int(t["id"]) for t in goals]
    ids += [i for k in chosen if k.startswith("goal:") and (i := int(k[5:])) in views and i not in ids]
    for i in ids:
        g = views[i]
        out.append(row(f"goal:{i}", g.name, str(i), savedMinor=g.saved_minor - mine.get(f"goal:{i}", 0),
                       totalMinor=g.target_minor))
    for h in heavy:
        key = f"planned:{h['payment'].id}"
        if h["left"] > 0 or key in chosen:
            out.append(row(key, h["name"], str(h["payment"].id), 0 if split else h["step"].minor, savedMinor=h["saved"],
                           totalMinor=h["total"], due=h["due"], payouts=h["payouts"]))
    out += [row(k, x["name"]) for k, x in chosen.items() if x["type"] == "own"]
    return out


def out(split: SalarySplit | None) -> dict | None:
    if split is None or not split.items:
        return None
    return {"date": split.payout_on.isoformat(), "until": split.until.isoformat(), "keep": split.keep,
            "total": to_major(sum(x["amountMinor"] for x in split.items)),
            "items": [{"key": x["key"], "type": x["type"], "name": x["name"], "amount": to_major(x["amountMinor"]),
                       "held": not x["word"] and not x["done"], "done": x["done"]} for x in split.items]}


def _item(db: Session, u: User, line, received: int, own: int) -> dict:
    """One line of the window as it is stored. `own`: the number of the own item."""
    mode, value = ("percent", round(line.percent * 100)) if line.percent is not None else ("fixed", to_minor(line.amount))
    x = {"type": line.type, "id": None, "mode": mode, "value": value, "amountMinor": _amount(received, mode, value),
         "word": False, "done": False}
    if line.type == "own":
        return {**x, "key": _key("own", own), "name": line.name.strip()}
    if line.type == "reserve":
        return {**x, "key": "reserve", "name": "Резерв"}
    from app.repositories.owned import owned
    from app.services.nudge_feed import payment

    if line.type == "planned":
        p = payment(db, u, line.id)
        if p.direction != "expense":
            raise ApiError(422, "Копилка бывает только у расхода")
        g, name = sinking.fund_of(db, p), p.name
    else:
        g = owned(db, u, Goal, line.id, "Цель не найдена")
        name = g.name
    linked = g is not None and goal_svc.account_of(db, g) is not None  # its money is the balance of that account
    return {**x, "key": _key(line.type, line.id), "id": str(line.id), "name": name, "word": not linked}


def save(s: Snapshot, plan: dict, lines: list, keep: bool) -> SalarySplit:
    """Records the split of the plan's payout, or changes the recorded one by the difference. Does not commit."""
    from app.services.nudge_feed import put_aside

    db, u, received = s.db, s.user, plan["payout"]["amount"]
    split = of(s, plan["payout"]["date"])
    before = split.items if split else []
    done = [x for x in before if x["done"]]
    number = max([int(x["key"][4:]) for x in done if x["type"] == "own"], default=0)
    items = []
    for line in lines:
        number += line.type == "own"
        items.append(_item(db, u, line, received, number))
    items = [x for x in items if x["amountMinor"] > 0]
    if len({x["key"] for x in items}) != len(items):
        raise ApiError(422, "Один пункт указан дважды")
    if sum(x["type"] == "own" for x in items) > MAX_OWN:
        raise ApiError(422, f"Не больше {MAX_OWN} своих пунктов")
    if sum(x["amountMinor"] for x in items) > plan["can"]:
        raise ApiError(422, "Распределено больше, чем свободно. Уменьшите суммы.")
    old = {x["key"]: x for x in before if x["word"]}
    new = {x["key"]: x for x in items if x["word"]}
    for key in [*old, *(k for k in new if k not in old)]:
        x = new.get(key) or old[key]
        delta = (new[key]["amountMinor"] if key in new else 0) - (old[key]["amountMinor"] if key in old else 0)
        if delta > 0 and x["type"] == "planned":
            put_aside(db, u, int(x["id"]), to_major(delta))
        elif delta and (g := _word_goal(db, x)) is not None:
            if delta > 0:
                goal_svc.contribute(db, g, delta, s.as_of)
            elif (back := min(-delta, g.saved_minor)) > 0:
                goal_svc.take_out(db, g, back, s.as_of)
    if split is None:
        split = SalarySplit(user_id=u.id, payout_on=plan["payout"]["date"])
        db.add(split)
    split.until, split.items, split.keep = plan["until"], [*done, *items], keep
    _close_proposals(db, u, plan["payout"]["transactions"])
    return split


def _close_proposals(db: Session, u: User, tx_ids: list[int]) -> None:
    """The payout is split here: the split by the rules is not offered for it a second time."""
    if db.scalar(select(AllocationRule.id).where(AllocationRule.user_id == u.id).limit(1)) is None:
        return
    known = set(db.scalars(select(IncomeAllocation.transaction_id).where(
        IncomeAllocation.user_id == u.id, IncomeAllocation.transaction_id.in_(tx_ids))))
    for i in tx_ids:
        if i not in known:
            db.add(IncomeAllocation(user_id=u.id, transaction_id=i, items=[], status="skipped"))


def mark_done(s: Snapshot, key: str) -> None:
    """The money of a held item has left the account: it is not taken off the limit any more. Does not commit."""
    split = current(s)
    if split is None or not any(x["key"] == key and not x["word"] and not x["done"] for x in split.items):
        raise ApiError(404, "Пункт не найден")
    split.items = [{**x, "done": True} if x["key"] == key else x for x in split.items]
