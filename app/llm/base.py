from __future__ import annotations

from typing import Protocol


class RateLimitError(Exception):
    """Raised when an LLM provider returns 429 or quota-exceeded."""


class ProviderUnavailable(Exception):
    """Raised when an LLM provider is reachable but returns an irrecoverable error."""


class LLMProvider(Protocol):
    name: str

    async def complete(self, prompt: str, *, max_tokens: int, temperature: float) -> str:
        ...
