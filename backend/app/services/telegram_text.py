"""Words of the notification centre for the Telegram bot. The centre sends facts (services/notifications.py); the site
turns them into text in the browser (frontend/src/shared/lib/notifications.ts), the bot does it here, with the same words,
in the language of the chat (core/lang.py)."""
from datetime import date

from app.core.lang import current, pick
from app.core.lang import plural as _plural
from app.services.assistant import day, money
from app.services.notifications import Item


def days_word(n: int) -> str:
    return f"{n} " + _plural(n, ("день", "дня", "дней"), "күн", ("day", "days"))


def _day(iso: str) -> str:
    return day(date.fromisoformat(iso))


def words(i: Item) -> str | None:
    """One notification as one or two lines; None for kinds the bot does not send."""
    f = i.facts
    name = str(f.get("name", ""))
    amount = money(float(f.get("amount", 0)))
    if i.kind in ("payment_due", "planned_due"):
        d = int(f.get("days", 0))
        title = (pick(f"Сегодня платёж «{name}»", f"Бүгін «{name}» төлемі", f"Today is the payment «{name}»") if d <= 0
                 else pick(f"Завтра платёж «{name}»", f"Ертең «{name}» төлемі", f"Tomorrow is the payment «{name}»") if d == 1
                 else pick(f"Через {days_word(d)} платёж «{name}»", f"{days_word(d)} кейін «{name}» төлемі", f"The payment «{name}» is in {days_word(d)}"))
        return f"{title}: {amount}, {_day(i.date)}."
    if i.kind == "payment_late":
        return pick(f"Не нашли оплату «{name}»: {amount} нужно было заплатить {_day(i.date)}. "
                    "Если уже оплатили, отметьте оплату в приложении.",
                    f"«{name}» төлемі табылмады: {amount} сомасын {_day(i.date)} төлеу керек еді. "
                    "Егер төлеп қойсаңыз, қосымшада төлемді белгілеңіз.",
                    f"We could not find the payment «{name}»: {amount} was due on {_day(i.date)}. "
                    "If you have already paid, mark it as paid in the app.")
    if i.kind == "income_ends":
        return pick(f"Скоро закончится доход «{name}»: последняя выплата {_day(i.date)}, дальше на {amount} в месяц меньше.",
                    f"«{name}» табысы жақында аяқталады: соңғы төлем {_day(i.date)}, содан кейін айына {amount} аз болады.",
                    f"The income «{name}» ends soon: the last payout is on {_day(i.date)}, after that you will have {amount} less a month.")
    if i.kind == "gap_ahead":
        deep = f.get("level") == "deep"
        head = (pick("Впереди серьёзная нехватка денег", "Алда ақшаның елеулі тапшылығы бар", "A serious shortage of money is ahead") if deep
                else pick("Скоро может не хватить денег", "Жақында ақша жетпеуі мүмкін", "You may run out of money soon"))
        return f"{head}: {f.get('message', '')}."
    if i.kind == "weekly":
        return pick(f"За 7 дней ушло {amount} (без обязательных платежей и переводов себе).",
                    f"7 күнде {amount} кетті (міндетті төлемдер мен өзіңе аударымдарсыз).",
                    f"{amount} went out in 7 days (not counting required payments and transfers to yourself).")
    return None
