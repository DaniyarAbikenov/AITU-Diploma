"""«Сколько можно тратить сегодня?» as one sentence: the assistant's chip and the Telegram bot say the same words, from the
same figures the money plan shows."""
from datetime import date

from sqlalchemy.orm import Session

from app.core.lang import pick
from app.models import User
from app.services.assistant import day, money
from app.services.plan_view import money_plan


def limit_sentence(db: Session, u: User) -> str:
    data = money_plan(u=u, db=db)
    p = data["plan"]
    if p is None:
        return pick("Пока не посчитать, сколько можно тратить: добавьте счёт и его остаток.",
                    "Қанша жұмсауға болатынын әзірге есептеу мүмкін емес: шот пен оның қалдығын қосыңыз.",
                    "We cannot work out what you can spend yet: add an account and its balance.")
    until = day(date.fromisoformat(p["until"]))
    if p["mode"] == "survival":
        n = p["runwayDays"] or 0
        return pick(f"Денег не хватает даже на повседневные траты: их хватит примерно на {n} дн. "
                    f"На счетах {money(data['liquid'])}, до {until} не хватает {money(p['deficit'])}.",
                    f"Ақша тіпті күнделікті шығындарға да жетпейді: шамамен {n} күнге жетеді. "
                    f"Шоттарда {money(data['liquid'])}, {until} дейін {money(p['deficit'])} жетпейді.",
                    f"There is not enough money even for everyday spending: it will last about {n} days. "
                    f"You have {money(data['liquid'])} on your accounts, and by {until} you are short of {money(p['deficit'])}.")
    if p["mode"] == "needs":
        return pick(f"До {until} можно тратить {money(p['limitDaily'])} в день только на повседневные траты. "
                    f"На платежи не хватает {money(p['deficit'])}.",
                    f"{until} дейін күніне тек күнделікті шығындарға {money(p['limitDaily'])} жұмсауға болады. "
                    f"Төлемдерге {money(p['deficit'])} жетпейді.",
                    f"Until {until} you can spend {money(p['limitDaily'])} a day, on everyday spending only. "
                    f"You are short of {money(p['deficit'])} for payments.")
    text = pick(f"Можно тратить до {money(p['limitDaily'])} в день до {until}. "
                f"На счетах {money(data['liquid'])}, платежи до этого срока {money(p['committed'])}.",
                f"{until} дейін күніне {money(p['limitDaily'])} дейін жұмсауға болады. "
                f"Шоттарда {money(data['liquid'])}, осы мерзімге дейінгі төлемдер {money(p['committed'])}.",
                f"You can spend up to {money(p['limitDaily'])} a day until {until}. "
                f"You have {money(data['liquid'])} on your accounts, and payments before that date come to {money(p['committed'])}.")
    if p["needsSource"] in ("history", "minimum"):
        hist = p["needsSource"] == "history"
        text += pick(" Вы не указали траты на еду и транспорт, поэтому взяли " + ("среднее по выпискам." if hist else "прожиточный минимум."),
                     " Тамақ пен көлікке кететін шығынды көрсетпедіңіз, сондықтан " + ("үзінділер бойынша орташаны алдық." if hist else "күнкөріс минимумын алдық."),
                     " You did not enter spending on food and transport, so we used " + ("the average from statements." if hist else "the subsistence minimum."))
    return text
