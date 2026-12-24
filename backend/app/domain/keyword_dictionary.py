"""A large dictionary of words of Kazakhstan merchants (app/data/merchant_keywords.csv) as the last layer of
categorization: user rules, then the curated KEYWORDS of catalog.py, then this dictionary, then «other».

The dictionary was written from memory and is not checked on real statements: its words are a guess, a weak one
when `confidence = low`. A `high` hit sets the category; a `low` hit only suggests it and sends the operation to the
review queue. The column `category` of the file is its own list, mapped onto the categories of the app below; a
category the app does not have (beauty, finance, insurance, charity) is not mapped and its words do nothing, until the
owner decides (docs/architecture/keyword-dictionary.md). Banks as payees are not in the file on purpose."""
import csv
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data" / "merchant_keywords.csv"

# file category -> category of the app (app/catalog.py). None: the app has no such category, the words are not used.
CATEGORY_MAP: dict[str, str | None] = {
    "food": "food", "cafe": "cafe", "transport": "transport", "health": "health", "shopping": "shopping",
    "subscriptions": "subscriptions", "housing": "housing", "education": "education",
    "telecom": "subscriptions",          # mobile operators are subscriptions in the app; home internet is below
    "entertainment": "leisure", "travel": "leisure",
    "government": "taxes",               # all of its words are taxes_fines
    "beauty": None,                      # proposal: shopping, or a new category «Красота и уход»
    "finance": None,                     # proposal: other (bank fees are «other» already)
    "insurance": None,                   # proposal: a new category, or an obligation of the kind «insurance»
    "charity": None,                     # proposal: a new category «Благотворительность», or other
}
# (file category, subcategory) -> category of the app, where the subcategory goes elsewhere than its category
SUBCATEGORY_MAP: dict[tuple[str, str], str] = {
    ("telecom", "internet"): "housing",  # home internet and TV are housing (catalog.MERCHANT_SEED)
    ("transport", "air"): "leisure",     # flights are «Досуг и путешествия» (Air Astana in catalog.KEYWORDS)
    ("health", "fitness"): "leisure",    # as «фитнес» in catalog.KEYWORDS
}

SHORT = 3  # a word of up to three characters counts only as a whole word
_QUOTES = str.maketrans({c: None for c in "«»\"'`„“”‘’"})


def normalize(text: str) -> str:
    """lower case, ё -> е, no quotes, one space between words."""
    return " ".join(text.lower().replace("ё", "е").translate(_QUOTES).split())


@dataclass(frozen=True)
class Entry:
    key: str
    category: str       # of the app
    source: str         # the category of the file, for reports
    high: bool
    whole: re.Pattern | None  # a short word must stand alone


@dataclass(frozen=True)
class Hit:
    category: str
    high: bool
    key: str
    candidates: tuple[str, ...] = ()  # more than one category of the longest words: the first is the suggestion


def app_category(category: str, subcategory: str = "") -> str | None:
    return SUBCATEGORY_MAP.get((category, subcategory), CATEGORY_MAP.get(category))


@lru_cache(maxsize=1)
def entries() -> tuple[Entry, ...]:
    out: list[Entry] = []
    with DATA.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            key = normalize(row["keyword"])
            cat = app_category(row["category"], row.get("subcategory", ""))
            if not key or cat is None:
                continue
            whole = re.compile(rf"(?<!\w){re.escape(key)}(?!\w)") if len(key) <= SHORT else None
            out.append(Entry(key, cat, row["category"], row.get("confidence", "high").strip() != "low", whole))
    return tuple(out)


def find(merchant: str) -> Hit | None:
    """The best word of the dictionary in the merchant string, or None. The longest word wins and a word inside a longer
    found word does not count; the longest words of two categories make `candidates`; a high word beats a low one."""
    text = normalize(merchant)
    if not text:
        return None
    found: list[tuple[int, int, Entry]] = []
    for e in entries():
        if e.whole is not None:
            m = e.whole.search(text)
            at = m.start() if m else -1
        else:
            at = text.find(e.key)
        if at >= 0:
            found.append((at, at + len(e.key), e))
    found = [h for h in found if not any(o[0] <= h[0] and h[1] <= o[1] and o[1] - o[0] > h[1] - h[0] for o in found)]
    for high in (True, False):
        pool = [h for h in found if h[2].high is high]
        if not pool:
            continue
        top = max(h[1] - h[0] for h in pool)
        cats: list[str] = []
        for h in sorted(pool, key=lambda h: (-(h[1] - h[0]), h[0])):
            if h[2].category not in cats:
                cats.append(h[2].category)
        best = next(h for h in pool if h[1] - h[0] == top)
        return Hit(cats[0], high, best[2].key, tuple(cats) if len(cats) > 1 else ())
    return None
