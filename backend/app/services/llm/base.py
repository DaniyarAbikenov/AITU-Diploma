"""One interface for every language-model provider; the callers never know which one answers."""

from dataclasses import dataclass
from typing import Protocol


class LLMError(Exception):
    """The provider did not answer in time, refused, or answered something unusable."""


@dataclass(frozen=True)
class Limits:
    max_tokens: int
    timeout: float  # seconds for the whole call; the connection itself gets 1 s


@dataclass(frozen=True)
class LLMResult:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0


class LLMProvider(Protocol):
    name: str
    external: bool  # True: the text leaves the server

    def complete(self, system: str, user: str, limits: Limits) -> LLMResult: ...
