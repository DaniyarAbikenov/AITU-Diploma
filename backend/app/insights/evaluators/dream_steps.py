"""A step towards a dream (K225 / A025): a reminder only on a real event, at most once a week.

The event is money that came into the current stage of a dream (the first stage not yet reached) over the last 7 days,
the same inflow the pace reads (goals.step_since). The dates are the range of services/dreams. The personal «зачем» of
the dream is not put into the card: it stays on the goals screen."""
from datetime import timedelta

from sqlalchemy import select

from app.insights.evaluators.goals_events import month_text
from app.insights.signals import Signal, not_ready, signal, tenge
from app.insights.snapshot import Snapshot
from app.models import Dream, Goal

STEP_DAYS = 7


@signal("A025")
def a025(s: Snapshot) -> Signal:
    from app.services import dreams as dream_svc
    from app.services import goals as goal_svc

    dreams = list(s.db.scalars(select(Dream).where(Dream.user_id == s.user.id).order_by(Dream.id)))
    if not dreams:
        return not_ready("A025", "нет мечт")
    since = s.as_of - timedelta(days=STEP_DAYS - 1)
    best = None
    for d in dreams:
        out = dream_svc.out(s.db, s.user, d, False)
        stage = next((x for x in out.stages if not x.reached), None)
        if stage is None:
            continue
        step = goal_svc.step_since(s.db, s.db.get(Goal, int(stage.goalId)), since, s.as_of)
        if step > 0 and (best is None or step > best[0]):
            best = (step, d, out, stage)
    if best is None:
        return Signal("A025", ready=True, triggered=False, evidence_valid=True, period=s.month, root_cause="dream_step")
    step, d, out, stage = best
    text = (f"Шаг к мечте «{d.name}»: на этап {stage.stage} «{stage.name}» пришло {tenge(step)} за неделю, "
            f"накоплено {tenge(round(stage.saved * 100))} из {tenge(round(stage.target * 100))}.")
    if out.etaFrom and out.etaTo:
        text += (f" Все этапы при нынешнем темпе: {month_text(out.etaFrom)}"
                 + (f" — {month_text(out.etaTo)}." if out.etaTo != out.etaFrom else "."))
    return Signal("A025", ready=True, triggered=True, evidence_valid=True,
                  values={"dream": f"dream:{d.id}", "stage": stage.stage}, evidence_ids=[f"dream:{d.id}"],
                  summary=text, entity=f"dream:{d.id}", period=s.month, root_cause="dream_step", effort=0.0,
                  urgency=0.1)
