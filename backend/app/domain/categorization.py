"""Transaction categorization: user rules -> curated keywords (catalog.py) -> large dictionary (keyword_dictionary.py) -> 'other' (flagged for review).

The keyword list is ordered on purpose (the first match wins: own savings before income, a cafe before food). An
operation goes to the review queue with a reason:
- `unknown`: no rule and no word of the dictionary fits, the operation is left "Без категории" (other);
- `ambiguous`: words of two or more spending categories fit and the order does not settle it (for example
  "Аптека Small": a pharmacy and a grocery chain); the first match is kept as a suggestion, the user decides.

The Categorizer interface is deliberately small so an ML model (TF-IDF + LogisticRegression, see
docs/architecture.md section 4.3) can replace the keyword layer without touching the callers."""
from dataclasses import dataclass

from app.catalog import KEYWORDS
from app.domain import keyword_dictionary

# Categories the dictionary order puts first on purpose: a hit of theirs decides alone.
STRUCTURAL = {"income", "transfers", "credit", "housing", "other"}
# Pairs whose order in the dictionary is a decision, not a doubt ("Coffee market" is a cafe).
SETTLED = {frozenset({"cafe", "food"})}


@dataclass(frozen=True)
class Categorized:
    category_id: str
    source: str  # rule (user rule) | model (keyword/ML layer) | none
    needs_review: bool
    reason: str | None = None  # unknown | ambiguous: why the operation is in the review queue
    candidates: tuple[str, ...] = ()  # ambiguous: the categories that fit, the suggested one first
    layer: str = "keywords"  # keywords | dictionary (the large word list, keyword_dictionary.py) | none


def normalize(merchant: str) -> str:
    return " ".join(merchant.lower().split())


def _hits(text: str) -> list[tuple[int, int, str]]:
    """(start, end, category) of each dictionary word found; a word inside a longer found word is not counted."""
    found = []
    for needle, category in KEYWORDS:
        at = text.find(needle)
        if at >= 0:
            found.append((at, at + len(needle), category))
    return [h for h in found if not any(o[0] <= h[0] and h[1] <= o[1] and o[1] - o[0] > h[1] - h[0] for o in found)]


def categorize(merchant: str, user_rules: dict[str, str] | None = None) -> Categorized:
    user_rules = user_rules or {}
    if merchant in user_rules:
        return Categorized(user_rules[merchant], "user", False)
    text = normalize(merchant)
    for needle, category in KEYWORDS:
        if needle in text:
            if category in STRUCTURAL:
                return Categorized(category, "model", False)
            others: list[str] = []
            for _, _, c in _hits(text):
                if c not in (category, *others) and c not in STRUCTURAL and frozenset({category, c}) not in SETTLED:
                    others.append(c)
            if others:
                return Categorized(category, "model", True, "ambiguous", (category, *others))
            return Categorized(category, "model", False)
    hit = keyword_dictionary.find(merchant)
    if hit is not None and hit.high:
        if hit.candidates:  # two categories among the longest words: the first is only a suggestion
            return Categorized(hit.category, "model", True, "ambiguous", hit.candidates, "dictionary")
        return Categorized(hit.category, "model", False, layer="dictionary")
    if hit is not None:  # a weak word: a suggestion for the review queue, never a decision
        return Categorized(hit.category, "model", True, "ambiguous", hit.candidates or (hit.category,), "dictionary")
    return Categorized("other", "none", True, "unknown", layer="none")
