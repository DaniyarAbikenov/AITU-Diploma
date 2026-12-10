"""A step towards a goal (K210 / A010): a reminder of the goal only on a real event, at most once a week.

The money and the dates come from services/goals (the outlook and the same inflow the pace reads, SoT-013); the
personal «зачем» of a goal is not put into the card: it stays on the goals screen."""
from datetime import timedelta

from app.insights.evaluators.goals_events import month_text
from app.insights.signals import Signal, not_ready, signal, tenge
from app.insights.snapshot import Snapshot

STEP_DAYS = 7  # the window of the event: the card is there for a week after a step
MILESTONES = (25, 50, 75, 100)


def crossed(before_minor: int, now_minor: int, target_minor: int) -> int | None:
    """The highest milestone (percent of the target) passed between the two amounts, or None."""
    return max((m for m in MILESTONES if before_minor * 100 < m * target_minor <= now_minor * 100), default=None)


@signal("A010")
def a010(s: Snapshot) -> Signal:
    """step = inflow to the goal over the last 7 days (goals.step_since); milestone = 25/50/75/100 % passed by it.
    Triggered by a step > 0. The fingerprint holds only the goal and the milestone: a hidden card comes back after its
    7 days or when a new milestone is passed, not on every top-up."""
    from app.services import goals as goal_svc

    goals = [g for g in s.goals if g.target_minor > 0 and g.outlook is not None]
    if not goals:
        return not_ready("A010", "нет целей")
    since = s.as_of - timedelta(days=STEP_DAYS - 1)
    best = None
    for g in goals:
        step = goal_svc.step_since(s.db, g, since, s.as_of)
        if step <= 0:
            continue
        m = crossed(g.saved_minor - step, g.saved_minor, g.target_minor)
        key = (m or 0, step)
        if best is None or key > best[0]:
            best = (key, g, step, m)
    if best is None:
        return Signal("A010", ready=True, triggered=False, evidence_valid=True, period=s.month, root_cause="goal_step")
    _, g, step, m = best
    o = g.outlook
    pct = min(100, g.saved_minor * 100 // g.target_minor)
    text = (f"Шаг к цели «{g.name}»: +{tenge(step)} за неделю, накоплено {tenge(g.saved_minor)} из "
            f"{tenge(g.target_minor)} ({pct} %).")
    if o.reached:
        text += " Цель набрана."
    elif m:
        text += f" Пройден рубеж {m} %."
    if not o.reached and o.on_track:
        text += f" При нынешнем темпе цель будет набрана: {month_text(o.eta_month)}, к сроку успеваете."
    return Signal("A010", ready=True, triggered=True, evidence_valid=True,
                  values={"goal": f"goal:{g.id}", "milestone": m}, evidence_ids=[f"goal:{g.id}"], summary=text,
                  entity=f"goal:{g.id}", period=s.month, root_cause="goal_step", effort=0.0, urgency=0.1)
