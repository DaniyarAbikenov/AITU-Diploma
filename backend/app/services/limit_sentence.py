"""«Сколько можно тратить сегодня?» as one sentence: the assistant's chip and the Telegram bot say the same words, from the
same figures the money plan shows."""
from datetime import date

from sqlalchemy.orm import Session

from app.models import User
from app.services.assistant import day, money
from app.services.plan_view import money_plan


def limit_sentence(db: Session, u: User) -> str:
    data = money_plan(u=u, db=db)
    p = data["plan"]
    if p is None:
        return "Лимит пока не посчитан: добавьте счёт и его остаток."
    until = day(date.fromisoformat(p["until"]))
    if p["mode"] == "survival":
        return (f"Денег не хватает даже на нужды: их хватит примерно на {p['runwayDays'] or 0} дн. "
                f"На счетах {money(data['liquid'])}, до {until} не хватает {money(p['deficit'])}.")
    if p["mode"] == "needs":
        return (f"До {until} можно тратить {money(p['limitDaily'])} в день только на нужды. "
                f"На платежи не хватает {money(p['deficit'])}.")
    text = (f"Можно тратить до {money(p['limitDaily'])} в день до {until}. "
            f"На счетах {money(data['liquid'])}, платежи до этого срока {money(p['committed'])}.")
    if p["needsSource"] in ("history", "minimum"):
        text += " Нужды не указаны, взяли оценку: " + (
            "среднее по выпискам." if p["needsSource"] == "history" else "прожиточный минимум.")
    return text
