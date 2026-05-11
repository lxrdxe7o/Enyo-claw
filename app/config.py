from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import os

from dotenv import load_dotenv


_OPENCLAW_DOTENV = os.path.expanduser("~/.openclaw/.env")


@dataclass(frozen=True)
class Settings:
    gemini_api_key: str
    openrouter_api_key: str
    github_webhook_secret: str
    gh_token: str

    openclaw_gateway_url: str
    webhook_host: str
    webhook_port: int

    sqlite_path: str
    dedup_ttl_seconds: int

    ollama_host: str
    ollama_model: str

    gemini_model: str
    openrouter_primary_model: str
    openrouter_fast_model: str

    llm_max_tokens: int
    llm_temperature: float
    llm_retries: int
    llm_retry_base_seconds: float


def _require(key: str) -> str:
    value = os.environ.get(key)
    if not value:
        raise RuntimeError(f"Missing required env var: {key}")
    return value


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    if os.path.exists(_OPENCLAW_DOTENV):
        load_dotenv(_OPENCLAW_DOTENV, override=False)
    return Settings(
        gemini_api_key=_require("GEMINI_API_KEY"),
        openrouter_api_key=_require("OPENROUTER_API_KEY"),
        github_webhook_secret=_require("GITHUB_WEBHOOK_SECRET"),
        gh_token=_require("GH_TOKEN"),
        openclaw_gateway_url=os.environ.get("OPENCLAW_GATEWAY_URL", "http://127.0.0.1:18789"),
        webhook_host=os.environ.get("WEBHOOK_HOST", "127.0.0.1"),
        webhook_port=int(os.environ.get("WEBHOOK_PORT", "8000")),
        sqlite_path=os.environ.get("SQLITE_PATH", os.path.expanduser("~/.openclaw/state.db")),
        dedup_ttl_seconds=int(os.environ.get("DEDUP_TTL_SECONDS", "86400")),
        ollama_host=os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434"),
        ollama_model=os.environ.get("OLLAMA_MODEL", "qwen2.5-coder:7b"),
        gemini_model=os.environ.get("GEMINI_MODEL", "gemini-2.5-flash"),
        openrouter_primary_model=os.environ.get(
            "OPENROUTER_PRIMARY_MODEL", "qwen/qwen3-235b-a22b:free"
        ),
        openrouter_fast_model=os.environ.get(
            "OPENROUTER_FAST_MODEL", "meta-llama/llama-4-maverick:free"
        ),
        llm_max_tokens=int(os.environ.get("LLM_MAX_TOKENS", "4096")),
        llm_temperature=float(os.environ.get("LLM_TEMPERATURE", "0.1")),
        llm_retries=int(os.environ.get("LLM_RETRIES", "3")),
        llm_retry_base_seconds=float(os.environ.get("LLM_RETRY_BASE_SECONDS", "5")),
    )
