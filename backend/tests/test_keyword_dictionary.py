"""The large word list as the last layer of categorization. Only synthetic descriptions."""
import csv
import re

from app.domain import keyword_dictionary as kd
from app.domain.categorization import categorize


def test_the_file_is_read_and_every_word_maps_onto_a_category_of_the_app():
    from app.catalog import CATEGORIES

    ids = {c[0] for c in CATEGORIES}
    assert len(kd.entries()) > 1500
    assert {e.category for e in kd.entries()} <= ids
    with kd.DATA.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):  # no category of the file is unknown to the table: nobody is dropped silently
            assert row["category"] in kd.CATEGORY_MAP, row["category"]


def test_normalize_lowercases_replaces_yo_and_drops_quotes():
    assert kd.normalize('  ТОО «Ёлка»   "Cafe" ') == "тоо елка cafe"


def test_the_curated_list_stays_above_the_dictionary():
    assert categorize("Magnum Cash&Carry").layer == "keywords"


def test_a_dictionary_word_categorizes_what_was_unknown():
    some = next(e for e in kd.entries() if e.high and len(e.key) >= 8 and " " not in e.key)
    c = categorize(f"Покупка {some.key} Алматы")
    # the curated KEYWORDS may have a word inside the string; otherwise the dictionary decides
    assert c.category_id != "other"
    assert c.layer in ("keywords", "dictionary")


def test_a_short_word_counts_only_as_a_whole_word():
    short = next(e for e in kd.entries() if len(e.key) <= 3 and e.high)
    assert kd.find(f"zz{short.key}zz") is None or kd.find(f"zz{short.key}zz").key != short.key
    assert kd.find(f"оплата {short.key} 1") is not None


def test_a_word_inside_a_longer_found_word_does_not_count(monkeypatch):
    E = kd.Entry
    es = (E("кофе", "cafe", "cafe", True, None), E("кофейня луна", "cafe", "cafe", True, None),
          E("луна", "shopping", "shopping", True, None))
    monkeypatch.setattr(kd, "entries", lambda: es)
    hit = kd.find("Кофейня Луна")
    assert (hit.category, hit.key, hit.candidates) == ("cafe", "кофейня луна", ())


def test_two_categories_of_equal_words_are_a_doubt_with_a_suggestion(monkeypatch):
    E = kd.Entry
    monkeypatch.setattr(kd, "entries", lambda: (E("zeta", "cafe", "cafe", True, None), E("zeta", "shopping", "shopping", True, None)))
    c = categorize("Zeta store 7")
    assert (c.needs_review, c.reason, c.candidates, c.layer) == (True, "ambiguous", ("cafe", "shopping"), "dictionary")


def test_a_low_word_only_suggests(monkeypatch):
    E = kd.Entry
    monkeypatch.setattr(kd, "entries", lambda: (E("qwertyx", "shopping", "shopping", False, None),))
    c = categorize("Оплата qwertyx")
    assert (c.category_id, c.needs_review, c.layer) == ("shopping", True, "dictionary")


def test_a_high_word_beats_a_low_one(monkeypatch):
    E = kd.Entry
    monkeypatch.setattr(kd, "entries", lambda: (E("longlowword", "shopping", "shopping", False, None), E("abcd", "cafe", "cafe", True, None)))
    hit = kd.find("abcd longlowword")
    assert (hit.category, hit.high) == ("cafe", True)


def test_every_category_of_the_file_has_a_home_in_the_app():
    assert kd.app_category("beauty") == "health" and kd.app_category("insurance") == "finance"
    assert kd.app_category("charity") == "charity" and kd.app_category("finance") == "finance"
    assert kd.app_category("telecom", "internet") == "housing" and kd.app_category("telecom", "mobile") == "subscriptions"
    assert all(v is not None for v in kd.CATEGORY_MAP.values())


def test_the_user_rule_and_curated_words_stay_above():
    assert categorize("Glovo", {"Glovo": "food"}).source == "user"


def test_nothing_found_stays_unknown():
    c = categorize("Zzqx Ppwy 9981")
    assert (c.category_id, c.source, c.needs_review, c.reason) == ("other", "none", True, "unknown")
