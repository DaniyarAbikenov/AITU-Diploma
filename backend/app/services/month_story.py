"""«Итоги месяца»: спокойный разбор прошлого месяца в виде сторис (до 6 карточек).

Новых формул здесь нет: итоги месяца читает `analytics.months` (те же числа, что в «Операциях»), запас спокойствия —
`Snapshot.reserve_days`, шаг на завтра — готовый «план на зарплату» (`payday_plan.build`). Переводы между своими счетами
в итоги не входят (`is_cashflow`). Тон: без оценок и запугивания, слов «перерасход» и «превысили» нет.

Допуск: завершённый календарный месяц, не меньше MIN_OPS операций и покрытие выписками не меньше MIN_COVERAGE дней
месяца. У человека без загруженных выписок (всё введено вручную) покрытие не проверяется."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import as_of
from app.core.money import to_major
from app.insights.snapshot import Snapshot
from app.models import Account, ObligationLink, StoryView, Transaction, User
from app.services import analytics, categories, coverage
from app.services.accounts import eff_amount, eff_date, is_cashflow, is_saving
from app.services.ledger import add_months, month_key

MIN_OPS = 10
MIN_COVERAGE = 0.80
FULL_COVERAGE = 0.95  # below it the first card says up to which day the data goes
MIN_CARDS = 3
BANNER_DAYS = 7  # a story watched but not to the end stays on the banner this many days after the first view

MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября",
          "ноября", "декабря"]
MONTH_NOM = ["январь", "февраль", "март", "апрель", "май", "июнь", "июль", "август", "сентябрь", "октябрь",
             "ноябрь", "декабрь"]


def money(minor: int) -> str:
    return f"{abs(int(to_major(minor))):,}".replace(",", " ") + " ₸"


def day_words(d: date) -> str:
    return f"{d.day} {MONTHS[d.month - 1]}"


def parse_month(key: str) -> date | None:
    try:
        y, m = key.split("-")
        return date(int(y), int(m), 1)
    except (ValueError, AttributeError):
        return None


def last_closed(today: date) -> str:
    """The latest completed calendar month."""
    return month_key(add_months(today.replace(day=1), -1))


def month_bounds(first: date) -> tuple[date, date]:
    nxt = add_months(first, 1)
    return first, nxt - timedelta(days=1)


@dataclass
class Coverage:
    share: float  # 0..1 of the days of the month
    until: date | None  # the last covered day of the month


def month_coverage(db: Session, user: User, first: date, last: date) -> Coverage:
    items = coverage.for_user(db, user)
    if not items:  # nothing was imported: the data is typed by hand, there is no statement to be short of
        return Coverage(1.0, None)
    spans = coverage.merge([coverage.Span(p.start, p.end) for c in items for p in c.periods])
    days, until = 0, None
    for p in spans:
        a, b = max(p.start, first), min(p.end, last)
        if a <= b:
            days += (b - a).days + 1
            until = b if until is None else max(until, b)
    total = (last - first).days + 1
    return Coverage(days / total, until)


def operations(db: Session, user: User, first: date, last: date) -> int:
    rows = db.execute(select(Transaction.id).where(Transaction.user_id == user.id, is_cashflow(),
                                                   eff_date >= first, eff_date <= last)).all()
    return len(rows)


# ---- cards
def card(key: str, title: str, text: str, value=None, unit: str | None = None, **extra) -> dict:
    return {"key": key, "title": title, "value": value, "unit": unit, "text": text, "extra": extra}


def savings_moved_out(db: Session, user: User, first: date, last: date) -> int:
    """Money that left savings accounts to the user's own accounts in the month (minor units)."""
    rows = db.execute(select(eff_amount).join(Account, Account.id == Transaction.account_id)
                      .where(Transaction.user_id == user.id, Transaction.voided.is_(False),
                             Account.kind.in_(("savings", "deposit")), eff_date >= first, eff_date <= last,
                             eff_amount < 0, Transaction.internal.is_(True))).all()
    return sum(-r[0] for r in rows)


def month_card(db: Session, user: User, cur: analytics.MonthTotals, first: date, last: date, cov: Coverage) -> dict:
    net = cur.income - cur.expense
    text = f"Пришло {money(cur.income)}, ушло {money(cur.expense)}."
    covered = None
    if net >= 0:
        text += f" В остатке {money(net)}."
    else:
        covered = savings_moved_out(db, user, first, last) >= -net
        text += (" Ушло чуть больше, чем пришло. Такое бывает. "
                 + ("Разницу покрыли накопления." if covered else "Разницу закрыл остаток на счетах."))
    extra = {"income": to_major(cur.income), "expense": to_major(cur.expense), "net": to_major(net),
             "coveredBySavings": covered}
    if cov.share < FULL_COVERAGE and cov.until is not None:
        extra["dataUntil"] = cov.until.isoformat()
        text += f" По данным до {day_words(cov.until)}."
    return card("month", "Ваш месяц", text, to_major(net), "₸", **extra)


def category_card(cur, prev, names: dict[str, str], prev_ok: bool) -> dict | None:
    pos = {c: v for c, v in cur.by_category.items() if v > 0}
    if not pos or cur.expense <= 0:
        return None
    cat = max(pos, key=lambda c: pos[c])
    amount, share = pos[cat], round(pos[cat] * 100 / cur.expense)
    name = names.get(cat, cat)
    text = f"Больше всего ушло на «{name}»: {money(amount)}, это {share}% трат."
    extra = {"categoryId": cat, "name": name, "amount": to_major(amount), "share": share}
    before = prev.by_category.get(cat, 0) if prev_ok else 0
    if prev_ok and before > 0:
        pct = round((amount - before) * 100 / before)
        extra.update(prevAmount=to_major(before), deltaPct=pct)
        if pct > 0:
            text += f" Это на {pct}% больше, чем в прошлом месяце."
        elif pct < 0:
            text += f" Это на {-pct}% меньше, чем в прошлом месяце."
        else:
            text += " Столько же, сколько в прошлом месяце."
    return card("category", "Главная категория", text, to_major(amount), "₸", **extra)


def biggest_card(db: Session, user: User, first: date, last: date) -> dict | None:
    extras = analytics.debt_extra(db, user)
    linked = set(db.scalars(select(ObligationLink.transaction_id).join(Transaction,
                            Transaction.id == ObligationLink.transaction_id)
                            .where(Transaction.user_id == user.id, ObligationLink.rejected.is_(False))))
    rows = db.execute(select(Transaction.id, Transaction.merchant, eff_date, eff_amount, Transaction.currency,
                             Transaction.user_kind, Transaction.savings_topup)
                      .where(Transaction.user_id == user.id, is_cashflow(), eff_date >= first, eff_date <= last)).all()
    items = []
    for tx_id, merchant, on, amount, currency, kind, topup in rows:
        v = analytics.in_tenge(db, amount, currency, on)
        if v is None:
            continue
        spent = analytics.spending(kind, v, topup, extras.get(tx_id, 0))
        if spent > 0:
            items.append((spent, merchant, on, tx_id in linked))
    if not items:
        return None
    top = max(items, key=lambda x: x[0])
    one_off = [x for x in items if not x[3]]
    if top[3] and one_off:  # a regular payment: pass it over for a one-off purchase of at least half its size
        best = max(one_off, key=lambda x: x[0])
        if best[0] * 2 >= top[0]:
            top = best
    spent, merchant, on, _ = top
    text = f"Самая большая трата: {money(spent)}, {merchant}, {day_words(on)}."
    return card("biggest", "Самая большая трата", text, to_major(spent), "₸", merchant=merchant, date=on.isoformat())


def reserve_card(s: Snapshot, is_last_closed: bool) -> dict | None:
    if not is_last_closed:  # the reserve is read from the accounts as they are now: it fits the month just ended
        return None
    days = s.reserve_days()
    if days is None:
        return None
    return card("reserve", "Запас спокойствия", f"Столько дней можно прожить без дохода: {days}.", days, "дн.")


def changes_card(cur, prev, names: dict[str, str]) -> dict | None:
    if prev.expense <= 0:
        return None
    pct = round((cur.expense - prev.expense) * 100 / prev.expense)
    cats = sorted(set(cur.by_category) | set(prev.by_category),
                  key=lambda c: -abs(cur.by_category.get(c, 0) - prev.by_category.get(c, 0)))
    moved = [{"id": c, "name": names.get(c, c), "delta": to_major(cur.by_category.get(c, 0) - prev.by_category.get(c, 0))}
             for c in cats[:3] if cur.by_category.get(c, 0) != prev.by_category.get(c, 0)]
    head = (f"Расходы на {pct}% больше, чем в прошлом месяце." if pct > 0
            else f"Расходы на {-pct}% меньше, чем в прошлом месяце." if pct < 0
            else "Расходы такие же, как в прошлом месяце.")
    lines = [f"{m['name']}: {'+' if m['delta'] > 0 else '−'}{money(round(abs(m['delta']) * 100))}" for m in moved]
    text = head + (" Что изменилось больше всего: " + "; ".join(lines) + "." if lines else "")
    return card("changes", "Что изменилось", text, pct, "%", items=moved)


def step_card(s: Snapshot) -> dict:
    from app.services import payday_plan

    built = payday_plan.build(s)
    st = s.sts
    saved = built["variants"]["usual"]["savedMinor"] if built.get("status") == "ready" else 0
    nxt = st.next_income if st is not None and st.horizon == "income" else None
    if saved <= 0 or nxt is None:
        return card("step", "Шаг на завтра", "Загрузите выписку за следующий месяц — тогда подскажем, сколько "
                    "можно откладывать с зарплаты.", None, None, action=None)
    ess = s.essential_minor
    gain = saved * 30 // ess if ess and ess > 0 else None
    text = f"В день зарплаты, {day_words(nxt)}, можно отложить {money(saved)}."
    if gain:
        text += f" Это добавит запасу около {gain} дн."
    return card("step", "Шаг на завтра", text, to_major(saved), "₸", action="reminder", payday=nxt.isoformat(),
                reserveGainDays=gain)


# ---- the whole story
def build(db: Session, user: User, month: str) -> dict:
    first = parse_month(month)
    today = as_of(user)
    base = {"period": month, "eligible": False, "coverage": 0.0, "cards": []}
    if first is None or first >= today.replace(day=1):
        return {**base, "reason": "not_finished"}
    first, last = month_bounds(first)
    cov = month_coverage(db, user, first, last)
    base["coverage"] = round(cov.share, 2)
    if operations(db, user, first, last) < MIN_OPS:
        return {**base, "reason": "few_operations"}
    if cov.share < MIN_COVERAGE:
        return {**base, "reason": "low_coverage"}
    prev_first = add_months(first, -1)
    prev_key = month_key(prev_first)
    got = analytics.months(db, user, {month, prev_key})
    cur, prev = got[month], got[prev_key]
    pf, pl = month_bounds(prev_first)
    prev_ok = operations(db, user, pf, pl) >= 1 and prev.expense > 0
    names = categories.names(db, user.id)
    s = Snapshot(db, user)
    cards = [month_card(db, user, cur, first, last, cov), category_card(cur, prev, names, prev_ok),
             biggest_card(db, user, first, last), reserve_card(s, month == last_closed(today)),
             changes_card(cur, prev, names) if prev_ok else None, step_card(s)]
    cards = [c for c in cards if c]
    if len(cards) < MIN_CARDS:
        return {**base, "reason": "few_cards"}
    return {**base, "eligible": True, "cards": cards}


# ---- views
def seen(db: Session, user: User, period: str, completed: bool) -> None:
    """Remembers a view; a repeat does not add a row, and `completed` never goes back from true to false."""
    row = db.scalar(select(StoryView).where(StoryView.user_id == user.id, StoryView.period == period))
    if row is None:
        db.add(StoryView(user_id=user.id, period=period, completed=completed))
    elif completed and not row.completed:
        row.completed = True


def banner(db: Session, user: User) -> str | None:
    """The month the «Итоги … готовы» banner offers, or None: the last closed month if it passes the entry rules
    and the person has not watched it to the end; after a view that did not reach the end it goes away in BANNER_DAYS days."""
    from datetime import datetime, timezone

    key = last_closed(as_of(user))
    row = db.scalar(select(StoryView).where(StoryView.user_id == user.id, StoryView.period == key))
    if row is not None and (row.completed or (datetime.now(timezone.utc) - row.seen_at.replace(tzinfo=row.seen_at.tzinfo or timezone.utc)).days >= BANNER_DAYS):
        return None
    return key if build(db, user, key)["eligible"] else None
