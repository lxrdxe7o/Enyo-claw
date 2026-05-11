import pytest

from app.llm.base import RateLimitError
from app.llm import gemini as gemini_mod


pytestmark = pytest.mark.asyncio


class _FakeResponse:
    def __init__(self, text: str) -> None:
        self.text = text


class _FakeModel:
    def __init__(self, *, raise_status: int | None = None, text: str = "ok"):
        self.raise_status = raise_status
        self.text = text
        self.last_kwargs: dict | None = None

    def generate_content(self, prompt, generation_config=None, **kwargs):
        self.last_kwargs = {"prompt": prompt, "config": generation_config}
        if self.raise_status == 429:
            raise gemini_mod._fake_rate_limit_exception()
        if self.raise_status == 500:
            raise RuntimeError("boom")
        return _FakeResponse(self.text)


async def test_complete_returns_text(monkeypatch):
    fake = _FakeModel(text="hello world")
    monkeypatch.setattr(gemini_mod, "_make_model", lambda settings: fake)

    provider = gemini_mod.GeminiProvider()
    out = await provider.complete("prompt", max_tokens=4096, temperature=0.1)

    assert out == "hello world"
    assert fake.last_kwargs["prompt"] == "prompt"


async def test_complete_raises_rate_limit_on_429(monkeypatch):
    fake = _FakeModel(raise_status=429)
    monkeypatch.setattr(gemini_mod, "_make_model", lambda settings: fake)

    provider = gemini_mod.GeminiProvider()
    with pytest.raises(RateLimitError):
        await provider.complete("p", max_tokens=10, temperature=0.0)
