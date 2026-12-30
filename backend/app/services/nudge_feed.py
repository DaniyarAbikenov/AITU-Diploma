"""The savings stream of the notification centre: messages made from facts when the centre is opened (spec 3, 4).
Idempotent by `dedupe_key`; the nudges are limited per week. Payments, the radar's gap, the review queue and imports
stay in services/notifications.py. «Отложил» records a contribution by word: the app moves no money."""
import logging
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import as_of, settings
from app.core.errors import ApiError
from app.core.money import to_major, to_minor
from app.domain import forecast as fc
from app.insights.snapshot import Snapshot
from app.models import AssistantEvent, AssistantMessage, PlannedPayment, User
from app.repositories.owned import owned
from app.schemas.engagement import PaydayLineIn
from app.services import fx, nudges, payday_plan, salary_split, sinking
from app.services import goals as goal_svc
from app.services.ledger import context_for

log = logging.getLogger(__name__)

NUDGES = {"payday_plan", "milestone"}  # these count towards the weekly limit
OPEN = {"unread", "read", "snoozed"}


def enabled(db: Session, u: User) -> bool:
    return bool(nudges.var(db, "assistant.nudges")) and (u.insight_settings or {}).get("assistant") is not False


def event(db: Session, u: User, kind: str, message_id: int | None = None, planned_id: int | None = None,
          amount_minor: int | None = None) -> None:
    db.add(AssistantEvent(user_id=u.id, type=kind, message_id=message_id, planned_id=planned_id,
                          amount_minor=amount_minor))


def _shortfall_chance(db: Session, u: User, until: date) -> tuple[int | None, int | None]:
    """The probability of running out before the payment's day, in percent: by real spending and by the stated needs.
    None when unknown or, for real spending, too small to show."""
    try:
        ctx = context_for(db, u)
        if not fc.enough_history(ctx):  # ADR-0003
            return None, None
        days = max(7, min(180, (until - ctx.as_of).days + 1))
        odds = fc.chances(ctx, u.id, days, settings.mc_paths)
    except ApiError:
        return None, None
    pct = round(odds.p * 100)
    if pct < nudges.var(db, "nudge.prob_show_pct"):
        return None, None
    return pct, None if odds.p_plan is None else round(odds.p_plan * 100)


def _wanted(db: Session, u: User, s: Snapshot) -> list[dict]:
    """The messages the facts ask for now: {key, kind, level, facts, planned_id}."""
    today, out = s.as_of, []
    plan = payday_plan.build(s)
    if plan["status"] in ("ready", "gap"):
        o = payday_plan.out(plan)
        heavy = [h for h in o["heavy"] if h["amount"] > 0 or h["status"] != "full"]
        offer = plan["offered"]
        total = to_major(offer["savedMinor"])
        if plan["status"] == "ready" and total > 0:
            facts = {"date": o["payout"]["date"], "received": o["payout"]["amount"], "saved": total,
                     "perDay": to_major(offer["perDayMinor"]),
                     "perDayUntil": offer["perDayUntil"] and offer["perDayUntil"].isoformat(),
                     "perDayLater": None if offer["laterMinor"] is None else to_major(offer["laterMinor"]), "until": o["until"], "heavy": heavy,
                     "computedAt": today.isoformat()}
            if heavy:
                due = date.fromisoformat(heavy[0]["due"])
                facts["chance"], facts["chancePlan"] = _shortfall_chance(db, u, due)
                facts["chanceUntil"] = heavy[0]["due"]
            out.append({"key": f"payday:{o['payout']['date']}", "kind": "payday_plan", "level": "info", "facts": facts,
                        "planned_id": int(heavy[0]["plannedId"]) if heavy else None})
    income = payday_plan.monthly_income(s)
    milestones = sorted(nudges.var(db, "nudge.milestones_days"))
    days = s.pay_days
    for h in payday_plan.heavy_payments(s, today - timedelta(days=1)):
        p, left = h["payment"], (h["due"] - today).days
        base = {"plannedId": str(p.id), "name": h["name"], "due": h["due"].isoformat(), "total": to_major(h["owed"]),
                "saved": to_major(h["saved"]), "left": to_major(h["left"])}
        if h["left"] == 0:
            continue  # put together already: nothing to do, nothing to say
        payouts = nudges.payouts_until(today, days, h["due"], s.settled_payouts)
        base["step"] = to_major(min(h["left"], nudges.round_up(-(-h["left"] // payouts))))
        if (step := next((m for m in milestones if left <= m), None)) is not None:
            out.append({"key": f"milestone:{p.id}:{h['due']}:{step}", "kind": "milestone", "level": "warn",
                        "facts": {**base, "days": left}, "planned_id": p.id})
        if income is None:
            out.append({"key": f"noincome:{today:%Y-%m}", "kind": "no_income", "level": "info", "facts": base,
                        "planned_id": p.id})
    for p in s.planned:  # the day has passed and it was not put together
        if p.direction != "expense" or p.cancelled or p.fund_on is False or not 0 < (today - p.due_on).days <= 14:
            continue
        g = sinking.fund_of(db, p)
        owed = fx.kzt(db, s.planned_left_minor(p), p.currency)
        total = fx.kzt(db, s.planned_amount_minor(p), p.currency)
        saved = goal_svc.current_minor(db, g, today) if g else 0
        if g and owed > saved and nudges.is_heavy(total, income, nudges.var(db, "nudge.heavy_pct"),
                                                  nudges.var(db, "nudge.heavy_abs_minor")):
            out.append({"key": f"missed:{p.id}:{p.due_on}", "kind": "missed", "level": "warn", "planned_id": p.id,
                        "facts": {"plannedId": str(p.id), "name": p.name, "due": p.due_on.isoformat(),
                                  "total": to_major(total), "saved": to_major(saved)}})
    return out


def generate(db: Session, u: User) -> None:
    """Adds the messages that are due; wakes the snoozed ones. Commits."""
    if not enabled(db, u):
        return
    today = as_of(u)
    have = {m.dedupe_key: m for m in db.scalars(select(AssistantMessage).where(AssistantMessage.user_id == u.id))}
    for m in have.values():
        if m.status == "snoozed" and m.snooze_until and m.snooze_until <= today:
            m.status = "unread"
    week_ago = datetime.now(timezone.utc) - timedelta(days=7)
    recent = sum(1 for m in have.values() if m.kind in NUDGES and m.created_at.replace(tzinfo=timezone.utc) >= week_ago)
    limit = int(nudges.var(db, "nudge.max_per_week"))
    in_plan = {int(h["plannedId"]) for m in have.values() if m.kind == "payday_plan"
               and m.created_at.replace(tzinfo=timezone.utc) >= week_ago for h in m.facts.get("heavy", [])}
    for w in _wanted(db, u, Snapshot(db, u)):
        if w["key"] in have:
            old = have[w["key"]]
            if old.status in OPEN and old.kind == "payday_plan":
                old.facts = {**w["facts"], "chance": old.facts.get("chance"),
                             "chancePlan": old.facts.get("chancePlan")}
            continue
        if w["kind"] in NUDGES:
            if recent >= limit or (w["kind"] == "milestone" and w["planned_id"] in in_plan):
                continue
            recent += 1
            in_plan |= {int(h["plannedId"]) for h in w["facts"].get("heavy", [])}
        for m in have.values():  # an older message about the same thing gives way
            if m.status in OPEN and m.kind == w["kind"] and (w["kind"] == "payday_plan" or m.planned_id == w["planned_id"]):
                m.status = "superseded"
        msg = AssistantMessage(user_id=u.id, kind=w["kind"], dedupe_key=w["key"], level=w["level"], facts=w["facts"],
                               planned_id=w["planned_id"], status="unread")
        db.add(msg)
        db.flush()
        event(db, u, "shown", msg.id, w["planned_id"])
    db.commit()


def messages(db: Session, u: User) -> list[AssistantMessage]:
    if not enabled(db, u):
        return []
    return list(db.scalars(select(AssistantMessage).where(AssistantMessage.user_id == u.id,
                                                          AssistantMessage.status.in_(["unread", "read", "acted"]))
                           .order_by(AssistantMessage.id.desc()).limit(30)))


def payment(db: Session, u: User, planned_id: int) -> PlannedPayment:
    p = db.get(PlannedPayment, planned_id)
    if p is None or p.user_id != u.id or p.cancelled:
        raise ApiError(404, "Платёж не найден")
    return p


def put_aside(db: Session, u: User, planned_id: int, amount: float) -> None:
    """A contribution by word to the payment's fund; the fund is made when there is none."""
    p = payment(db, u, planned_id)
    if p.direction != "expense":
        raise ApiError(422, "Копилка бывает только у расхода")
    if sinking.fund_of(db, p) is None:
        p.fund_on = True
        sinking.sync(db, u, as_of(u))
    g = sinking.fund_of(db, p)
    goal_svc.not_linked(db, g)
    goal_svc.contribute(db, g, to_minor(amount), as_of(u))
    event(db, u, "contribution", planned_id=p.id, amount_minor=to_minor(amount))


def apply_plan(db: Session, u: User, lines: list[PaydayLineIn], suggested: float, keep: bool = False) -> None:
    """Records the window «Распределить зарплату»; a second time changes the same split by the difference."""
    s = Snapshot(db, u)
    plan = payday_plan.build(s, editing=True)
    split = salary_split.of(s, plan["payout"]["date"]) if "payout" in plan else None
    if plan["status"] != "ready" and not (plan["status"] == "gap" and split):
        raise ApiError(409, "Эту зарплату сейчас не распределить")
    day = plan["payout"]["date"]
    if split is None and applied(db, u, day):  # applied before splits were kept: there is nothing to change it from
        raise ApiError(409, "План для этого дохода уже применён")
    split = salary_split.save(s, plan, lines, keep)
    total = sum(x["amountMinor"] for x in split.items)
    event(db, u, "plan_applied", amount_minor=total)
    if total != to_minor(suggested):
        event(db, u, "plan_edited", amount_minor=to_minor(suggested))
    for m in db.scalars(select(AssistantMessage).where(AssistantMessage.user_id == u.id,
                                                       AssistantMessage.dedupe_key == f"payday:{day.isoformat()}")):
        m.status = "acted"
    if not db.scalar(select(AssistantMessage.id).where(AssistantMessage.user_id == u.id,
                                                       AssistantMessage.dedupe_key == f"payday:{day.isoformat()}")):
        db.add(AssistantMessage(user_id=u.id, kind="payday_plan", dedupe_key=f"payday:{day.isoformat()}",
                                facts={"date": day.isoformat(), "saved": to_major(total)}, status="acted"))


def applied(db: Session, u: User, day: date) -> bool:
    return db.scalar(select(AssistantMessage.id).where(
        AssistantMessage.user_id == u.id, AssistantMessage.dedupe_key == f"payday:{day.isoformat()}",
        AssistantMessage.status == "acted")) is not None


def act(db: Session, u: User, message_id: int, action: str, planned_id: int | None, amount: float | None) -> None:
    m = owned(db, u, AssistantMessage, message_id, "Сообщение не найдено")
    target = planned_id or m.planned_id
    if action == "read":
        if m.status == "unread":
            m.status = "read"
            event(db, u, "opened", m.id, m.planned_id)
        return
    if action == "saved":
        if target is None or not amount:
            raise ApiError(422, "Укажите платёж и сумму")
        put_aside(db, u, target, amount)
        m.status = "acted"
    elif action == "later":
        m.status, m.snooze_until = "snoozed", as_of(u) + timedelta(days=int(nudges.var(db, "nudge.snooze_days")))
    elif action == "off":
        if target is None:
            raise ApiError(422, "Укажите платёж")
        payment(db, u, target).fund_on = False
        sinking.sync(db, u, as_of(u))
        m.status = "dismissed"
    else:
        m.status = "dismissed"
    event(db, u, "action", m.id, target, to_minor(amount) if amount else None)
