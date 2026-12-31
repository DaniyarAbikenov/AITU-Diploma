"""Search over the general knowledge of the app (services/knowledge_search.py)."""
import pytest

from app.core import lang
from app.explain.registry import DEFS
from app.services import knowledge_search as ks


def test_a_question_finds_the_definition_it_is_about():
    top = ks.search("Как считается сколько можно тратить в день?")
    assert top and top[0]["id"] == "explain:safe_daily" and top[0]["source"] == "Откуда это число"
    assert ks.search("насколько хватит накоплений")[0]["id"].startswith(("explain:", "kb:"))


def test_endings_do_not_matter_and_nonsense_finds_nothing():
    assert {h["id"] for h in ks.search("инфляции")} & {h["id"] for h in ks.search("инфляция")}
    assert ks.search("zzzzqqq ъъъ") == [] and ks.search("") == []


def test_nothing_personal_is_indexed():
    assert all(d.id.startswith(("explain:", "kb:")) for d in ks.corpus())
    assert len(ks.corpus()) > 200 and len(ks.search("прогноз", top=10)) == 10


# «How is the number worked out» questions must find the explanation of that number first, in every language.
HOW_IS_IT_WORKED_OUT = [
    ("ru", "как считается лимит на день", "explain:safe_daily"),
    ("ru", "откуда берётся дневной лимит", "explain:safe_daily"),
    ("ru", "как рассчитывается запас в днях", "explain:reserve_days"),
    ("ru", "как посчитано сколько можно сэкономить в месяц", "explain:savings_potential"),
    ("kk", "күндік лимит қалай есептеледі", "explain:safe_daily"),
    ("kk", "күндік шектеу қалай есептеледі", "explain:safe_daily"),
    ("kk", "айына қанша үнемдеуге болады", "explain:savings_potential"),
    ("en", "how is the daily limit calculated", "explain:safe_daily"),
    ("en", "how is my daily spending limit worked out", "explain:safe_daily"),
    ("en", "how is the emergency fund in months calculated", "explain:cushion_months"),
]


@pytest.mark.parametrize(("code", "question", "expected"), HOW_IS_IT_WORKED_OUT)
def test_a_how_is_it_calculated_question_finds_the_explanation(code, question, expected):
    token = lang.use(code)
    try:
        assert ks.search(question)[0]["id"] == expected
    finally:
        lang.reset(token)


def test_every_number_of_the_registry_has_words_to_be_asked_with():
    assert set(ks.TERMS) == {d.id for d in DEFS}
    assert all(t.count(";") == 2 for t in ks.TERMS.values())  # ru; kk; en


def test_each_language_has_its_own_index():
    ru = {d.id: d.title for d in ks.corpus()}
    token = lang.use("en")
    try:
        en = {d.id: d.title for d in ks.corpus()}
        assert ks.search("daily limit")  # the English index is not the Russian one cached first
    finally:
        lang.reset(token)
    assert ru["kb:K026"] != en["kb:K026"]
