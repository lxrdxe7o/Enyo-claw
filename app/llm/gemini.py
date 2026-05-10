from __future__ import annotations

import asyncio
from typing import Any

import google.generativeai as genai
from google.api_core import exceptions as gax_exceptions

from app.config import get_settings
from app.llm.base import LLMProvider, RateLimitError, ProviderUnavailable


def _fake_rate_limit_exception() -> Exception:
    """Helper used in tests to raise a 429-equivalent without hitting Google."""
    return gax_exceptions.ResourceExhausted("rate limited")


def _make_model(settings) -> Any:
    genai.configure(api_key=settings.gemini_api_key)
    return genai.GenerativeModel(settings.gemini_model)


class GeminiProvider(LLMProvider):
    name = "gemini"

    def __init__(self) -> None:
        self._settings = get_settings()
        self._model = _make_model(self._settings)

    async def complete(self, prompt: str, *, max_tokens: int, temperature: float) -> str:
        loop = asyncio.get_running_loop()

        def _call() -> str:
            try:
                resp = self._model.generate_content(
                    prompt,
                    generation_config={
                        "temperature": temperature,
                        "max_output_tokens": max_tokens,
                    },
                )
            except gax_exceptions.ResourceExhausted as exc:
                raise RateLimitError(str(exc)) from exc
            except gax_exceptions.GoogleAPIError as exc:
                raise ProviderUnavailable(str(exc)) from exc
            return getattr(resp, "text", "") or ""

        return await loop.run_in_executor(None, _call)
