"""Subcategories inside a category and the short optional survey (research/subcategories/spec.md).

A layer over the categories: an operation keeps only its category, and nothing here moves a total, a limit, the
forecast or the resilience. The system catalogue is data/subcategories.json; the person's own subcategories, answers,
places and marks are personal tables that never reach the shared registry of merchants."""
import json
import zlib
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.catalog import CATEGORIES
from app.core.config import as_of
from app.core.errors import ApiError
from app.engine.categorization import normalize
from app.models import MerchantSub, SubcategoryAnswer, SubcategorySkip, Transaction, TxSub, User, UserSubcategory
from app.services import analytics, categories, merchant_hints, sysvars
from app.services import subcategory_estimate as est
from app.services.accounts import eff_amount, eff_date, is_cashflow

CATALOG_PATH = Path(__file__).resolve().parent.parent / "data" / "subcategories.json"
LABEL_MAX = 24
MAX_OWN = 30  # per category
CHIPS = 6  # on the first screen of the survey, the rest under "ещё"
PLACES = 5  # places offered to be bound

# every threshold and weight is a system variable `sub.*`; these are the values the app writes when it has none
DEFAULTS: dict[str, tuple[float, str]] = {
    "sub.survey.max_per_day": (1, "Опрос о тратах: карточек в день"),
    "sub.survey.max_per_session": (3, "Опрос о тратах: карточек за сессию"),
    "sub.survey.skip_cooldown_days": (60, "Опрос: пауза после двух пропусков, дней"),
    "sub.survey.repeat_days": (90, "Опрос: спросить снова через, дней"),
    "sub.min_category_share": (0.10, "Опрос: категория не меньше такой доли трат"),
    "sub.min_tx": (8, "Опрос: не меньше стольких операций в категории"),
    "sub.weight_star": (3, "Вес ответа «больше всего»"),
    "sub.weight_chosen": (2, "Вес ответа «беру»"),
    "sub.weight_other": (0.5, "Вес «прочего»"),
    "sub.weight_unchosen": (0.3, "Вес невыбранного"),
    "sub.prior_strength": (10, "Сила ответов против сумм, «виртуальных операций»"),
    "sub.ticket_sigma": (0.5, "Разброс суммы за раз (логарифм)"),
    "sub.mc_draws": (200, "Розыгрышей для диапазона"),
    "sub.fact_threshold": (0.7, "Доля «по данным», с которой статья считается фактом"),
    "sub.rank_stable_threshold": (0.7, "Доля розыгрышей, чтобы назвать самую крупную статью"),
    "sub.show_top_n": (3, "Сколько статей показывать, остальное в «прочее»"),
    "sub.months": (3, "За сколько месяцев считать"),
}


def ensure_variables(db: Session) -> None:
    have = sysvars.get_many(db, "sub.")
    for key, (value, title) in DEFAULTS.items():
        if key not in have:
            sysvars.put(db, key, value, None, category="threshold", title_ru=title)
    db.commit()


def setting(db_values: dict, key: str) -> float:
    value = db_values.get(key)
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else float(DEFAULTS[key][0])


def settings_of(db: Session) -> dict[str, float]:
    found = sysvars.get_many(db, "sub.")
    return {k: setting(found, k) for k in DEFAULTS}


def params(s: dict[str, float]) -> est.Params:
    return est.Params(weight_star=s["sub.weight_star"], weight_chosen=s["sub.weight_chosen"],
                      weight_other=s["sub.weight_other"], weight_unchosen=s["sub.weight_unchosen"],
                      prior_strength=s["sub.prior_strength"], ticket_sigma=s["sub.ticket_sigma"],
                      mc_draws=max(int(s["sub.mc_draws"]), 10), fact_threshold=s["sub.fact_threshold"])


# ---- the catalogue
def validate(data: dict) -> dict:
    """Every subcategory names an existing category, ids are unique and start with their category."""
    known = {c[0] for c in CATEGORIES}
    seen: set[str] = set()
    for group in data["categories"]:
        if group["key"] not in known:
            raise ValueError(f"unknown category {group['key']}")
        for s in group["subcategories"]:
            if not s["id"].startswith(group["key"] + ".") or s["id"] in seen:
                raise ValueError(f"bad or repeated subcategory id {s['id']}")
            seen.add(s["id"])
            if not s["label"] or not 0 <= s["typical_share"] <= 1:
                raise ValueError(f"bad subcategory {s['id']}")
    return data


@lru_cache(maxsize=1)
def catalog() -> dict[str, dict]:
    data = validate(json.loads(CATALOG_PATH.read_text(encoding="utf-8")))
    return {g["key"]: g for g in data["categories"]}


@dataclass
class Item:
    id: str
    category: str
    label: str
    emoji: str
    median_minor: int | None
    typical_share: float
    keywords: tuple[str, ...]
    seed: tuple[str, ...]
    custom: bool
    hidden: bool


def items(db: Session, user: User, category: str) -> list[Item]:
    """The subcategories of one category for this person: system ones (with their city last) and their own."""
    mine = db.scalars(select(UserSubcategory).where(UserSubcategory.user_id == user.id,
                                                    UserSubcategory.category_key == category)
                      .order_by(UserSubcategory.id)).all()
    hidden = {r.sub_id for r in mine if r.hidden}
    system = catalog().get(category, {}).get("subcategories", [])
    elsewhere = lambda s: bool(s.get("cities")) and (user.city or "") not in s["cities"]  # noqa: E731
    out = [Item(s["id"], category, s["label"], s["emoji"], (s["ticket"] or {}).get("median_minor"), s["typical_share"],
                tuple(s["keywords"]), tuple(s["merchant_seed"]), False, s["id"] in hidden)
           for s in sorted(system, key=lambda s: (elsewhere(s), s["order"]))]
    out += [Item(r.sub_id, category, r.label, "•", None, 0.05, tuple(r.keywords or ()), (), True, r.hidden)
            for r in mine if r.sub_id.startswith("u:")]
    return out


def find(db: Session, user: User, sub_id: str) -> Item:
    """A subcategory of this person, system or their own; somebody else's reads as missing."""
    if sub_id.startswith("u:"):
        row = db.scalar(select(UserSubcategory).where(UserSubcategory.user_id == user.id,
                                                      UserSubcategory.sub_id == sub_id))
        category = row.category_key if row else None
    else:
        category = sub_id.split(".", 1)[0]
    for item in items(db, user, category) if category else []:
        if item.id == sub_id:
            return item
    raise ApiError(404, "Подкатегория не найдена")


def _category(db: Session, user: User, category: str) -> None:
    """A category named in the address: another user's one is as missing as an unknown one."""
    if categories.get(db, user.id, category) is None:
        raise ApiError(404, "Категория не найдена")


# ---- own subcategories
def _words(keywords: list[str] | None) -> list[str]:
    return [w for w in (normalize(k) for k in keywords or []) if len(w) >= 3][:10]


def add_own(db: Session, user: User, category: str, label: str, keywords: list[str] | None) -> Item:
    categories.check(db, user.id, category)
    label = " ".join(label.split())
    if not label or len(label) > LABEL_MAX:
        raise ApiError(422, f"Название: от 1 до {LABEL_MAX} символов")
    have = items(db, user, category)
    if any(i.label.casefold() == label.casefold() for i in have):
        raise ApiError(409, "Такая подкатегория уже есть")
    if sum(i.custom for i in have) >= MAX_OWN:
        raise ApiError(422, "Слишком много своих подкатегорий")
    row = UserSubcategory(user_id=user.id, sub_id="u:new", category_key=category, label=label,
                          keywords=_words(keywords), hidden=False, created_on=as_of(user))
    db.add(row)
    db.flush()
    row.sub_id = f"u:{row.id}"
    db.flush()
    return find(db, user, row.sub_id)


def change(db: Session, user: User, sub_id: str, *, label: str | None, hidden: bool | None,
           keywords: list[str] | None) -> Item:
    """Own ones are renamed and hidden; a system one can only be hidden."""
    item = find(db, user, sub_id)
    row = db.scalar(select(UserSubcategory).where(UserSubcategory.user_id == user.id, UserSubcategory.sub_id == sub_id))
    if not item.custom and (label is not None or keywords is not None):
        raise ApiError(422, "У общей подкатегории можно только скрыть или вернуть")
    if row is None:
        row = UserSubcategory(user_id=user.id, sub_id=sub_id, category_key=item.category, label="",
                              hidden=False, created_on=as_of(user))
        db.add(row)
    if label is not None:
        label = " ".join(label.split())
        if not label or len(label) > LABEL_MAX:
            raise ApiError(422, f"Название: от 1 до {LABEL_MAX} символов")
        row.label = label
    if keywords is not None:
        row.keywords = _words(keywords)
    if hidden is not None:
        row.hidden = hidden
    db.flush()
    return find(db, user, sub_id)


def remove_own(db: Session, user: User, sub_id: str) -> None:
    """Its places and marks go with it; the operations stay in their category."""
    if not find(db, user, sub_id).custom:
        raise ApiError(422, "Общую подкатегорию можно скрыть, удалить нельзя")
    for model in (UserSubcategory, SubcategoryAnswer, MerchantSub, TxSub):
        db.execute(delete(model).where(model.user_id == user.id, model.sub_id == sub_id))


# ---- the operations of a category and what is known about them
@dataclass
class Spent:
    tx_id: int
    amount_minor: int  # in tenge, positive
    merchant: str
    stamp: str
    category: str


def stamp(t: Transaction) -> str:
    return f"{t.merchant}|{t.amount_minor}|{t.booked_on.isoformat()}"[:260]


def period(user: User, months: int) -> tuple[date, date]:
    today = as_of(user)
    y, m = divmod(today.year * 12 + today.month - 1 - (max(months, 1) - 1), 12)
    return date(y, m + 1, 1), today


def spent(db: Session, user: User, first: date, last: date) -> list[Spent]:
    """Spending operations of the days by the app's one rule of spending (services/analytics)."""
    rows = db.execute(select(Transaction, eff_date, eff_amount)
                      .where(Transaction.user_id == user.id, is_cashflow(), eff_date >= first, eff_date <= last)
                      .order_by(Transaction.id)).all()
    extras = analytics.debt_extra(db, user)
    out = []
    for t, on, amount in rows:
        value = analytics.in_tenge(db, amount, t.currency, on)
        if value is None:
            continue
        sum_ = analytics.spending(t.user_kind, value, t.savings_topup, extras.get(t.id, 0))
        if sum_ > 0:
            out.append(Spent(t.id, sum_, t.merchant or "", stamp(t), t.category_id))
    return out


def seeded(merchant: str, subs: list[Item]) -> str | None:
    """The subcategory the catalogue or the person's own words name for this place: the longest match wins, and a tie
    between two subcategories means "not known"."""
    text = f"{normalize(merchant)} "
    best: dict[str, int] = {}
    for item in subs:
        for word in (*item.seed, *item.keywords):
            w = normalize(word) + (" " if word.endswith(" ") else "")
            if w and w in text:
                best[item.id] = max(best.get(item.id, 0), len(w))
    if not best:
        return None
    size = max(best.values())
    winners = [k for k, v in best.items() if v == size]
    return winners[0] if len(winners) == 1 else None


@dataclass
class Known:
    fact: str | None
    basis: str  # "mark" | "place" | "catalog" | "none"
    key: str | None  # merchant_hints.key: None for banks, marketplaces, people


def facts(db: Session, user: User, ops: list[Spent], subs: list[Item]) -> list[Known]:
    """Step 1, in this order: the mark of the operation, the person's place, the catalogue."""
    visible = [i for i in subs if not i.hidden]
    ids = {i.id for i in visible}
    marks = {m.tx_id: m for m in db.scalars(select(TxSub).where(TxSub.user_id == user.id))}
    places = {m.merchant_key: m.sub_id for m in db.scalars(select(MerchantSub).where(MerchantSub.user_id == user.id))}
    out = []
    for op in ops:
        key = merchant_hints.key(op.merchant)
        mark = marks.get(op.tx_id)
        if mark is not None and mark.stamp == op.stamp and mark.sub_id in ids:
            out.append(Known(mark.sub_id, "mark", key))
        elif key is not None and places.get(key) in ids:
            out.append(Known(places[key], "place", key))
        elif (found := seeded(op.merchant, visible)) is not None:
            out.append(Known(found, "catalog", key))
        else:
            out.append(Known(None, "none", key))
    return out


def of_operations(db: Session, user: User, category: str, rows: list[Transaction]) -> dict[int, str | None]:
    """The known subcategory of each operation (mark, place or catalogue); None where only an estimate could tell."""
    ops = [Spent(t.id, 0, t.merchant or "", stamp(t), t.category_id) for t in rows]
    return {o.tx_id: k.fact for o, k in zip(ops, facts(db, user, ops, items(db, user, category)), strict=False)}


def answers(db: Session, user: User, category: str) -> dict[str, SubcategoryAnswer]:
    return {a.sub_id: a for a in db.scalars(select(SubcategoryAnswer).where(
        SubcategoryAnswer.user_id == user.id, SubcategoryAnswer.category_key == category))}


def _seed(user: User, category: str) -> int:
    return user.id * 100003 + zlib.crc32(category.encode())


def breakdown(db: Session, user: User, category: str, months: int | None = None) -> dict:
    """What is inside a category: per month amounts, shares that add up to 100 %, where each one comes from."""
    _category(db, user, category)
    s = settings_of(db)
    months = int(months or s["sub.months"])
    first, today = period(user, months)
    ops = [o for o in spent(db, user, first, today) if o.category == category]
    subs = items(db, user, category)
    visible = [i for i in subs if not i.hidden]
    said = answers(db, user, category)
    known = facts(db, user, ops, subs)
    inputs = [est.Sub(i.id, (said[i.id].ticket_minor if i.id in said else None) or i.median_minor, i.typical_share,
                      said[i.id].level if i.id in said else None) for i in visible]
    lines = est.estimate(inputs, [est.Op(o.amount_minor, k.fact) for o, k in zip(ops, known, strict=False)], params(s),
                         _seed(user, category)) if visible else []
    total = sum(o.amount_minor for o in ops)
    days = max((today - first).days + 1, 30)
    per_month = lambda v: int(round(v * 30 / days))  # noqa: E731
    given = sum(1 for a in said.values() if a.level > 0)
    basket = bool(catalog().get(category, {}).get("basket"))
    best = est.top(lines, rank_stable=s["sub.rank_stable_threshold"], fact_threshold=s["sub.fact_threshold"],
                   basket=basket, answers=given)
    by_id = {i.id: i for i in visible}
    named = sorted((x for x in lines if x.sub_id != est.OTHER and x.amount_minor > 0), key=lambda x: -x.share)
    shown = named[: int(s["sub.show_top_n"])]
    rest = 1.0 - sum(x.share for x in shown)
    out_lines = []
    for x in shown:
        item = by_id[x.sub_id]
        places = Counter(o.merchant for o, k in zip(ops, known, strict=False) if k.fact == x.sub_id)
        ticket = said[x.sub_id].ticket_minor if x.sub_id in said else None
        data = asdict(x)
        data.update(label=item.label, emoji=item.emoji, amount_minor=per_month(x.amount_minor),
                    fact_minor=per_month(x.fact_minor), fact_share=(x.fact_minor / x.amount_minor) if x.amount_minor else 0.0,
                    places=[m for m, _ in places.most_common(3)], ticket_minor=ticket,
                    visits=_visits(per_month(x.amount_minor), ticket, len(ops) * 30 / days))
        out_lines.append(data)
    return {"category": category, "months": months, "monthly_minor": per_month(total), "ops": len(ops),
            "lines": out_lines, "rest_share": max(rest, 0.0) if out_lines else 0.0,
            "top": best.sub_id if best else None, "answered": given > 0,
            "unnamed_ops": sum(1 for k in known if k.fact is None and k.key is None),
            "unknown_ops": sum(1 for k in known if k.fact is None),
            "has_subcategories": bool(visible)}


def _visits(monthly_minor: int, ticket: int | None, category_ops_a_month: float) -> int | None:
    """"About 12 times a month": only from the person's own "one visit costs", and not when it would be more visits than
    the category has payments (somebody pays for others, or a card is topped up in advance)."""
    if not ticket:
        return None
    n = round(monthly_minor / ticket)
    return n if 1 <= n <= category_ops_a_month * 1.2 else None


# ---- places and marks
def bind_place(db: Session, user: User, merchant: str, sub_id: str | None) -> None:
    key = merchant_hints.key(merchant)
    if key is None:
        raise ApiError(422, "У этой операции нет названия места: банк, маркетплейс или перевод человеку")
    db.execute(delete(MerchantSub).where(MerchantSub.user_id == user.id, MerchantSub.merchant_key == key))
    if sub_id is not None:
        find(db, user, sub_id)
        db.add(MerchantSub(user_id=user.id, merchant_key=key, sub_id=sub_id))
    db.flush()


def mark(db: Session, user: User, t: Transaction, sub_id: str | None) -> None:
    if sub_id is not None and find(db, user, sub_id).category != t.category_id:
        raise ApiError(422, "Подкатегория из другой категории")
    db.execute(delete(TxSub).where(TxSub.user_id == user.id, TxSub.tx_id == t.id))
    if sub_id is not None:
        db.add(TxSub(user_id=user.id, tx_id=t.id, stamp=stamp(t), sub_id=sub_id))
    db.flush()


def forget_marks(db: Session, user: User, tx_ids: list[int]) -> None:
    """An operation moved to another category loses its subcategory."""
    if tx_ids:
        db.execute(delete(TxSub).where(TxSub.user_id == user.id, TxSub.tx_id.in_(tx_ids)))


# ---- the survey
def _category_names(db: Session, user: User) -> dict[str, str]:
    mine = categories.prefs(db, user.id)
    return {c.id: (mine[c.id].name if c.id in mine and mine[c.id].name else c.name)
            for c in categories.rows(db, user.id)}


def card(db: Session, user: User, category: str) -> dict:
    """The three cards about one category: chips, "сколько за раз" and the places to bind."""
    _category(db, user, category)
    s = settings_of(db)
    first, today = period(user, int(s["sub.months"]))
    ops = [o for o in spent(db, user, first, today) if o.category == category]
    subs = items(db, user, category)
    known = facts(db, user, ops, subs)
    said = answers(db, user, category)
    days = max((today - first).days + 1, 30)
    chips = []
    for i in (x for x in subs if not x.hidden):
        sure = sorted(o.amount_minor for o, k in zip(ops, known, strict=False) if k.fact == i.id)
        hint = [sure[len(sure) // 4], sure[(3 * len(sure)) // 4]] if len(sure) >= 3 else None
        chips.append({"id": i.id, "label": i.label, "emoji": i.emoji, "custom": i.custom,
                      "typical_minor": i.median_minor, "hint_minor": hint,
                      "level": said[i.id].level if i.id in said else 0,
                      "ticket_minor": said[i.id].ticket_minor if i.id in said else None})
    loose: dict[str, list[Spent]] = {}
    for o, k in zip(ops, known, strict=False):
        if k.fact is None and k.key is not None:
            loose.setdefault(k.key, []).append(o)
    places = [{"merchant": Counter(o.merchant for o in group).most_common(1)[0][0], "ops": len(group),
               "amount_minor": sum(o.amount_minor for o in group)} for group in loose.values()]
    places.sort(key=lambda x: (-x["amount_minor"], x["merchant"]))
    return {"category": category, "name": _category_names(db, user).get(category, category),
            "monthly_minor": int(round(sum(o.amount_minor for o in ops) * 30 / days)), "chips": chips,
            "first_chips": CHIPS, "places": places[:PLACES]}


def next_category(db: Session, user: User, shown: int = 0) -> str | None:
    """The category the app may ask about now, or None: at most one card a day and a few a session, only about a big
    enough category, not after two skips for a while and not again soon after an answer."""
    s = settings_of(db)
    today = as_of(user)
    if shown >= s["sub.survey.max_per_session"]:
        return None
    given = db.scalars(select(SubcategoryAnswer).where(SubcategoryAnswer.user_id == user.id)).all()
    skips = {x.category_key: x for x in db.scalars(select(SubcategorySkip).where(SubcategorySkip.user_id == user.id))}
    today_done = {a.category_key for a in given if a.answered_on == today}
    today_done |= {k for k, x in skips.items() if x.skipped_on == today}
    if len(today_done) >= s["sub.survey.max_per_day"]:
        return None
    ops = spent(db, user, *period(user, int(s["sub.months"])))
    total = sum(o.amount_minor for o in ops if o.category != "savings")  # money put aside is not a purchase
    if not total:
        return None
    amounts: Counter = Counter()
    count: Counter = Counter()
    for o in ops:
        amounts[o.category] += o.amount_minor
        count[o.category] += 1
    for category, amount in amounts.most_common():
        if amount / total < s["sub.min_category_share"] or count[category] < s["sub.min_tx"]:
            continue
        if not any(not i.hidden for i in items(db, user, category)):
            continue
        when = max((a.answered_on for a in given if a.category_key == category), default=None)
        if when and when > today - timedelta(days=int(s["sub.survey.repeat_days"])):
            continue
        skip = skips.get(category)
        if skip and (skip.skipped_on == today or (
                skip.count >= 2 and skip.skipped_on > today - timedelta(days=int(s["sub.survey.skip_cooldown_days"])))):
            continue
        return category
    return None


def answer(db: Session, user: User, category: str, choices: list[tuple[str, int, int | None]]) -> None:
    """Replaces the answers about the category. Choosing nothing is allowed and stored as nothing."""
    _category(db, user, category)
    own = {i.id for i in items(db, user, category)}
    if len({c[0] for c in choices}) != len(choices) or any(c[0] not in own for c in choices):
        raise ApiError(422, "Подкатегория не из этой категории или названа дважды")
    db.execute(delete(SubcategoryAnswer).where(SubcategoryAnswer.user_id == user.id,
                                               SubcategoryAnswer.category_key == category))
    for sub_id, level, ticket in choices:
        db.add(SubcategoryAnswer(user_id=user.id, category_key=category, sub_id=sub_id, level=level,
                                 ticket_minor=ticket, answered_on=as_of(user)))
    db.execute(delete(SubcategorySkip).where(SubcategorySkip.user_id == user.id,
                                             SubcategorySkip.category_key == category))
    db.flush()


def not_this(db: Session, user: User, category: str, sub_id: str) -> None:
    """«Это не так»: the line gets no weight in the estimate. Facts stay facts."""
    _category(db, user, category)
    if find(db, user, sub_id).category != category:
        raise ApiError(422, "Подкатегория из другой категории")
    row = answers(db, user, category).get(sub_id)
    if row is None:
        row = SubcategoryAnswer(user_id=user.id, category_key=category, sub_id=sub_id, answered_on=as_of(user))
        db.add(row)
    row.level, row.ticket_minor = -1, None
    db.flush()


def skip(db: Session, user: User, category: str) -> None:
    _category(db, user, category)
    row = db.scalar(select(SubcategorySkip).where(SubcategorySkip.user_id == user.id,
                                                  SubcategorySkip.category_key == category))
    if row is None:
        db.add(SubcategorySkip(user_id=user.id, category_key=category, skipped_on=as_of(user), count=1))
    else:
        row.count, row.skipped_on = row.count + 1, as_of(user)
    db.flush()
