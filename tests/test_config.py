from app.config import Settings, get_settings


def test_settings_loads_from_env(monkeypatch):
    get_settings.cache_clear()
    monkeypatch.setenv("GEMINI_API_KEY", "my-gemini")
    monkeypatch.setenv("OPENROUTER_API_KEY", "my-openrouter")
    monkeypatch.setenv("GITHUB_WEBHOOK_SECRET", "my-secret")
    monkeypatch.setenv("GH_TOKEN", "my-gh")
    monkeypatch.setenv("WEBHOOK_PORT", "8000")
    monkeypatch.setenv("LLM_MAX_TOKENS", "4096")
    monkeypatch.setenv("LLM_TEMPERATURE", "0.1")
    monkeypatch.setenv("LLM_RETRIES", "3")
    monkeypatch.setenv("LLM_RETRY_BASE_SECONDS", "0")
    monkeypatch.setenv("DEDUP_TTL_SECONDS", "86400")

    s = get_settings()

    assert s.gemini_api_key == "my-gemini"
    assert s.openrouter_api_key == "my-openrouter"
    assert s.github_webhook_secret == "my-secret"
    assert s.gh_token == "my-gh"
    assert s.webhook_port == 8000
    assert s.llm_max_tokens == 4096
    assert s.llm_temperature == 0.1
    assert s.llm_retries == 3
    assert s.dedup_ttl_seconds == 86400


def test_settings_get_settings_is_cached(monkeypatch):
    get_settings.cache_clear()
    monkeypatch.setenv("GEMINI_API_KEY", "v1")
    a = get_settings()
    monkeypatch.setenv("GEMINI_API_KEY", "v2")
    b = get_settings()
    assert a is b  # cached
