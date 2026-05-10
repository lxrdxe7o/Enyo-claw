import json

import httpx
import pytest
import respx

from app.llm.base import RateLimitError, ProviderUnavailable
from app.llm.openrouter import OpenRouterProvider


pytestmark = pytest.mark.asyncio


CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"


@respx.mock
async def test_openrouter_returns_message_content():
    respx.post(CHAT_URL).respond(
        200,
        json={"choices": [{"message": {"content": "hi"}}]},
    )
    p = OpenRouterProvider(model="qwen/qwen3-235b-a22b:free")
    out = await p.complete("prompt", max_tokens=10, temperature=0.0)
    assert out == "hi"


@respx.mock
async def test_openrouter_429_raises_rate_limit():
    respx.post(CHAT_URL).respond(429, json={"error": "rate limited"})
    p = OpenRouterProvider(model="qwen/qwen3-235b-a22b:free")
    with pytest.raises(RateLimitError):
        await p.complete("p", max_tokens=10, temperature=0.0)


@respx.mock
async def test_openrouter_500_raises_provider_unavailable():
    respx.post(CHAT_URL).respond(500, json={"error": "server"})
    p = OpenRouterProvider(model="qwen/qwen3-235b-a22b:free")
    with pytest.raises(ProviderUnavailable):
        await p.complete("p", max_tokens=10, temperature=0.0)
