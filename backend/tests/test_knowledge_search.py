"""Search over the general knowledge of the app (services/knowledge_search.py)."""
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
