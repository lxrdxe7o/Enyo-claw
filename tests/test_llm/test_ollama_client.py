import httpx
import pytest
import respx

from app.llm.base import ProviderUnavailable
from app.llm.ollama_client import OllamaProvider


pytestmark = pytest.mark.asyncio


GEN_URL = "http://127.0.0.1:11434/api/generate"


@respx.mock
async def test_ollama_returns_text():
    respx.post(GEN_URL).respond(
        200,
        json={"response": "local-out", "done": True},
    )
    p = OllamaProvider()
    out = await p.complete("prompt", max_tokens=128, temperature=0.0)
    assert out == "local-out"


@respx.mock
async def test_ollama_500_raises_provider_unavailable():
    respx.post(GEN_URL).respond(500, json={"error": "boom"})
    p = OllamaProvider()
    with pytest.raises(ProviderUnavailable):
        await p.complete("prompt", max_tokens=10, temperature=0.0)
