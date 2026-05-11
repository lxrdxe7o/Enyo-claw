import pytest

from app.llm.base import RateLimitError, ProviderUnavailable
from app.llm.router import LLMRouter, TaskKind


pytestmark = pytest.mark.asyncio


class _Recording:
    def __init__(self, name: str, behavior):
        self.name = name
        self._behavior = behavior
        self.calls = 0

    async def complete(self, prompt, *, max_tokens, temperature):
        self.calls += 1
        return await self._behavior(prompt)


async def _ok(text):
    async def _f(_):
        return text
    return _f


async def _rate_limit():
    async def _f(_):
        raise RateLimitError("429")
    return _f


async def _unavail():
    async def _f(_):
        raise ProviderUnavailable("500")
    return _f


async def test_router_uses_gemini_first_for_security():
    gemini = _Recording("gemini", await _ok("g"))
    openrouter = _Recording("openrouter", await _ok("o"))
    ollama = _Recording("ollama", await _ok("l"))
    router = LLMRouter(gemini=gemini, openrouter=openrouter, ollama=ollama, retries=1, base_delay=0)

    out = await router.route("p", task=TaskKind.SECURITY)

    assert out == "g"
    assert gemini.calls == 1
    assert openrouter.calls == 0
    assert ollama.calls == 0


async def test_router_falls_through_on_rate_limit():
    gemini = _Recording("gemini", await _rate_limit())
    openrouter = _Recording("openrouter", await _rate_limit())
    ollama = _Recording("ollama", await _ok("l"))
    router = LLMRouter(gemini=gemini, openrouter=openrouter, ollama=ollama, retries=1, base_delay=0)

    out = await router.route("p", task=TaskKind.SECURITY)

    assert out == "l"
    assert gemini.calls >= 1
    assert openrouter.calls >= 1
    assert ollama.calls == 1


async def test_router_breaking_uses_gemini_then_openrouter_then_ollama():
    gemini = _Recording("gemini", await _rate_limit())
    openrouter = _Recording("openrouter", await _ok("o"))
    ollama = _Recording("ollama", await _ok("l"))
    router = LLMRouter(gemini=gemini, openrouter=openrouter, ollama=ollama, retries=1, base_delay=0)

    out = await router.route("p", task=TaskKind.BREAKING)

    assert out == "o"


async def test_router_regression_skips_gemini():
    gemini = _Recording("gemini", await _ok("g"))
    openrouter = _Recording("openrouter", await _ok("o"))
    ollama = _Recording("ollama", await _ok("l"))
    router = LLMRouter(gemini=gemini, openrouter=openrouter, ollama=ollama, retries=1, base_delay=0)

    out = await router.route("p", task=TaskKind.REGRESSION)

    assert out == "l"  # regression goes straight to Ollama
    assert gemini.calls == 0
    assert openrouter.calls == 0


async def test_router_triage_tries_fast_openrouter_then_ollama():
    gemini = _Recording("gemini", await _ok("g"))
    openrouter = _Recording("openrouter", await _rate_limit())
    ollama = _Recording("ollama", await _ok("l"))
    router = LLMRouter(gemini=gemini, openrouter=openrouter, ollama=ollama, retries=1, base_delay=0)

    out = await router.route("p", task=TaskKind.TRIAGE)

    assert out == "g"  # triage first tries gemini, succeeds


async def test_router_retries_3x_before_falling_through():
    gemini = _Recording("gemini", await _rate_limit())
    openrouter = _Recording("openrouter", await _unavail())
    ollama = _Recording("ollama", await _ok("l"))
    router = LLMRouter(gemini=gemini, openrouter=openrouter, ollama=ollama, retries=3, base_delay=0)

    out = await router.route("p", task=TaskKind.SECURITY)

    assert out == "l"
    assert gemini.calls == 3
    assert openrouter.calls == 3
    assert ollama.calls == 1
