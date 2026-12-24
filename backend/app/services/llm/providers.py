"""The adapters: a local Ollama, Anthropic, and any OpenAI-compatible endpoint (GPT mini, OpenRouter, vLLM).

The key is read from the environment only; it is never logged and never stored in the database."""

import httpx

from app.core.config import settings
from app.services.llm.base import Limits, LLMError, LLMProvider, LLMResult

MAX_PROMPT_CHARS = 40_000  # about 15 000 tokens: far below the size where a provider charges a higher price per token


def _check_size(system: str, user: str) -> None:
    if len(system) + len(user) > MAX_PROMPT_CHARS:
        raise LLMError("prompt too long")


def _timeout(limits: Limits) -> httpx.Timeout:
    return httpx.Timeout(limits.timeout, connect=1)


def _post(url: str, headers: dict, body: dict, limits: Limits) -> dict:
    try:
        r = httpx.post(url, headers=headers, json=body, timeout=_timeout(limits))
        r.raise_for_status()
        return r.json()
    except (httpx.HTTPError, ValueError) as e:
        raise LLMError(type(e).__name__) from e  # the class only: the text may carry the address or the key


class Ollama:
    name, external = "ollama", False

    def complete(self, system: str, user: str, limits: Limits) -> LLMResult:
        data = _post(
            f"{settings.ollama_url.rstrip('/')}/api/chat",
            {},
            {
                "model": settings.llm_model or settings.ollama_model,
                "stream": False,
                "think": False,
                "options": {"temperature": 0.2, "num_predict": limits.max_tokens},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            },
            limits,
        )
        try:
            return LLMResult(
                str(data["message"]["content"]).strip(), data.get("prompt_eval_count", 0), data.get("eval_count", 0)
            )
        except (KeyError, TypeError) as e:
            raise LLMError("bad reply") from e


class Anthropic:
    name, external = "anthropic", True

    def complete(self, system: str, user: str, limits: Limits) -> LLMResult:
        _check_size(system, user)
        base = (settings.llm_base_url or "https://api.anthropic.com").rstrip("/")
        data = _post(
            f"{base}/v1/messages",
            {"x-api-key": settings.llm_api_key, "anthropic-version": "2023-06-01"},
            {
                "model": settings.llm_model or "claude-haiku-5-5",
                "max_tokens": limits.max_tokens,
                # no temperature, top_p or top_k: Claude Haiku 5.5 takes none of them. Its thinking is on unless
                # switched off and is paid as output inside max_tokens: a short answer must not lose tokens to it
                "thinking": {"type": "disabled"},
                "system": system,
                "messages": [{"role": "user", "content": user}],
            },
            limits,
        )
        try:
            text = "".join(b["text"] for b in data["content"] if b.get("type") == "text").strip()
            use = data.get("usage", {})
            return LLMResult(text, use.get("input_tokens", 0), use.get("output_tokens", 0))
        except (KeyError, TypeError) as e:
            raise LLMError("bad reply") from e


class OpenAICompat:
    name, external = "openai_compat", True

    def complete(self, system: str, user: str, limits: Limits) -> LLMResult:
        _check_size(system, user)
        base = (settings.llm_base_url or "https://api.openai.com/v1").rstrip("/")
        cap = "max_completion_tokens" if "api.openai.com" in base else "max_tokens"
        data = _post(
            f"{base}/chat/completions",
            {"Authorization": f"Bearer {settings.llm_api_key}"},
            {
                "model": settings.llm_model or "gpt-5-mini",
                cap: limits.max_tokens,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            },
            limits,
        )
        try:
            use = data.get("usage", {})
            return LLMResult(
                str(data["choices"][0]["message"]["content"]).strip(),
                use.get("prompt_tokens", 0),
                use.get("completion_tokens", 0),
            )
        except (KeyError, IndexError, TypeError) as e:
            raise LLMError("bad reply") from e


PROVIDERS: dict[str, LLMProvider] = {p.name: p for p in (Ollama(), Anthropic(), OpenAICompat())}


def configured() -> LLMProvider | None:
    """The provider the environment asks for; None when it is not complete (no address, no key)."""
    name = settings.llm_provider or ("ollama" if settings.ollama_url else "")
    p = PROVIDERS.get(name)
    if p is None or (p.name == "ollama" and not settings.ollama_url) or (p.external and not settings.llm_api_key):
        return None
    return p
