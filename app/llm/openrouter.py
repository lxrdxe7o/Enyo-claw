from __future__ import annotations

import httpx

from app.config import get_settings
from app.llm.base import LLMProvider, RateLimitError, ProviderUnavailable


_BASE_URL = "https://openrouter.ai/api/v1"


class OpenRouterProvider(LLMProvider):
    name = "openrouter"

    def __init__(self, model: str | None = None) -> None:
        self._settings = get_settings()
        self._model = model or self._settings.openrouter_primary_model

    async def complete(self, prompt: str, *, max_tokens: int, temperature: float) -> str:
        headers = {
            "Authorization": f"Bearer {self._settings.openrouter_api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/openclaw",
            "X-Title": "openclaw-github-monitor",
        }
        body = {
            "model": self._model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        async with httpx.AsyncClient(timeout=httpx.Timeout(60.0)) as client:
            resp = await client.post(f"{_BASE_URL}/chat/completions", json=body, headers=headers)
        if resp.status_code == 429:
            raise RateLimitError(resp.text)
        if resp.status_code >= 500:
            raise ProviderUnavailable(f"OpenRouter {resp.status_code}: {resp.text}")
        if resp.status_code >= 400:
            raise ProviderUnavailable(f"OpenRouter {resp.status_code}: {resp.text}")
        data = resp.json()
        choices = data.get("choices") or []
        if not choices:
            raise ProviderUnavailable("OpenRouter returned no choices")
        return choices[0].get("message", {}).get("content", "") or ""
