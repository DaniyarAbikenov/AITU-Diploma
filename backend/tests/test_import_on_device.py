"""A statement read in the browser: only the operations reach the server. The masking of names and numbers is one
file (parsers/redact.py) that runs both there and here, so the same text gives the same result."""
import io

import pytest
from sqlalchemy import select

from app.core.db import SessionLocal
from app.models import Transaction
from app.parsers.redact import mask_merchant
from tests import forte_fixture as fx
from tests.conftest import API
from tests.test_features import _wipe, switch
from tests.test_roles import person

MASKED = [
    ("Пополнение: ДРУГОВ ДРУГ", "Пополнение: Д. Д."),
    ("Перевод: Иванов Иван Иванович", "Перевод: И. И. И."),
    ("Перевод на карту Иван И.", "Перевод на карту И. И."),
    ("Перевод 870123456789", "Перевод ИИН ***"),
    ("Перевод KZ12345678901234567890", "Перевод KZ…7890"),
    ("Оплата 4400 4301 2345 6789", "Оплата …6789"),
    ("Перевод на +7 701 123 45 67", "Перевод на +7 *** ***-**-67"),
    ("Перевод: Поступление перевода от Петров Пётр Петрович", "Перевод: Поступление перевода от П. П. П."),
    ("Входящий перевод: Сидоров С.", "Входящий перевод: С. С."),
    ("Плательщик: Орлов Олег Олегович. COMTYPE: C2C", "Плательщик: О. О. О.. COMTYPE: C2C"),
    ("По договору от 16.10.2026. Вкладчик: Лисов Л.Л.", "По договору от 16.10.2026. Вкладчик: Л. Л.Л."),
]
KEPT = ["Пополнение: ТОО Работодатель", "Перевод на другую карту", "Перевод: Перевод на карту на kaspi.kz",
        'Пополнение депозита от АО "Kaspi bank"', "Перевод на свой счёт *0007", "GOOGLE*TEST AB12CD (-30,00 USD)",
        "YANDEX.GO", "Перевод ИП Иванов Иван", "Зачисление по п/п 380 от 16.11.2026 Перечисление юридическим лицом",
        "Поступление от ТОО Ромашка", "Оплата от Kaspi Gold"]


@pytest.mark.parametrize(("text", "masked"), MASKED)
def test_identity_is_cut_and_the_result_is_stable(text, masked):
    assert mask_merchant(text) == masked
    assert mask_merchant(masked) == masked  # twice is the same as once: a statement loaded twice is recognised


@pytest.mark.parametrize("text", KEPT)
def test_companies_banks_and_own_accounts_are_left_alone(text):
    assert mask_merchant(text) == text


def body(rows, **extra):
    return {"bank": "Halyk", "accountName": "Halyk *1234", "accountMask": "*1234", "currency": "KZT", "rows": rows, **extra}


def op(merchant, amount=-100000, day="2026-12-02", **extra):
    return {"bookedOn": day, "amountMinor": amount, "merchant": merchant, **extra}


@pytest.fixture
def door(client):
    """The function is switched on for the test and back to its default after it."""
    _wipe()
    assert switch(client, person(client, "admin"), "imports_local", on=True).status_code == 200
    yield
    _wipe()


def test_the_endpoint_is_closed_until_the_function_is_switched_on(client):
    u = person(client)
    assert client.post(f"{API}/imports/parsed", headers=u["h"], json=body([op("A")])).status_code in (403, 404)


def test_operations_are_imported_and_a_second_load_adds_nothing(client, door):
    u = person(client)
    rows = [op("YANDEX.GO"), op("Магнум", -250000, "2026-12-03")]
    pre = client.post(f"{API}/imports/parsed/preview", headers=u["h"], json=body(rows))
    assert pre.status_code == 200 and pre.json()["operations"] == 2
    first = client.post(f"{API}/imports/parsed", headers=u["h"], json=body(rows, accountId="new"))
    assert first.status_code == 201 and first.json()["parsed"] == 2
    again = client.post(f"{API}/imports/parsed", headers=u["h"], json=body(rows))
    assert again.status_code == 201 and again.json()["parsed"] == 0 and again.json()["duplicates"] == 2


def test_what_the_browser_sends_is_checked_like_typed_input(client, door):
    u = person(client)
    bad = [body([op("A")], accountMask="1234"), body([op("A", amount=10**15)]), body([op("A", day="2026-13-40")]),
           body([op("A", currency="kzt")]), body([op("A" * 400)]), body([op("A")], accountKind="bank"), body([])]
    for b in bad[:-1]:
        assert client.post(f"{API}/imports/parsed", headers=u["h"], json=b).status_code == 422, b
    assert client.post(f"{API}/imports/parsed", headers=u["h"], json=bad[-1]).status_code == 422  # no operations
    # a category that does not exist is dropped, the keywords decide
    r = client.post(f"{API}/imports/parsed", headers=u["h"], json=body([op("Магнум", category="made-up")], accountId="new"))
    assert r.status_code == 201
    with SessionLocal() as db:
        cat = db.scalar(select(Transaction.category_id).where(Transaction.user_id == u["id"]))
    assert cat != "made-up"


def test_the_same_statement_with_and_without_names_is_not_loaded_twice(client, door):
    u = person(client)
    named = [op("Перевод: Иванов Иван", -500000), op("Магнум", -250000, "2026-12-03")]
    hidden = [op(mask_merchant(r["merchant"]), r["amountMinor"], r["bookedOn"]) for r in named]
    assert hidden[0]["merchant"] == "Перевод: И. И."
    one = client.post(f"{API}/imports/parsed", headers=u["h"], json=body(hidden, accountId="new"))
    assert one.json()["parsed"] == 2
    two = client.post(f"{API}/imports/parsed", headers=u["h"], json=body(named))  # the other way round
    assert two.json()["parsed"] == 0 and two.json()["duplicates"] == 2
    # and a second, different operation of the same sum on the same day is still a new one
    three = client.post(f"{API}/imports/parsed", headers=u["h"], json=body(named + [op("Перевод: Петров Пётр", -500000)]))
    assert three.json()["parsed"] == 1


def test_a_statement_stored_before_the_name_rule_grew_is_not_loaded_twice(client, door):
    """Rows stored with the name in the middle of the text (the older masking left it) must still match the same
    statement masked by the current rule: the stored text is masked again before the comparison."""
    u = person(client)
    old = [op("Перевод: Поступление перевода от Петров Пётр Петрович", -500000), op("Магнум", -250000, "2026-12-03")]
    one = client.post(f"{API}/imports/parsed", headers=u["h"], json=body(old, accountId="new"))
    assert one.json()["parsed"] == 2
    now = [op(mask_merchant(r["merchant"]), r["amountMinor"], r["bookedOn"]) for r in old]
    assert now[0]["merchant"].endswith("от П. П. П.")
    two = client.post(f"{API}/imports/parsed", headers=u["h"], json=body(now))
    assert two.json()["parsed"] == 0 and two.json()["duplicates"] == 2


def test_the_file_path_can_hide_names_before_they_are_stored(client):
    u = person(client)
    pdf = fx.forte_pdf()
    r = client.post(f"{API}/imports", headers=u["h"], data={"bank": "Forte", "mask": "1"}, files={"file": ("a.pdf", io.BytesIO(pdf), "application/pdf")})
    assert r.status_code == 201, r.text
    with SessionLocal() as db:
        merchants = db.scalars(select(Transaction.merchant).where(Transaction.user_id == u["id"])).all()
    assert merchants and "Перевод: Т. Т." in merchants and not any("Тестов" in m for m in merchants)
