"""The provider adapters send the right request, read the right reply and never leak the key (services/llm)."""

import httpx
import pytest

from app.core.config import settings
from app.services import llm

LIMITS = llm.Limits(max_tokens=50, timeout=5)


@pytest.fixture
def wire(monkeypatch):
    seen = {}

    def post(url, headers=None, json=None, timeout=None):
        seen.update(url=url, headers=headers, json=json)
        return httpx.Response(200, json=seen["reply"], request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", post)
    return seen


def test_anthropic(wire, monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "k")
    wire["reply"] = {
        "content": [{"type": "text", "text": " Привет "}],
        "usage": {"input_tokens": 7, "output_tokens": 2},
    }
    got = llm.PROVIDERS["anthropic"].complete("sys", "hi", LIMITS)
    assert got == llm.LLMResult("Привет", 7, 2)
    assert wire["url"] == "https://api.anthropic.com/v1/messages" and wire["headers"]["x-api-key"] == "k"
    assert wire["json"]["max_tokens"] == 50 and wire["json"]["system"] == "sys"
    assert wire["json"]["thinking"] == {"type": "disabled"}
    assert not {"temperature", "top_p", "top_k"} & wire["json"].keys()  # Haiku 5.5 takes none of them


def test_openai_compat(wire, monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "k")
    wire["reply"] = {"choices": [{"message": {"content": "ok"}}], "usage": {"prompt_tokens": 3, "completion_tokens": 1}}
    assert llm.PROVIDERS["openai_compat"].complete("sys", "hi", LIMITS).text == "ok"
    assert wire["json"]["max_completion_tokens"] == 50 and wire["headers"]["Authorization"] == "Bearer k"
    monkeypatch.setattr(settings, "llm_base_url", "http://vllm:8000/v1")
    llm.PROVIDERS["openai_compat"].complete("sys", "hi", LIMITS)
    assert wire["json"]["max_tokens"] == 50 and wire["url"] == "http://vllm:8000/v1/chat/completions"


def test_an_unusable_reply_is_an_error_without_the_key(wire, monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "secret-key")
    wire["reply"] = {"nothing": 1}
    with pytest.raises(llm.LLMError) as e:
        llm.PROVIDERS["anthropic"].complete("s", "u", LIMITS)
    assert "secret-key" not in str(e.value)


def test_a_provider_is_used_only_when_complete(monkeypatch):
    for name, key in (("anthropic", ""), ("openai_compat", ""), ("ollama", "")):
        monkeypatch.setattr(settings, "llm_provider", name)
        monkeypatch.setattr(settings, "llm_api_key", key)
        monkeypatch.setattr(settings, "ollama_url", "")
        assert llm.configured() is None
    monkeypatch.setattr(settings, "llm_api_key", "k")
    monkeypatch.setattr(settings, "llm_provider", "anthropic")
    assert llm.configured().external is True
    monkeypatch.setattr(settings, "llm_provider", "")
    monkeypatch.setattr(settings, "ollama_url", "http://127.0.0.1:11434")
    assert llm.configured().name == "ollama" and llm.configured().external is False


def test_a_huge_prompt_is_refused_before_it_is_sent(wire, monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "k")
    for name in ("anthropic", "openai_compat"):
        with pytest.raises(llm.LLMError):
            llm.PROVIDERS[name].complete("s", "x" * 50_000, LIMITS)
    assert "url" not in wire
