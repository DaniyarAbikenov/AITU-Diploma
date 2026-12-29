"""Shared registry of merchant categories: "most people mark this merchant as Cafe" (SoT-016).

The only owner of the registry. Nobody else normalizes merchant names for it, writes votes or decides whether a
hint is shown; the frontend only shows the `hint` field of an operation.

How it fits the categorization (one order, domain/categorization.py first):
1. the user's own rule for the merchant (`MerchantRule`) — decides, no review, no hint;
2. the keyword dictionary — decides, or sends the operation to the review queue (`unknown` / `ambiguous`);
3. only for an operation in the review queue: a hint from the registry. A hint is a suggestion: it never changes
   `category_id`, so no total, limit, forecast or card moves until the person accepts it (then it is an ordinary
   category set by the person, `category_source="user"`).

Privacy (docs/architecture/merchant-hints.md):
- the shared table `merchant_registry` holds a normalized merchant name, a built-in category and two counters
  (weight, voters): no user, no amount, no date, no account (a test checks the columns);
- a person's vote (`merchant_votes`) is their own data, like a category rule: one row per person and merchant (one
  vote, a new choice replaces it), erased with their data and when they switch sharing off; the registry is rebuilt
  from the votes, so a removed vote leaves no trace in it;
- only operations from a bank statement, money going out, a built-in spending category vote; transfers to people,
  ATMs, marketplaces and banks (where the category depends on the receipt) and names that look like a person never
  get a key;
- a hint appears from 5 full votes with a leader of at least 60 %, the share is rounded to 10 %.

Abuse: a young account votes with a smaller weight (a quarter in its first week, a half in its first month), more
than DAILY_VOTES votes in 24 hours count with weight 0, demo and service accounts do not vote."""
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import lru_cache

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.catalog import KEYWORDS, MERCHANT_SEED
from app.core.config import RESERVED_EMAILS
from app.models import (
    CategoryPref,
    MerchantAdminRule,
    MerchantHintDismissal,
    MerchantRegistry,
    MerchantRule,
    MerchantVote,
    Transaction,
    User,
)
from app.services import accounts as acc_svc

# Built-in spending categories a vote may name. Own categories of a person never leave their account; income,
# transfers, savings, credit, taxes and "other" are decided by the type of the operation, not by a crowd.
VOTABLE = frozenset({"food", "cafe", "transport", "housing", "health", "education", "shopping", "subscriptions",
                     "leisure"})
MIN_WEIGHT = 5.0  # five full votes (an account older than a month counts 1)
MIN_SHARE = 0.6
DAILY_VOTES = 50
FULL = 1000  # weight in thousandths


def _weight_for_age(days: int) -> int:
    return FULL // 4 if days < 7 else FULL // 2 if days < 30 else FULL


# ---- normalization: one merchant written in different ways gets one key
_TRANSLIT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e", "ж": "zh", "з": "z", "и": "i", "й": "i",
    "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f",
    "х": "h", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "", "ы": "i", "ь": "", "э": "e", "ю": "iu", "я": "ia",
    "ә": "a", "ғ": "g", "қ": "k", "ң": "n", "ө": "o", "ұ": "u", "ү": "u", "һ": "h", "і": "i",
}


def _latin(word: str) -> str:
    """Cyrillic and Latin spellings of one name meet: «Иванов» and «Ivanov», «кофе» and «coffee»."""
    s = "".join(_TRANSLIT.get(ch, ch) for ch in word)
    s = s.replace("kh", "h").replace("ph", "f").replace("w", "v").replace("x", "ks").replace("q", "k")
    s = s.replace("ch", "\x01").replace("c", "k").replace("\x01", "ch").replace("y", "i").replace("j", "i")
    return re.sub(r"(.)\1+", r"\1", s)  # «coffee» = «cofe», «Ivanoff» = «ivanof»


def _canon(words: str) -> set[str]:
    return {_latin(w) for w in words.split()}


# legal forms and filler words: «ИП Иванов», «IP IVANOV A.A.» and «Иванов» are one merchant
_LEGAL = _canon("ип тоо ао оао зао ооо чп кх ип. ip too llp ao ooo ltd llc inc jsc")
_CITY = _canon("г город kz kaz казахстан kazakhstan рк алматы almaty астана astana нур-султан nur sultan "
               "шымкент shymkent караганда karaganda актобе aktobe атырау atyrau павлодар pavlodar")
_FILLER = _CITY | _canon("филиал branch магазин точка store shop usd eur rub cny try gbp aed kzt тенге курсовая разница")
# The category depends on the receipt, not on the merchant: banks, marketplaces, super-apps, payment services.
_MULTI = _canon("kaspi каспи halyk халык freedom jusan forte bcc eurasian homebank ozon wildberries aliexpress temu "
                "yandex яндекс glovo wolt choco arbuz paypal qiwi")
# Operations, not merchants: transfers to people, cash, top-ups, fees, refunds.
_OPERATION = re.compile(r"^\s*(перевод|перечислен|пополнен|снятие|снят|выдача|банкомат|atm|cash|наличн|комисси|"
                        r"возврат|вознагражден|зарплат|transfer|p2p|withdraw|refund|fee)", re.IGNORECASE)
_PERSON = re.compile(r"^[A-ZА-ЯЁӘҒҚҢӨҰҮҺІ][a-zа-яёәғқңөұүһі]+(\s+[A-ZА-ЯЁӘҒҚҢӨҰҮҺІ]\.?){1,2}\s*$")
_PERSON_FULL = re.compile(r"^([A-ZА-ЯЁӘҒҚҢӨҰҮҺІ][a-zа-яёәғқңөұүһі]+\s+){1,2}[A-ZА-ЯЁӘҒҚҢӨҰҮҺІ][a-zа-яёәғқңөұүһі]+(ович|евич|овна|евна|улы|қызы|кызы)\s*$")


@lru_cache(maxsize=50_000)  # pure in the name; one overview asks it for every operation of the history, many times
def key(merchant: str | None) -> str | None:
    """The registry name of a merchant, or None when the merchant must never be in the registry."""
    raw = (merchant or "").strip()
    if not raw or _OPERATION.match(raw):
        return None
    head, sep, tail = raw.partition(":")
    if sep and _OPERATION.match(head):
        return None
    words = re.sub(r"[^\w]+", " ", raw.lower().replace("ё", "е"), flags=re.UNICODE).split()
    legal = any(_latin(w) in _LEGAL for w in words)
    if not legal and (_PERSON.match(raw) or _PERSON_FULL.match(raw)):
        return None  # «Анна А.», «Иванов Иван Иванович»: a person, not a shop
    out, kept = [], []
    for w in words:
        if w.isdigit() or len(w) < 2:
            continue  # point number, «№12», initials («Tele2» keeps its digit: it is the name)
        c = _latin(w)
        if c in _MULTI:
            return None
        if c in _LEGAL:
            continue
        kept.append(c)
        if c not in _FILLER:
            out.append(c)
    if len(" ".join(out)) < 3:
        out = [c for c in kept if c in _CITY or c not in _FILLER]  # «Алматы Су»: the city is part of the name
    k = " ".join(out)[:120]
    return k if len(k) >= 3 else None


# ---- seed: the keyword list and the well-known merchants of Kazakhstan (catalog.MERCHANT_SEED)
def _seed() -> dict[str, str]:
    """Merchant key -> category before anyone voted. A key two categories claim is left out."""
    found: dict[str, set[str]] = {}
    names = [(n, c) for n, c in KEYWORDS if c in VOTABLE]
    names += [(n, c) for c, group in MERCHANT_SEED.items() for n in group]
    for name, cat in names:
        if (k := key(name)) is not None:
            found.setdefault(k, set()).add(cat)
    return {k: next(iter(cats)) for k, cats in found.items() if len(cats) == 1}


SEED = _seed()


# ---- votes
def _may_vote(user: User) -> bool:
    return user.role == "user" and user.email not in RESERVED_EMAILS and bool(user.share_category_votes)


def _votes_for(t: Transaction) -> bool:
    return (t.source == "import" and not t.voided and acc_svc.tx_amount(t) < 0
            and acc_svc.effective_kind(t) == "expense")


def record(db: Session, user: User, t: Transaction) -> None:
    """The person set the category of an operation: their vote for its merchant becomes this category.
    A category that cannot vote (own, "other", a transfer) takes the vote back. One vote per person and merchant."""
    k = key(t.merchant)
    if k is None or not _votes_for(t):
        return
    mine = db.scalar(select(MerchantVote).where(MerchantVote.user_id == user.id, MerchantVote.key == k))
    if not _may_vote(user) or t.category_id not in VOTABLE or _borrowed(db, user, k) == t.category_id:
        # a category taken from the hint is the crowd's answer, not the person's: it does not vote, and it replaces
        # what the person said before (the registry never feeds itself)
        if mine is not None:
            db.delete(mine)
            db.flush()
            rebuild(db, k)
        return
    if mine is not None and mine.category_id == t.category_id:
        return
    now = datetime.now(timezone.utc)
    if mine is None:
        mine = MerchantVote(user_id=user.id, key=k)
        db.add(mine)
    mine.category_id, mine.created_at = t.category_id, now
    mine.weight_milli = _weight(db, user, now)
    db.flush()
    rebuild(db, k)


def _borrowed(db: Session, user: User, k: str) -> str | None:
    """The category this person took from the hint for the merchant («Принять»), if they did."""
    return db.scalar(select(MerchantHintDismissal.category_id).where(
        MerchantHintDismissal.user_id == user.id, MerchantHintDismissal.key == k,
        MerchantHintDismissal.accepted.is_(True)))


def _weight(db: Session, user: User, now: datetime) -> int:
    recent = db.scalar(select(func.count()).select_from(MerchantVote).where(
        MerchantVote.user_id == user.id, MerchantVote.created_at >= now - timedelta(days=1))) or 0
    if recent > DAILY_VOTES:  # the vote being written is already counted
        return 0
    created = user.created_at if user.created_at.tzinfo else user.created_at.replace(tzinfo=timezone.utc)
    return _weight_for_age((now - created).days)


def rebuild(db: Session, k: str) -> None:
    """The registry rows of one merchant, from the votes: the registry is a sum, never a second record."""
    db.execute(delete(MerchantRegistry).where(MerchantRegistry.key == k))
    rows = db.execute(select(MerchantVote.category_id, func.sum(MerchantVote.weight_milli), func.count())
                      .where(MerchantVote.key == k, MerchantVote.weight_milli > 0)
                      .group_by(MerchantVote.category_id))
    for cat, weight, voters in rows:
        db.add(MerchantRegistry(key=k, category_id=cat, weight_milli=int(weight), voters=int(voters)))
    db.flush()


def forget(db: Session, user: User) -> None:
    """Take every vote of a person out of the registry (erasure of their data, sharing switched off)."""
    keys = list(db.scalars(select(MerchantVote.key).where(MerchantVote.user_id == user.id)))
    db.execute(delete(MerchantVote).where(MerchantVote.user_id == user.id))
    db.flush()
    for k in keys:
        rebuild(db, k)


# ---- hints
@dataclass(frozen=True)
class Hint:
    category_id: str
    share: float | None  # people: share of the leader, rounded to 10 %; catalog: None (nobody's share)
    basis: str = "people"  # people (enough people agree) | catalog (the seed, people do not disagree) | admin | base (seller base)


def _top(rows: list[tuple[str, int]]) -> tuple[str, float] | None:
    total = sum(w for _, w in rows)
    if total < MIN_WEIGHT * FULL:
        return None
    by_cat: dict[str, int] = {}
    for cat, w in rows:
        by_cat[cat] = by_cat.get(cat, 0) + w
    cat, top = max(by_cat.items(), key=lambda r: (r[1], r[0]))
    return (cat, top / total) if top >= MIN_SHARE * total else None


def admin_rules(db: Session, keys: set[str]) -> dict[str, str]:
    """Merchant key -> the category the administrator decided on (for "keep": the default they confirmed)."""
    if not keys:
        return {}
    return dict(db.execute(select(MerchantAdminRule.key, MerchantAdminRule.category_id)
                           .where(MerchantAdminRule.key.in_(keys))).all())


def all_admin_rules(db: Session) -> dict[str, str]:
    """Every decision (a short table): the import reads it once per statement."""
    return dict(db.execute(select(MerchantAdminRule.key, MerchantAdminRule.category_id)).all())


def reference(db: Session, k: str, rows: list[tuple[str, int]]) -> tuple[str, str]:
    """(category, where it comes from) the people are measured against: the administrator's decision, else the
    catalog seed, else what most of them chose."""
    if (a := admin_rules(db, {k}).get(k)) is not None:
        return a, "admin"
    if k in SEED:
        return SEED[k], "catalog"
    return max(rows, key=lambda r: (r[1], r[0]))[0], "people"


def leader(db: Session, keys: set[str]) -> dict[str, Hint]:
    """Merchant key -> hint. People decide when enough of them agree; until then the seed counts as five votes,
    so a seeded merchant has a hint at once and enough people who disagree take it away."""
    by_key: dict[str, list[tuple[str, int]]] = {}
    if keys:
        for k, cat, w in db.execute(select(MerchantRegistry.key, MerchantRegistry.category_id,
                                           MerchantRegistry.weight_milli).where(MerchantRegistry.key.in_(keys))):
            by_key.setdefault(k, []).append((cat, w))
    out = {}
    decided = admin_rules(db, keys)
    for k in keys:
        rows = by_key.get(k, [])
        if k in decided:  # the administrator's decision is the default; a person still changes it for themselves
            out[k] = Hint(decided[k], None, "admin")
        elif (people := _top(rows)) is not None:
            out[k] = Hint(people[0], round(people[1], 1))
        elif k in SEED and (mixed := _top(rows + [(SEED[k], int(MIN_WEIGHT * FULL))])) is not None:
            out[k] = Hint(mixed[0], None, "catalog")
    from app.services import seller_base  # here: seller_base reads VOTABLE of this module
    rest = {k for k in keys if k not in out and not by_key.get(k)}
    for k, cat in seller_base.lookup(db, rest).items():  # last: a name nobody has voted on, found in the OSM list
        out[k] = Hint(cat, None, "base")
    return out


def known(db: Session, k: str) -> bool:
    """Whether the shared registry has anything about the merchant (the seed, people's votes): it speaks before the word list."""
    return k in SEED or db.scalar(select(MerchantRegistry.key).where(MerchantRegistry.key == k).limit(1)) is not None


def for_transactions(db: Session, user: User, txs) -> dict[int, Hint]:
    """Operation id -> hint, for the operations of the review queue that may have one."""
    waiting = [t for t in txs if t.needs_review and _votes_for(t)]
    if not waiting:
        return {}
    keys = {t.id: k for t in waiting if (k := key(t.merchant)) is not None}
    if not keys:
        return {}
    gone = set(db.scalars(select(MerchantHintDismissal.key).where(MerchantHintDismissal.user_id == user.id,
                                                                  MerchantHintDismissal.accepted.is_(False))))
    own_rules = set(db.scalars(select(MerchantRule.merchant).where(MerchantRule.user_id == user.id)))
    hidden = set(db.scalars(select(CategoryPref.category_id).where(CategoryPref.user_id == user.id,
                                                                   CategoryPref.hidden.is_(True))))
    hints = leader(db, set(keys.values()) - gone)
    out = {}
    for t in waiting:
        h = hints.get(keys.get(t.id, ""))
        if h is not None and t.merchant not in own_rules and h.category_id not in hidden:
            out[t.id] = h
    return out


def answer(db: Session, user: User, t: Transaction, hint: Hint | None) -> None:
    """The person's answer to the hint of an operation's merchant.
    hint given («Принять»): remembered as borrowed, so this category is never the person's vote for the merchant
    (also through «Применить ко всем»); None («Не то»): the hint is not shown to this person again."""
    k = key(t.merchant)
    if k is None:
        return
    row = db.scalar(select(MerchantHintDismissal).where(MerchantHintDismissal.user_id == user.id,
                                                        MerchantHintDismissal.key == k))
    if row is None:
        row = MerchantHintDismissal(user_id=user.id, key=k)
        db.add(row)
    row.accepted, row.category_id = hint is not None, hint.category_id if hint else None
    db.flush()
