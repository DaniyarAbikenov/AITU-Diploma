"""Shared registry of merchant categories: "most people mark this merchant as Cafe" (SoT-016).

The only owner of the registry. Nobody else normalizes merchant names for it, writes votes or decides whether a
hint is shown; the frontend only shows the `hint` field of an operation.

How it fits the categorization (one order, engine/categorization.py first):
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

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import RESERVED_EMAILS
from app.models import (CategoryPref, MerchantHintDismissal, MerchantRegistry, MerchantRule, MerchantVote,
                        Transaction, User)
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
_FILLER = _canon("г город kz kaz казахстан kazakhstan рк алматы almaty астана astana нур-султан nur sultan "
                 "шымкент shymkent караганда karaganda актобе aktobe атырау atyrau павлодар pavlodar "
                 "филиал branch магазин точка store shop usd eur rub cny try gbp aed kzt тенге курсовая разница")
# The category depends on the receipt, not on the merchant: banks, marketplaces, super-apps, payment services.
_MULTI = _canon("kaspi каспи halyk халык freedom jusan forte bcc eurasian homebank ozon wildberries aliexpress temu "
                "yandex яндекс glovo wolt choco arbuz mechta technodom sulpak onay paypal qiwi")
# Operations, not merchants: transfers to people, cash, top-ups, fees, refunds.
_OPERATION = re.compile(r"^\s*(перевод|перечислен|пополнен|снятие|снят|выдача|банкомат|atm|cash|наличн|комисси|"
                        r"возврат|вознагражден|зарплат|transfer|p2p|withdraw|refund|fee)", re.IGNORECASE)
_PERSON = re.compile(r"^[A-ZА-ЯЁӘҒҚҢӨҰҮҺІ][a-zа-яёәғқңөұүһі]+(\s+[A-ZА-ЯЁӘҒҚҢӨҰҮҺІ]\.?){1,2}\s*$")
_PERSON_FULL = re.compile(r"^([A-ZА-ЯЁӘҒҚҢӨҰҮҺІ][a-zа-яёәғқңөұүһі]+\s+){1,2}[A-ZА-ЯЁӘҒҚҢӨҰҮҺІ][a-zа-яёәғқңөұүһі]+(ович|евич|овна|евна|улы|қызы|кызы)\s*$")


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
    out = []
    for w in words:
        if any(ch.isdigit() for ch in w) or len(w) < 2:
            continue  # point number, «№12», initials
        c = _latin(w)
        if c in _LEGAL or c in _FILLER:
            continue
        if c in _MULTI:
            return None
        out.append(c)
    k = " ".join(out)[:120]
    return k if len(k) >= 3 else None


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
    if not _may_vote(user) or t.category_id not in VOTABLE:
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
    share: float  # of the leader, rounded to 10 %


def leader(db: Session, keys: set[str]) -> dict[str, Hint]:
    """Merchant key -> hint, only where enough people agree."""
    by_key: dict[str, list[tuple[str, int]]] = {}
    if keys:
        for k, cat, w in db.execute(select(MerchantRegistry.key, MerchantRegistry.category_id,
                                           MerchantRegistry.weight_milli).where(MerchantRegistry.key.in_(keys))):
            by_key.setdefault(k, []).append((cat, w))
    out = {}
    for k, rows in by_key.items():
        total = sum(w for _, w in rows)
        cat, top = max(rows, key=lambda r: (r[1], r[0]))
        if total >= MIN_WEIGHT * FULL and top >= MIN_SHARE * total:
            out[k] = Hint(cat, round(top / total, 1))
    return out


def for_transactions(db: Session, user: User, txs) -> dict[int, Hint]:
    """Operation id -> hint, for the operations of the review queue that may have one."""
    waiting = [t for t in txs if t.needs_review and _votes_for(t)]
    if not waiting:
        return {}
    keys = {t.id: k for t in waiting if (k := key(t.merchant)) is not None}
    if not keys:
        return {}
    gone = set(db.scalars(select(MerchantHintDismissal.key).where(MerchantHintDismissal.user_id == user.id)))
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


def dismiss(db: Session, user: User, t: Transaction) -> None:
    """«Не то»: this person does not see the hint for this merchant again. Their own vote is not touched."""
    k = key(t.merchant)
    if k is None or db.scalar(select(MerchantHintDismissal.id).where(MerchantHintDismissal.user_id == user.id,
                                                                     MerchantHintDismissal.key == k)):
        return
    db.add(MerchantHintDismissal(user_id=user.id, key=k))
    db.flush()
