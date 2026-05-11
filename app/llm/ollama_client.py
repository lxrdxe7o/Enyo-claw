from __future__ import annotations

import httpx

from app.config import get_settings
from app.llm.base import LLMProvider, ProviderUnavailable


class OllamaProvider(LLMProvider):
    name = "ollama"

    def __init__(self, model: str | None = None) -> None:
        self._settings = get_settings()
        self._model = model or self._settings.ollama_model
        self._host = self._settings.ollama_host

    async def complete(self, prompt: str, *, max_tokens: int, temperature: float) -> str:
        body = {
            "model": self._model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "num_predict": max_tokens,
                "temperature": temperature,
            },
        }
        async with httpx.AsyncClient(timeout=httpx.Timeout(120.0)) as client:
            resp = await client.post(f"{self._host}/api/generate", json=body)
        if resp.status_code >= 400:
            raise ProviderUnavailable(f"Ollama {resp.status_code}: {resp.text}")
        return resp.json().get("response", "") or ""
