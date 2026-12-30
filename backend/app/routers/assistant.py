"""The assistant's chips (services/assistant.py). Each answer is built from the same figures the screens show."""
from collections import Counter
from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import as_of, settings
from app.core.db import get_db
from app.core.errors import ApiError
from app.core.money import to_major
from app.core.ratelimit import hit
from app.core.security import current_user
from app.deps import gate
from app.domain import forecast as fc
from app.models import User
from app.schemas import (
    AssistantAnswerOut,
    AssistantAskIn,
    AssistantChatIn,
    AssistantChatOut,
    AssistantOut,
    AssistantQuestionOut,
    ChatHistoryOut,
    ChatTurnOut,
)
from app.services import assistant as svc
from app.services import assistant_agent, categories, challenge, chat_history, decisions, subcategories
from app.services.ledger import context_for
from app.services.limit_sentence import limit_sentence
from app.services.plan_view import money_plan

router = APIRouter(tags=["assistant"], dependencies=[Depends(gate("assistant"))])
money, day = svc.money, svc.day


def _limit(db: Session, u: User) -> str:
    return limit_sentence(db, u)


def _gap(db: Session, u: User) -> str:
    ctx = context_for(db, u)
    if not fc.enough_history(ctx):  # ADR-0003
        return (f"Прогноз с вероятностями открывается после {fc.PROBABILITY_MIN_DAYS} дней истории, сейчас их "
                f"{fc.history_days(ctx)}. Загрузите выписки за больший период.")
    odds = fc.chances(ctx, u.id, 90, settings.mc_paths)
    m = decisions.metrics(odds.ctx, odds.paths)
    pct = round(odds.p * 100)
    chance = (f"Шанс уйти в минус за 90 дней {pct} %." if odds.daily is None else
              f"При нынешних тратах, {money(odds.daily)} в день, шанс уйти в минус за 90 дней {pct} %.")
    if odds.p_plan is not None:
        by_plan = round(odds.p_plan * 100)
        chance += (f" Если тратить {money(odds.daily_plan)}, как в плане, "
                   + ("денег хватит." if by_plan == 0 else f"шанс {by_plan} %."))
    low = f"Обычно остаток не ниже {money(m['minBalance'])} около {day(date.fromisoformat(m['minDate']))}."
    if m["firstNegative"]:
        return f"Скорее всего деньги закончатся около {day(date.fromisoformat(m['firstNegative']))}. {chance}"
    return f"По прогнозу на 90 дней деньги не заканчиваются. {low} {chance}"


def _top(db: Session, u: User) -> str:
    today = as_of(u)
    sums: Counter = Counter()
    for x in subcategories.spent(db, u, today.replace(day=1), today):
        if x.category != "savings":
            sums[x.category] += x.amount_minor
    if not sums:
        return "За этот месяц операций ещё нет. Загрузите выписку."
    names = categories.names(db, u.id)
    top = ", ".join(f"{names.get(k, k)} {money(to_major(v))}" for k, v in sums.most_common(3))
    return f"С начала месяца потрачено {money(to_major(sum(sums.values())))}. Больше всего: {top}."


def _reserve(db: Session, u: User) -> str:
    r = money_plan(u=u, db=db)["accounts"]["reserve"]
    if r["days"] is None:
        return "Запас в днях пока не посчитать: нужны накопления, обязательные платежи и ежедневные потребности."
    text = (f"Накоплений {money(r['savings'])} хватит на {r['days']} дн. обязательных расходов "
            f"({money(r['essentialMonth'])} в месяц).")
    if r["missingToTarget"]:
        text += f" До цели в {r['targetDays']} дней не хватает {money(r['missingToTarget'])}."
    return text


def _save(db: Session, u: User) -> str:
    offer = challenge.choices(db, u)
    if not offer:
        return "Пока не из чего выбрать: нужны траты за последние четыре недели."
    c = offer[0]
    return (f"Больше всего необязательных трат в категории «{c['name']}»: обычно {money(c['usual'])} в неделю. "
            f"Попробуйте лимит {money(c['suggested'])} на неделю, это челлендж в «Моём пути».")


QUESTIONS = {"limit": ("Сколько можно тратить сегодня?", _limit),
             "gap": ("Когда могут закончиться деньги?", _gap),
             "top": ("На что уходят деньги?", _top),
             "reserve": ("Насколько хватит накоплений?", _reserve),
             "save": ("Где сэкономить?", _save)}


@router.get("/assistant", response_model=AssistantOut)
def questions(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return AssistantOut(questions=[AssistantQuestionOut(id=k, text=v[0]) for k, v in QUESTIONS.items()],
                        model=svc.enabled(db))


@router.post("/assistant/ask", response_model=AssistantAnswerOut)
def ask(body: AssistantAskIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    if body.question not in QUESTIONS:
        raise ApiError(422, "Такого вопроса нет")
    hit(db, [(20, ("assistant", str(u.id))), (600, ("assistant-all",))])  # a model call costs money or CPU
    text, build = QUESTIONS[body.question]
    answer, source = svc.retell(db, text, build(db, u))
    return AssistantAnswerOut(question=body.question, answer=answer, source=source, asOf=as_of(u).isoformat())


TOOL_CHIP = {"get_spending_limit": "limit", "get_shortfall_risk": "gap", "get_month_spending": "top",
             "get_reserve": "reserve", "get_saving_suggestion": "save"}


@router.post("/assistant/chat", response_model=AssistantChatOut)
def chat(body: AssistantChatIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """A free question: the model picks the figures, the code checks its words. Without a model the chips are the way."""
    if not svc.enabled(db):
        raise ApiError(409, "Свободные вопросы работают, когда подключена модель. Выберите вопрос из списка.")
    hit(db, [(10, ("assistant-chat", str(u.id))), (300, ("assistant-chat-all",))])
    before = [(t.role, t.text) for t in chat_history.recent(db, u, chat_history.CONTEXT)]
    got = assistant_agent.ask(db, u, body.text, before)
    if got.answer is not None:
        answer, source = got.answer, "model" if got.tools else "template"
    elif not got.tools:
        answer, source = "Не получилось ответить на этот вопрос. Выберите вопрос из списка.", "template"
    else:
        parts = [QUESTIONS[TOOL_CHIP[t]][1](db, u) for t in got.tools if t in TOOL_CHIP]
        parts += [f"{h['title']}. {h['text']}" for h in got.found.get("search_knowledge", [])[:1]]
        answer, source = " ".join(parts), "template"
    chat_history.add(db, u, "user", body.text)
    chat_history.add(db, u, "assistant", answer, source, got.tools, got.sources)
    db.commit()
    return AssistantChatOut(answer=answer, source=source, tools=got.tools, sources=got.sources,
                            asOf=as_of(u).isoformat())


@router.get("/assistant/chat/history", response_model=ChatHistoryOut)
def chat_history_get(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return ChatHistoryOut(items=[ChatTurnOut(id=t.id, role=t.role, text=t.text, source=t.source, tools=t.tools or [],
                                             sources=t.sources or [], createdAt=t.created_at.isoformat())
                                 for t in chat_history.recent(db, u)])


@router.delete("/assistant/chat/history", response_model=ChatHistoryOut)
def chat_history_clear(u: User = Depends(current_user), db: Session = Depends(get_db)):
    chat_history.clear(db, u)
    db.commit()
    return ChatHistoryOut(items=[])
