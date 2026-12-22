"""The assistant's chips: the code counts, a local model may only retell (services/assistant.py)."""
import httpx
import pytest

from app.core.config import settings
from app.core.db import SessionLocal
from app.services import assistant, sysvars

API = "/api/v1"


def ask(client, h, question):
    r = client.post(f"{API}/assistant/ask", headers=h, json={"question": question})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
def account(client, new_user):
    r = client.post(f"{API}/accounts", headers=new_user, json={"bank": "cash", "name": "KZT", "kind": "cash",
                                                               "currency": "KZT", "balance": 300_000})
    assert r.status_code == 201, r.text
    return new_user


def test_every_chip_answers_without_a_model(client, account):
    listed = client.get(f"{API}/assistant", headers=account).json()
    assert listed["model"] is False and len(listed["questions"]) == 5
    for q in listed["questions"]:
        got = ask(client, account, q["id"])
        assert got["source"] == "template" and got["answer"]
    assert "₸ в день" in ask(client, account, "limit")["answer"]
    assert client.post(f"{API}/assistant/ask", headers=account, json={"question": "weather"}).status_code == 422


@pytest.fixture
def model(monkeypatch):
    """A local model that says what the test puts into `reply`."""
    said = {"reply": "", "asked": 0}

    def post(url, **kw):  # whichever adapter asks, it goes through httpx.post
        said["asked"] += 1
        said["url"] = url
        return httpx.Response(200, json={"message": {"content": said["reply"]}}, request=httpx.Request("POST", url))

    monkeypatch.setattr(settings, "ollama_url", "http://127.0.0.1:11434")
    monkeypatch.setattr(httpx, "post", post)
    return said


def test_a_retelling_is_taken_only_when_it_adds_no_number(client, account, model):
    template = ask(client, account, "limit")["answer"]  # the model said nothing
    model["reply"] = "Тратьте спокойно, но без лишнего."
    assert ask(client, account, "limit") | {"asOf": ""} == {"question": "limit", "answer": model["reply"],
                                                            "source": "model", "asOf": ""}
    model["reply"] = "Можно тратить 999 999 ₸."
    assert ask(client, account, "limit")["answer"] == template
    assert model["url"].endswith("/api/chat")


def test_the_admin_turns_the_model_off(client, account, model):
    model["reply"] = "Коротко."
    with SessionLocal() as db:
        sysvars.put(db, assistant.SWITCH, 0, None)
        db.commit()
    try:
        before = model["asked"]
        assert ask(client, account, "top")["source"] == "template" and model["asked"] == before
    finally:
        with SessionLocal() as db:
            sysvars.put(db, assistant.SWITCH, 1, None)
            db.commit()


def test_numbers_are_compared_by_value():
    assert assistant.faithful("Это 43 643 ₸ до 31 декабря", "Можно 43643 ₸ до 31 декабря, 16 дней")
    assert not assistant.faithful("Это 44 000 ₸", "Можно 43 643 ₸")
    assert not assistant.faithful("", "Можно 1 ₸")


def test_asking_is_limited_per_person(client, account, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit", True)
    codes = [client.post(f"{API}/assistant/ask", headers=account, json={"question": "limit"}).status_code
             for _ in range(22)]
    assert codes[:20] == [200] * 20 and codes[20:] == [429, 429]
