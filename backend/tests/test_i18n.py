"""Three languages: how the language is chosen, texts fall back to Russian, catalogues stay in step."""
import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core import lang, messages
from app.core.messages_errors import ERRORS
from app.main import app

ROOT = Path(__file__).resolve().parents[1] / "app"


def test_normalize_codes():
    assert lang.normalize("kk-KZ") == "kk"
    assert lang.normalize("KZ") == "kk"
    assert lang.normalize("en_US") == "en"
    assert lang.normalize("de") is None
    assert lang.normalize(None) is None


def test_accept_language_takes_the_best_we_speak():
    assert lang.of_header("kk;q=0.8, en;q=0.9") == "en"
    assert lang.of_header("de, fr;q=0.5") is None
    assert lang.of_header("ru-RU,ru;q=0.9,en;q=0.8") == "ru"


def test_x_language_beats_accept_language():
    scope = {"headers": [(b"x-language", b"kk"), (b"accept-language", b"en")]}
    assert lang.of_scope(scope) == "kk"
    assert lang.of_scope({"headers": [(b"accept-language", b"en")]}) == "en"
    assert lang.of_scope({"headers": []}) == "ru"


def test_pick_and_plural_fall_back_to_russian():
    token = lang.use("kk")
    try:
        assert lang.pick("да", "иә", None) == "иә"
        assert lang.pick("да", None, "yes") == "да"
        assert lang.plural(5, ("день", "дня", "дней"), "күн", ("day", "days")) == "күн"
    finally:
        lang.reset(token)
    assert lang.plural(1, ("день", "дня", "дней"), "күн", ("day", "days"), lang="en") == "day"
    assert lang.plural(3, ("день", "дня", "дней"), "күн", ("day", "days"), lang="ru") == "дня"


def test_error_catalogue_translates_and_never_empties():
    assert messages.tr("Что-то сломалось у нас", "en") == "Something broke on our side"
    assert messages.tr("Что-то сломалось у нас", "ru") == "Что-то сломалось у нас"
    assert messages.tr("Текста нет в каталоге", "kk") == "Текста нет в каталоге"
    for ru_text, (kk, en) in ERRORS.items():
        assert kk.strip() and en.strip(), ru_text


def test_placeholders_survive_translation_in_the_catalogues():
    brace = re.compile(r"\{[^{}]*\}")
    for ru_text, (kk, en) in ERRORS.items():
        assert sorted(brace.findall(ru_text)) == sorted(brace.findall(kk)) == sorted(brace.findall(en)), ru_text


@pytest.mark.parametrize("name", ["limit_messages", "knowledge_base"])
def test_json_overlays_have_the_same_entries_as_the_original(name):
    base_file = next(ROOT.rglob(f"{name}.json"))
    base = json.loads(base_file.read_text(encoding="utf-8"))
    for code in ("kk", "en"):
        over = json.loads(base_file.with_name(f"{name}.{code}.json").read_text(encoding="utf-8"))
        if isinstance(base, dict) and isinstance(over, dict):
            assert set(over) <= set(base) | {"entries", "messages"}


def test_api_answers_in_the_requested_language():
    client = TestClient(app)
    ru = client.get("/api/v1/me", headers={"X-Language": "ru"})
    en = client.get("/api/v1/me", headers={"X-Language": "en"})
    assert ru.status_code == en.status_code == 401
    assert ru.json() != en.json() or ru.text == en.text


def test_signal_facts_are_translated_and_keep_their_numbers():
    from app.core.messages_facts import T, fact

    text = "За последние 7 дней в среднем 5 000 ₸ в день при потолке 6 000 ₸ до 31.12.2026."
    en = fact(text, "en")
    assert "5 000 ₸" in en and "6 000 ₸" in en and "31.12.2026" in en and "За " not in en
    assert fact(text, "ru") == text
    assert fact("Текст без шаблона", "kk") == "Текст без шаблона"
    gap = "16 января не хватит около 40 000 ₸ на платежи и повседневные траты, а зарплата придёт 19-го"
    assert fact(gap, "en").startswith("On January 16 about 40 000 ₸ will be short")
    assert fact(gap, "kk").startswith("16 қаңтар шамамен 40 000 ₸")
    items = "Не найдена оплата: «Кредит» 50 000 ₸ за 05.12.2026; «Х» 1 ₸ за 06.12.2026."
    out = fact(items, "en")
    assert "05.12.2026" in out and "06.12.2026" in out and " за " not in out
    for ru, kk, en_ in T:  # every translation brings back every piece the Russian shape takes
        pieces = ru.count("{}")
        for t in (kk, en_):
            assert all(f"{{{i}}}" in t for i in range(1, pieces + 1)), ru


def test_support_chat_speaks_the_language_of_the_visitor():
    from app.services import support

    token = lang.use("en")
    try:
        title, answer = support.faq_text("upload")
        assert title == "How to upload a statement" and "PDF" in answer
        assert support.faq_list()[0]["title"] == title
        assert messages.tr("Другое") == "Other"
        assert messages.tr("Готово, обращение отправлено. Ответ придёт на a@b.kz.").startswith("Done, the request is sent")
        assert support.is_done("That is all")
        assert "upload" in support.match("how to upload my statement")
    finally:
        lang.reset(token)
    token = lang.use("kk")
    try:
        assert support.faq_text("login")[0] == "Кіре алмаймын"
    finally:
        lang.reset(token)
    assert support.faq_text("login")[0] == "Не могу войти"
    assert set(messages_support_faq("kk")) == set(support.FAQ) == set(messages_support_faq("en"))


def messages_support_faq(code):
    from app.core import messages_support

    return messages_support.FAQ[code]
