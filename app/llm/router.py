from __future__ import annotations

import asyncio
from enum import Enum
from typing import Optional

from app.config import get_settings
from app.llm.base import LLMProvider, ProviderUnavailable, RateLimitError
from app.llm.gemini import GeminiProvider
from app.llm.ollama_client import OllamaProvider
from app.llm.openrouter import OpenRouterProvider


class TaskKind(str, Enum):
    SECURITY = "security"
    BREAKING = "breaking"
    REGRESSION = "regression"
    TRIAGE = "triage"


# Per-task fallback chain — order matters.
_CHAIN: dict[TaskKind, tuple[str, ...]] = {
    TaskKind.SECURITY: ("gemini", "openrouter", "ollama"),
    TaskKind.BREAKING: ("gemini", "openrouter", "ollama"),
    TaskKind.TRIAGE: ("gemini", "openrouter_fast", "ollama"),
    TaskKind.REGRESSION: ("ollama",),  # regression log parsing stays fully local
}


class LLMRouter:
    def __init__(
        self,
        *,
        gemini: LLMProvider,
        openrouter: LLMProvider,
        ollama: LLMProvider,
        openrouter_fast: Optional[LLMProvider] = None,
        retries: Optional[int] = None,
        base_delay: Optional[float] = None,
    ) -> None:
        s = get_settings()
        self._providers: dict[str, LLMProvider] = {
            "gemini": gemini,
            "openrouter": openrouter,
            "openrouter_fast": openrouter_fast or openrouter,
            "ollama": ollama,
        }
        self._retries = retries if retries is not None else s.llm_retries
        self._base_delay = base_delay if base_delay is not None else s.llm_retry_base_seconds
        self._max_tokens = s.llm_max_tokens
        self._temperature = s.llm_temperature

    @classmethod
    def default(cls) -> "LLMRouter":
        s = get_settings()
        return cls(
            gemini=GeminiProvider(),
            openrouter=OpenRouterProvider(s.openrouter_primary_model),
            openrouter_fast=OpenRouterProvider(s.openrouter_fast_model),
            ollama=OllamaProvider(),
        )

    async def route(self, prompt: str, *, task: TaskKind) -> str:
        last_exc: Exception | None = None
        for name in _CHAIN[task]:
            provider = self._providers[name]
            for attempt in range(self._retries):
                try:
                    return await provider.complete(
                        prompt,
                        max_tokens=self._max_tokens,
                        temperature=self._temperature,
                    )
                except (RateLimitError, ProviderUnavailable) as exc:
                    last_exc = exc
                    if attempt < self._retries - 1:
                        await asyncio.sleep(self._base_delay * (2 ** attempt))
                    continue
        raise ProviderUnavailable(f"All providers exhausted for task {task.value}: {last_exc}")

    async def gemini_batch(self, prompt: str) -> str:
        """Single Gemini call used for batched 4-in-1 PR analysis."""
        provider = self._providers["gemini"]
        last_exc: Exception | None = None
        for attempt in range(self._retries):
            try:
                return await provider.complete(
                    prompt,
                    max_tokens=self._max_tokens,
                    temperature=self._temperature,
                )
            except (RateLimitError, ProviderUnavailable) as exc:
                last_exc = exc
                if attempt < self._retries - 1:
                    await asyncio.sleep(self._base_delay * (2 ** attempt))
        raise last_exc if last_exc else ProviderUnavailable("gemini exhausted")
