"""The bank report as a PDF, and the /report command that sends it."""
import io

import pdfplumber

from app.services import bank_report_pdf
from tests.conftest import API
from tests.test_telegram import connect, say, tap, tgbot  # noqa: F401  (the fixture and the helpers)


def _text(pdf: bytes) -> str:
    with pdfplumber.open(io.BytesIO(pdf)) as doc:
        return "\n".join(page.extract_text() or "" for page in doc.pages)


def _data(client, h):
    client.post(f"{API}/obligations", headers=h, json={"name": "Аренда", "kind": "rent", "amount": 150000, "dayOfMonth": 5})
    client.post(f"{API}/accounts", headers=h, json={"bank": "Kaspi", "name": "Карта", "currency": "KZT", "kind": "current",
                                                    "balance": 1234567, "balanceAsOf": "2026-10-19"})
    r = client.get(f"{API}/report/bank", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def test_the_pdf_holds_the_sections_with_cyrillic_and_the_tenge_sign(client, new_user):
    pdf = bank_report_pdf.render(_data(client, new_user))
    assert pdf.startswith(b"%PDF")
    text = _text(pdf)
    assert "Финансовый отчёт: Тест" in text and "Обязательства" in text and "Аренда" in text
    assert "150 000 ₸" in text and "1 234 567 ₸" in text


def test_only_the_picked_sections_are_in_the_file(client, new_user):
    _data(client, new_user)
    r = client.get(f"{API}/report/bank", headers=new_user, params={"sections": "obligations"}).json()
    text = _text(bank_report_pdf.render(r))
    assert "Обязательства" in text and "Доходы" not in text and "Капитал" not in text


def test_report_command_asks_for_sections_then_sends_the_file(client, tgbot, new_user):
    _data(client, new_user)
    chat = connect(client, tgbot, new_user)
    say(client, chat, "/report")
    assert "Операций в нём нет" in tgbot.last()[0] and "⬜" not in str(tgbot.last()[1])
    tap(client, tgbot, chat, tgbot.data("✅ Доходы"))  # switch a section off
    assert "⬜ Доходы" in str(tgbot.last()[1])
    tap(client, tgbot, chat, tgbot.data("Сформировать"))
    ((to, name, data, caption),) = [d for d in tgbot.documents if d[0] == chat]
    assert name.startswith("report-") and name.endswith(".pdf") and data.startswith(b"%PDF")
    text = _text(data)
    assert "Обязательства" in text and "Доходы" not in text
    assert "отправлен" in tgbot.last()[0]


def test_report_needs_at_least_one_section_and_a_connected_chat(client, tgbot, new_user):
    chat = connect(client, tgbot, new_user)
    say(client, chat, "/report")
    for label in ("Устойчивость", "Доходы", "Обязательства", "Капитал"):
        tap(client, tgbot, chat, tgbot.data("✅ " + label))
    tap(client, tgbot, chat, tgbot.data("Сформировать"))
    assert "хотя бы один раздел" in tgbot.last()[0] and not [d for d in tgbot.documents if d[0] == chat]
    stranger = 4_000_000_001
    say(client, stranger, "/report")
    assert "не подключён" in tgbot.sent[-1][1]
