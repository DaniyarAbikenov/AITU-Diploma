"""Words of the notification centre for the Telegram bot. The centre sends facts (services/notifications.py); the site
turns them into text in the browser (frontend/src/shared/lib/notifications.ts), the bot does it here, with the same words."""
from datetime import date

from app.services.assistant import day, money
from app.services.notifications import Item


def plural(n: int, one: str, few: str, many: str) -> str:
    n10, n100 = n % 10, n % 100
    form = one if n10 == 1 and n100 != 11 else few if 2 <= n10 <= 4 and not 12 <= n100 <= 14 else many
    return f"{n} {form}"


def _day(iso: str) -> str:
    return day(date.fromisoformat(iso))


def words(i: Item) -> str | None:
    """One notification as one or two lines; None for kinds the bot does not send."""
    f = i.facts
    name = str(f.get("name", ""))
    if i.kind in ("payment_due", "planned_due"):
        d = int(f.get("days", 0))
        title = (f"Сегодня платёж «{name}»" if d <= 0 else f"Завтра платёж «{name}»" if d == 1
                 else f"Через {plural(d, 'день', 'дня', 'дней')} платёж «{name}»")
        return f"{title}: {money(float(f.get('amount', 0)))}, {_day(i.date)}."
    if i.kind == "payment_late":
        return (f"Не нашли оплату «{name}»: {money(float(f.get('amount', 0)))} нужно было заплатить {_day(i.date)}. "
                "Если уже оплатили, отметьте оплату в приложении.")
    if i.kind == "income_ends":
        return (f"Скоро закончится доход «{name}»: последняя выплата {_day(i.date)}, "
                f"дальше на {money(float(f.get('amount', 0)))} в месяц меньше.")
    if i.kind == "gap_ahead":
        head = "Впереди серьёзная нехватка денег" if f.get("level") == "deep" else "Скоро может не хватить денег"
        return f"{head}: {f.get('message', '')}."
    if i.kind == "weekly":
        return f"За 7 дней ушло {money(float(f.get('amount', 0)))} (без обязательных платежей и переводов себе)."
    return None
