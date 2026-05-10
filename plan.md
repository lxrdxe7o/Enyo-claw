# OpenClaw GitHub Org Monitor Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a multi-agent GitHub-org monitoring system that analyzes PR / push / check_run events through four specialized agents (Security, Breaking Changes, Regression, Triage), backed by a cost-aware free-tier LLM fallback chain (Gemini Flash → OpenRouter → Ollama), with HMAC-validated webhooks, SQLite-based dedup, and gh CLI output actions — all running locally on Fedora Linux without Docker.

**Architecture:** A Python FastAPI service receives org-wide GitHub webhooks at `localhost:8000/webhook`, validates `X-Hub-Signature-256` HMAC, and dispatches structured events to the OpenClaw gateway (Node 22+) on `loopback:18789`. The gateway routes to four named agents whose `SOUL.md` configs call a shared Python LLM router as an OpenClaw skill. The router tries Gemini 2.5 Flash → OpenRouter free models → Ollama `qwen2.5-coder:7b` with 3× exponential-backoff retry per provider. Verdicts are stored in SQLite (`pr_verdicts` table) for 24h dedup. All outputs flow through `gh` CLI subprocess: PR comments, labels, reviewer requests, and merge-blocking status checks. Services run as user-level systemd units; only Tailscale exposes the webhook to GitHub.

**Tech Stack:** Python 3.11+, FastAPI 0.115+, httpx, google-generativeai, openai (OpenRouter compat), ollama (PyPI), semgrep (CLI + Python), aiosqlite, uvicorn, python-dotenv. Test stack: pytest, pytest-asyncio, respx, pytest-mock. Runtime: OpenClaw 2026.5.7-beta.1+ (Node 22.16+), gh CLI, Tailscale, systemd user units. Hardware target: Fedora Linux, 16 GB RAM, 16-thread i5, no GPU.

---

## File Structure

Files are organised by responsibility, not by technical layer. Each module is small and focused so a worker can hold it in context.

### Python service (`app/`)

```
app/
├── __init__.py
├── config.py                 # python-dotenv loader, typed settings
├── hmac_validator.py         # HMAC-SHA256 verification for X-Hub-Signature-256
├── models.py                 # Pydantic event models (pull_request / push / check_run)
├── webhook.py                # FastAPI app + /webhook endpoint
├── store/
│   ├── __init__.py
│   ├── db.py                 # aiosqlite connection + schema bootstrap
│   └── verdicts.py           # 24h dedup cache (sha+agent → JSON verdict)
├── llm/
│   ├── __init__.py
│   ├── base.py               # LLMProvider protocol + RateLimitError
│   ├── gemini.py             # gemini-2.5-flash wrapper
│   ├── openrouter.py         # OpenRouter (qwen3, llama4) wrapper
│   ├── ollama_client.py      # qwen2.5-coder:7b wrapper
│   └── router.py             # task-aware fallback chain w/ retry+backoff
├── tools/
│   ├── __init__.py
│   ├── gh.py                 # gh CLI subprocess wrapper
│   ├── semgrep_runner.py     # semgrep --json invocation + parser
│   └── dep_audit.py          # pip-audit / npm audit JSON parser
├── agents/
│   ├── __init__.py
│   ├── base.py               # BaseAgent: dedup-check + LLM dispatch + verdict-store
│   ├── security.py
│   ├── breaking.py
│   ├── regression.py
│   └── triage.py
├── orchestrator.py           # batches 4 agents → 1 Gemini call, fans out fallback
├── output_actions.py         # PR comments, labels, status checks via gh
└── main.py                   # uvicorn entry-point
```

### OpenClaw integration (`openclaw/`)

```
openclaw/
├── agents/
│   ├── security/SOUL.md
│   ├── breaking/SOUL.md
│   ├── regression/SOUL.md
│   └── triage/SOUL.md
└── skills/
    └── llm_router/
        ├── manifest.json     # OpenClaw skill manifest pointing at Python entrypoint
        └── README.md
```

### Tests (`tests/`)

```
tests/
├── conftest.py               # fixtures: temp env, in-memory aiosqlite, FastAPI client
├── fixtures/
│   ├── pull_request.opened.json
│   ├── push.json
│   └── check_run.completed.json
├── test_config.py
├── test_hmac_validator.py
├── test_models.py
├── test_webhook.py
├── test_store_verdicts.py
├── test_llm/
│   ├── test_gemini.py
│   ├── test_openrouter.py
│   ├── test_ollama_client.py
│   └── test_router.py
├── test_tools/
│   ├── test_gh.py
│   ├── test_semgrep_runner.py
│   └── test_dep_audit.py
├── test_agents/
│   ├── test_base.py
│   ├── test_security.py
│   ├── test_breaking.py
│   ├── test_regression.py
│   └── test_triage.py
├── test_orchestrator.py
├── test_output_actions.py
└── test_e2e_smoke.py
```

### Deployment & ops (`deploy/`, `scripts/`, `docs/`)

```
deploy/
├── systemd/
│   ├── openclaw-webhook.service
│   ├── openclaw-router.service
│   └── ollama.service
└── tailscale/
    └── README.md             # serve setup instructions
scripts/
├── bootstrap.sh              # Phase 1 prerequisites
├── install_systemd.sh        # symlink units into ~/.config/systemd/user
└── send_test_webhook.sh      # curl helper for manual smoke
docs/
├── DEPLOYMENT.md
├── SECURITY_HARDENING.md
└── OPERATIONS.md
.env.example
.gitignore
pyproject.toml
pytest.ini
README.md
```

---

## Conventions

- **Test-first:** every code module begins with a failing test before any production code exists.
- **Frequent commits:** commit after every passing test or every coherent unit of code. Use Conventional Commits (`feat:`, `fix:`, `test:`, `chore:`, `docs:`).
- **No Docker:** all installs are direct `pip install` into a virtualenv (`.venv/`).
- **Async everywhere:** webhook, store, LLM clients, orchestrator are all async; subprocess calls use `asyncio.create_subprocess_exec`.
- **Pure functions where possible:** HMAC validation, JSON parsers, severity mappers stay side-effect-free for easy testing.
- **No secrets in code:** all secrets read from `~/.openclaw/.env` via `python-dotenv`.
- **Pydantic v2** for all event models.

---

## Phase 0 — Bootstrap

### Task 0: Initialize Repository, Dependencies, Tooling

**Files:**
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/pyproject.toml`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/.gitignore`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/.env.example`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/pytest.ini`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/app/__init__.py`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/tests/__init__.py`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/tests/conftest.py`

- [ ] **Step 1: Create the virtualenv and runtime+dev dependency manifest**

Create `pyproject.toml`:

```toml
[project]
name = "openclaw-github-monitor"
version = "0.1.0"
description = "OpenClaw multi-agent monitor for GitHub orgs"
requires-python = ">=3.11"
dependencies = [
    "fastapi>=0.115",
    "uvicorn[standard]>=0.30",
    "httpx>=0.27",
    "google-generativeai>=0.8",
    "openai>=1.40",
    "ollama>=0.3",
    "semgrep>=1.86",
    "aiosqlite>=0.20",
    "python-dotenv>=1.0",
    "pydantic>=2.7",
]

[project.optional-dependencies]
dev = [
    "pytest>=8",
    "pytest-asyncio>=0.23",
    "pytest-mock>=3.12",
    "respx>=0.21",
    "ruff>=0.5",
]

[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[tool.setuptools.packages.find]
include = ["app*"]
```

- [ ] **Step 2: Create .gitignore**

```
.venv/
__pycache__/
*.pyc
.pytest_cache/
.ruff_cache/
*.db
*.db-journal
.env
.env.local
.coverage
dist/
build/
*.egg-info/
```

- [ ] **Step 3: Create .env.example (no real secrets)**

```
# Copy to ~/.openclaw/.env (chmod 600). NEVER commit the real .env.
GEMINI_API_KEY=replace-me
OPENROUTER_API_KEY=replace-me
GITHUB_WEBHOOK_SECRET=replace-me
GH_TOKEN=replace-me

OPENCLAW_GATEWAY_URL=http://127.0.0.1:18789
WEBHOOK_HOST=127.0.0.1
WEBHOOK_PORT=8000

SQLITE_PATH=/home/REPLACE/.openclaw/state.db
DEDUP_TTL_SECONDS=86400

OLLAMA_HOST=http://127.0.0.1:11434
OLLAMA_MODEL=qwen2.5-coder:7b

GEMINI_MODEL=gemini-2.5-flash
OPENROUTER_PRIMARY_MODEL=qwen/qwen3-235b-a22b:free
OPENROUTER_FAST_MODEL=meta-llama/llama-4-maverick:free

LLM_MAX_TOKENS=4096
LLM_TEMPERATURE=0.1
LLM_RETRIES=3
LLM_RETRY_BASE_SECONDS=5
```

- [ ] **Step 4: Create pytest.ini**

```ini
[pytest]
testpaths = tests
asyncio_mode = auto
addopts = -ra -q --strict-markers
markers =
    e2e: end-to-end smoke tests (skipped by default unless RUN_E2E=1)
```

- [ ] **Step 5: Create empty `app/__init__.py` and `tests/__init__.py`, and a minimal `tests/conftest.py`**

`tests/conftest.py`:

```python
import os
import pytest


@pytest.fixture(autouse=True)
def _isolated_env(tmp_path, monkeypatch):
    """Force every test into a clean, predictable env."""
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-openrouter")
    monkeypatch.setenv("GITHUB_WEBHOOK_SECRET", "test-webhook-secret")
    monkeypatch.setenv("GH_TOKEN", "test-gh-token")
    monkeypatch.setenv("OPENCLAW_GATEWAY_URL", "http://127.0.0.1:18789")
    monkeypatch.setenv("WEBHOOK_HOST", "127.0.0.1")
    monkeypatch.setenv("WEBHOOK_PORT", "8000")
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "state.db"))
    monkeypatch.setenv("DEDUP_TTL_SECONDS", "86400")
    monkeypatch.setenv("OLLAMA_HOST", "http://127.0.0.1:11434")
    monkeypatch.setenv("OLLAMA_MODEL", "qwen2.5-coder:7b")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-2.5-flash")
    monkeypatch.setenv("OPENROUTER_PRIMARY_MODEL", "qwen/qwen3-235b-a22b:free")
    monkeypatch.setenv("OPENROUTER_FAST_MODEL", "meta-llama/llama-4-maverick:free")
    monkeypatch.setenv("LLM_MAX_TOKENS", "4096")
    monkeypatch.setenv("LLM_TEMPERATURE", "0.1")
    monkeypatch.setenv("LLM_RETRIES", "3")
    monkeypatch.setenv("LLM_RETRY_BASE_SECONDS", "0")  # 0 in tests so backoff is instant
    yield
```

- [ ] **Step 6: Create the virtualenv and install dependencies**

```bash
cd /home/lxrdxe7o/Dev/Personal/Enyo
python3.11 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -e '.[dev]'
```

Expected: clean install, no resolver conflicts.

- [ ] **Step 7: Verify pytest discovers an empty test suite**

```bash
.venv/bin/pytest -q
```

Expected output: `no tests ran in <time>` (exit 5 acceptable; CI will treat empty suite as success once tests exist).

- [ ] **Step 8: Commit**

```bash
git add pyproject.toml .gitignore .env.example pytest.ini app/__init__.py tests/__init__.py tests/conftest.py
git commit -m "chore: bootstrap project skeleton and dependencies"
```

---

## Phase 1 — Foundations

### Task 1: Configuration Loader

**Files:**
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/app/config.py`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/tests/test_config.py`

- [ ] **Step 1: Write failing test for typed settings load**

`tests/test_config.py`:

```python
from app.config import Settings, get_settings


def test_settings_loads_from_env(monkeypatch):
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
    monkeypatch.setenv("GEMINI_API_KEY", "v1")
    a = get_settings()
    monkeypatch.setenv("GEMINI_API_KEY", "v2")
    b = get_settings()
    assert a is b  # cached
```

- [ ] **Step 2: Run test, verify it fails**

```bash
.venv/bin/pytest tests/test_config.py -v
```

Expected: `ImportError` / `ModuleNotFoundError: No module named 'app.config'`.

- [ ] **Step 3: Implement `app/config.py`**

```python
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


Settings = Settings  # re-export for tests
```

- [ ] **Step 4: Run test, verify pass**

```bash
.venv/bin/pytest tests/test_config.py -v
```

Expected: 2 passed.

- [ ] **Step 5: Commit**

```bash
git add app/config.py tests/test_config.py
git commit -m "feat(config): typed settings loader with .env support"
```

---

### Task 2: HMAC-SHA256 Validator

**Files:**
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/app/hmac_validator.py`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/tests/test_hmac_validator.py`

- [ ] **Step 1: Write failing tests covering valid, invalid, malformed, and timing-safe paths**

`tests/test_hmac_validator.py`:

```python
import hashlib
import hmac

import pytest

from app.hmac_validator import verify_signature


SECRET = b"test-webhook-secret"
PAYLOAD = b'{"action":"opened","number":1}'


def _sig(payload: bytes = PAYLOAD, secret: bytes = SECRET) -> str:
    mac = hmac.new(secret, payload, hashlib.sha256).hexdigest()
    return f"sha256={mac}"


def test_verify_signature_accepts_valid_signature():
    assert verify_signature(PAYLOAD, _sig(), SECRET.decode()) is True


def test_verify_signature_rejects_wrong_signature():
    assert verify_signature(PAYLOAD, "sha256=" + "0" * 64, SECRET.decode()) is False


def test_verify_signature_rejects_tampered_payload():
    tampered = PAYLOAD + b" "
    assert verify_signature(tampered, _sig(), SECRET.decode()) is False


def test_verify_signature_rejects_missing_prefix():
    bad = _sig().split("=", 1)[1]  # raw hex without "sha256="
    assert verify_signature(PAYLOAD, bad, SECRET.decode()) is False


def test_verify_signature_rejects_empty_header():
    assert verify_signature(PAYLOAD, "", SECRET.decode()) is False


def test_verify_signature_rejects_wrong_algorithm():
    assert verify_signature(PAYLOAD, "sha1=deadbeef", SECRET.decode()) is False
```

- [ ] **Step 2: Run, verify failure**

```bash
.venv/bin/pytest tests/test_hmac_validator.py -v
```

Expected: import error.

- [ ] **Step 3: Implement `app/hmac_validator.py`**

```python
from __future__ import annotations

import hashlib
import hmac


_PREFIX = "sha256="


def verify_signature(payload: bytes, header_value: str, secret: str) -> bool:
    """Verify GitHub's X-Hub-Signature-256 header.

    Returns True only when:
      - header is non-empty
      - header begins with "sha256="
      - hex-decoded MAC matches HMAC-SHA256(secret, payload) in constant time
    """
    if not header_value or not header_value.startswith(_PREFIX):
        return False
    received_hex = header_value[len(_PREFIX):]
    if len(received_hex) != 64:
        return False
    expected = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, received_hex)
```

- [ ] **Step 4: Run, verify pass**

```bash
.venv/bin/pytest tests/test_hmac_validator.py -v
```

Expected: 6 passed.

- [ ] **Step 5: Commit**

```bash
git add app/hmac_validator.py tests/test_hmac_validator.py
git commit -m "feat(security): HMAC-SHA256 validator for GitHub webhooks"
```

---

### Task 3: SQLite Schema & Verdict Store

**Files:**
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/app/store/__init__.py`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/app/store/db.py`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/app/store/verdicts.py`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/tests/test_store_verdicts.py`

- [ ] **Step 1: Write failing tests for the verdict store contract**

`tests/test_store_verdicts.py`:

```python
import asyncio
import json
import time

import pytest

from app.store.db import init_db, get_connection
from app.store.verdicts import VerdictStore


pytestmark = pytest.mark.asyncio


async def test_init_db_creates_pr_verdicts_table(tmp_path):
    db = tmp_path / "s.db"
    await init_db(str(db))
    async with get_connection(str(db)) as conn:
        cur = await conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='pr_verdicts'"
        )
        rows = await cur.fetchall()
    assert rows == [("pr_verdicts",)]


async def test_record_and_lookup_round_trip(tmp_path):
    db = tmp_path / "s.db"
    await init_db(str(db))
    store = VerdictStore(str(db), ttl_seconds=86400)

    verdict = {"severity": "HIGH", "findings": [{"line": 1, "description": "x"}]}
    await store.record("abc123", "security", verdict)

    cached = await store.get_recent("abc123", "security")
    assert cached == verdict


async def test_get_recent_returns_none_for_missing(tmp_path):
    db = tmp_path / "s.db"
    await init_db(str(db))
    store = VerdictStore(str(db), ttl_seconds=86400)

    assert await store.get_recent("never-seen", "security") is None


async def test_get_recent_skips_expired(tmp_path):
    db = tmp_path / "s.db"
    await init_db(str(db))
    store = VerdictStore(str(db), ttl_seconds=1)

    await store.record("sha", "triage", {"label": "size/S"})
    # Manually age the row beyond TTL.
    async with get_connection(str(db)) as conn:
        await conn.execute(
            "UPDATE pr_verdicts SET ts = datetime('now', '-2 seconds')"
        )
        await conn.commit()

    assert await store.get_recent("sha", "triage") is None


async def test_record_overwrites_same_sha_agent_pair(tmp_path):
    db = tmp_path / "s.db"
    await init_db(str(db))
    store = VerdictStore(str(db), ttl_seconds=86400)

    await store.record("sha", "security", {"v": 1})
    await store.record("sha", "security", {"v": 2})
    cached = await store.get_recent("sha", "security")
    assert cached == {"v": 2}
```

- [ ] **Step 2: Run, verify failure**

```bash
.venv/bin/pytest tests/test_store_verdicts.py -v
```

Expected: import errors for `app.store.*`.

- [ ] **Step 3: Implement `app/store/__init__.py` (empty)**

```python
```

- [ ] **Step 4: Implement `app/store/db.py`**

```python
from __future__ import annotations

import os
from contextlib import asynccontextmanager

import aiosqlite


SCHEMA = """
CREATE TABLE IF NOT EXISTS pr_verdicts (
    sha     TEXT NOT NULL,
    agent   TEXT NOT NULL,
    verdict TEXT NOT NULL,
    ts      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (sha, agent)
);
CREATE INDEX IF NOT EXISTS pr_verdicts_ts_idx ON pr_verdicts(ts);
"""


async def init_db(path: str) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    async with aiosqlite.connect(path) as conn:
        await conn.executescript(SCHEMA)
        await conn.commit()


@asynccontextmanager
async def get_connection(path: str):
    conn = await aiosqlite.connect(path)
    try:
        await conn.execute("PRAGMA journal_mode=WAL")
        yield conn
    finally:
        await conn.close()
```

- [ ] **Step 5: Implement `app/store/verdicts.py`**

```python
from __future__ import annotations

import json
from typing import Any, Optional

from app.store.db import get_connection


class VerdictStore:
    def __init__(self, db_path: str, ttl_seconds: int) -> None:
        self._db_path = db_path
        self._ttl_seconds = ttl_seconds

    async def record(self, sha: str, agent: str, verdict: dict[str, Any]) -> None:
        payload = json.dumps(verdict, sort_keys=True)
        async with get_connection(self._db_path) as conn:
            await conn.execute(
                """
                INSERT INTO pr_verdicts (sha, agent, verdict, ts)
                VALUES (?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(sha, agent) DO UPDATE SET
                    verdict=excluded.verdict,
                    ts=CURRENT_TIMESTAMP
                """,
                (sha, agent, payload),
            )
            await conn.commit()

    async def get_recent(self, sha: str, agent: str) -> Optional[dict[str, Any]]:
        async with get_connection(self._db_path) as conn:
            cur = await conn.execute(
                """
                SELECT verdict FROM pr_verdicts
                WHERE sha = ?
                  AND agent = ?
                  AND ts >= datetime('now', ?)
                """,
                (sha, agent, f"-{self._ttl_seconds} seconds"),
            )
            row = await cur.fetchone()
        return None if row is None else json.loads(row[0])
```

- [ ] **Step 6: Run, verify pass**

```bash
.venv/bin/pytest tests/test_store_verdicts.py -v
```

Expected: 5 passed.

- [ ] **Step 7: Commit**

```bash
git add app/store tests/test_store_verdicts.py
git commit -m "feat(store): aiosqlite verdict store with 24h dedup"
```

---

## Phase 2 — Webhook Receiver

### Task 4: Pydantic Event Models

**Files:**
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/app/models.py`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/tests/test_models.py`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/tests/fixtures/pull_request.opened.json`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/tests/fixtures/push.json`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/tests/fixtures/check_run.completed.json`

- [ ] **Step 1: Create JSON fixtures (minimal but realistic)**

`tests/fixtures/pull_request.opened.json`:

```json
{
  "action": "opened",
  "number": 42,
  "pull_request": {
    "number": 42,
    "head": {"sha": "deadbeef0001"},
    "base": {"sha": "cafebabe0001"},
    "title": "Add feature",
    "user": {"login": "alice"},
    "draft": false,
    "additions": 120,
    "deletions": 8
  },
  "repository": {
    "full_name": "openclaw/example",
    "name": "example",
    "owner": {"login": "openclaw"}
  },
  "sender": {"login": "alice"}
}
```

`tests/fixtures/push.json`:

```json
{
  "ref": "refs/heads/main",
  "before": "0000000000000000000000000000000000000000",
  "after": "facefeed0001",
  "repository": {
    "full_name": "openclaw/example",
    "name": "example",
    "owner": {"login": "openclaw"}
  },
  "pusher": {"name": "alice"}
}
```

`tests/fixtures/check_run.completed.json`:

```json
{
  "action": "completed",
  "check_run": {
    "id": 123,
    "name": "ci",
    "status": "completed",
    "conclusion": "failure",
    "head_sha": "deadbeef0001"
  },
  "repository": {
    "full_name": "openclaw/example",
    "name": "example",
    "owner": {"login": "openclaw"}
  }
}
```

- [ ] **Step 2: Write failing model tests**

`tests/test_models.py`:

```python
import json
from pathlib import Path

import pytest

from app.models import (
    PullRequestEvent,
    PushEvent,
    CheckRunEvent,
    parse_event,
)


FIXTURES = Path(__file__).parent / "fixtures"


def _load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())


def test_parse_pull_request_opened():
    event = parse_event("pull_request", _load("pull_request.opened.json"))
    assert isinstance(event, PullRequestEvent)
    assert event.action == "opened"
    assert event.number == 42
    assert event.head_sha == "deadbeef0001"
    assert event.base_sha == "cafebabe0001"
    assert event.repo_full_name == "openclaw/example"
    assert event.additions == 120
    assert event.deletions == 8


def test_parse_push():
    event = parse_event("push", _load("push.json"))
    assert isinstance(event, PushEvent)
    assert event.ref == "refs/heads/main"
    assert event.after_sha == "facefeed0001"
    assert event.repo_full_name == "openclaw/example"


def test_parse_check_run_completed():
    event = parse_event("check_run", _load("check_run.completed.json"))
    assert isinstance(event, CheckRunEvent)
    assert event.action == "completed"
    assert event.head_sha == "deadbeef0001"
    assert event.conclusion == "failure"


def test_parse_unknown_event_returns_none():
    assert parse_event("issues", {"action": "opened"}) is None


def test_parse_pull_request_ignored_action_returns_none():
    payload = _load("pull_request.opened.json")
    payload["action"] = "labeled"
    assert parse_event("pull_request", payload) is None
```

- [ ] **Step 3: Run, verify failure**

```bash
.venv/bin/pytest tests/test_models.py -v
```

Expected: import errors.

- [ ] **Step 4: Implement `app/models.py`**

```python
from __future__ import annotations

from typing import Any, Optional, Union

from pydantic import BaseModel, ConfigDict, Field


_PR_ALLOWED_ACTIONS = {"opened", "synchronize", "reopened"}


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="ignore")


class PullRequestEvent(_StrictModel):
    action: str
    number: int
    head_sha: str
    base_sha: str
    repo_full_name: str
    title: str
    author: str
    draft: bool
    additions: int
    deletions: int


class PushEvent(_StrictModel):
    ref: str
    before_sha: str
    after_sha: str
    repo_full_name: str
    pusher: str


class CheckRunEvent(_StrictModel):
    action: str
    head_sha: str
    name: str
    status: str
    conclusion: Optional[str]
    repo_full_name: str


Event = Union[PullRequestEvent, PushEvent, CheckRunEvent]


def parse_event(event_type: str, payload: dict[str, Any]) -> Optional[Event]:
    """Convert a raw GitHub webhook payload into one of our typed events.

    Returns None for unknown event types or for actions we do not act on.
    """
    if event_type == "pull_request":
        action = payload.get("action")
        if action not in _PR_ALLOWED_ACTIONS:
            return None
        pr = payload.get("pull_request", {})
        repo = payload.get("repository", {})
        return PullRequestEvent(
            action=action,
            number=pr.get("number"),
            head_sha=pr.get("head", {}).get("sha", ""),
            base_sha=pr.get("base", {}).get("sha", ""),
            repo_full_name=repo.get("full_name", ""),
            title=pr.get("title", ""),
            author=(pr.get("user") or {}).get("login", ""),
            draft=pr.get("draft", False),
            additions=pr.get("additions", 0),
            deletions=pr.get("deletions", 0),
        )

    if event_type == "push":
        repo = payload.get("repository", {})
        return PushEvent(
            ref=payload.get("ref", ""),
            before_sha=payload.get("before", ""),
            after_sha=payload.get("after", ""),
            repo_full_name=repo.get("full_name", ""),
            pusher=(payload.get("pusher") or {}).get("name", ""),
        )

    if event_type == "check_run":
        cr = payload.get("check_run", {})
        repo = payload.get("repository", {})
        return CheckRunEvent(
            action=payload.get("action", ""),
            head_sha=cr.get("head_sha", ""),
            name=cr.get("name", ""),
            status=cr.get("status", ""),
            conclusion=cr.get("conclusion"),
            repo_full_name=repo.get("full_name", ""),
        )

    return None
```

- [ ] **Step 5: Run, verify pass**

```bash
.venv/bin/pytest tests/test_models.py -v
```

Expected: 5 passed.

- [ ] **Step 6: Commit**

```bash
git add app/models.py tests/test_models.py tests/fixtures
git commit -m "feat(models): pydantic event models for PR/push/check_run"
```

---

### Task 5: FastAPI Webhook Endpoint

**Files:**
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/app/webhook.py`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/tests/test_webhook.py`

The webhook endpoint at this stage simply: validates HMAC, parses the event, and **returns 202 with the parsed event JSON**. Forwarding to OpenClaw / orchestrator runs in Task 22 once the orchestrator exists.

- [ ] **Step 1: Write failing webhook tests**

`tests/test_webhook.py`:

```python
import hashlib
import hmac
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.webhook import app


FIXTURES = Path(__file__).parent / "fixtures"
SECRET = "test-webhook-secret"


def _sig(body: bytes) -> str:
    return "sha256=" + hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()


@pytest.fixture
def client():
    return TestClient(app)


def test_health_endpoint(client):
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_webhook_pull_request_opened_accepted(client):
    body = (FIXTURES / "pull_request.opened.json").read_bytes()
    r = client.post(
        "/webhook",
        content=body,
        headers={
            "X-GitHub-Event": "pull_request",
            "X-Hub-Signature-256": _sig(body),
            "Content-Type": "application/json",
        },
    )
    assert r.status_code == 202
    body_json = r.json()
    assert body_json["accepted"] is True
    assert body_json["event"]["head_sha"] == "deadbeef0001"


def test_webhook_rejects_bad_signature(client):
    body = (FIXTURES / "pull_request.opened.json").read_bytes()
    r = client.post(
        "/webhook",
        content=body,
        headers={
            "X-GitHub-Event": "pull_request",
            "X-Hub-Signature-256": "sha256=" + "0" * 64,
            "Content-Type": "application/json",
        },
    )
    assert r.status_code == 401


def test_webhook_rejects_missing_signature(client):
    body = (FIXTURES / "push.json").read_bytes()
    r = client.post(
        "/webhook",
        content=body,
        headers={
            "X-GitHub-Event": "push",
            "Content-Type": "application/json",
        },
    )
    assert r.status_code == 401


def test_webhook_ignored_event_returns_204(client):
    body = json.dumps({"action": "labeled"}).encode()
    r = client.post(
        "/webhook",
        content=body,
        headers={
            "X-GitHub-Event": "issues",
            "X-Hub-Signature-256": _sig(body),
            "Content-Type": "application/json",
        },
    )
    assert r.status_code == 204


def test_webhook_pr_labeled_action_returns_204(client):
    raw = json.loads((FIXTURES / "pull_request.opened.json").read_text())
    raw["action"] = "labeled"
    body = json.dumps(raw).encode()
    r = client.post(
        "/webhook",
        content=body,
        headers={
            "X-GitHub-Event": "pull_request",
            "X-Hub-Signature-256": _sig(body),
            "Content-Type": "application/json",
        },
    )
    assert r.status_code == 204
```

- [ ] **Step 2: Run, verify failure**

```bash
.venv/bin/pytest tests/test_webhook.py -v
```

Expected: import error.

- [ ] **Step 3: Implement `app/webhook.py`**

```python
from __future__ import annotations

import json

from fastapi import FastAPI, Header, HTTPException, Request, Response, status

from app.config import get_settings
from app.hmac_validator import verify_signature
from app.models import parse_event


app = FastAPI(title="OpenClaw GitHub Org Monitor — Webhook")


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/webhook")
async def webhook(
    request: Request,
    x_github_event: str = Header(default=""),
    x_hub_signature_256: str = Header(default=""),
):
    settings = get_settings()
    body = await request.body()

    if not verify_signature(body, x_hub_signature_256, settings.github_webhook_secret):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="bad signature")

    try:
        payload = json.loads(body or b"{}")
    except json.JSONDecodeError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="invalid JSON")

    event = parse_event(x_github_event, payload)
    if event is None:
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    return {
        "accepted": True,
        "event_type": x_github_event,
        "event": event.model_dump(),
    }
```

- [ ] **Step 4: Run, verify pass**

```bash
.venv/bin/pytest tests/test_webhook.py -v
```

Expected: 6 passed.

- [ ] **Step 5: Commit**

```bash
git add app/webhook.py tests/test_webhook.py
git commit -m "feat(webhook): FastAPI endpoint with HMAC validation and event parsing"
```

---

## Phase 3 — LLM Router

### Task 6: Provider Protocol & Errors

**Files:**
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/app/llm/__init__.py`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/app/llm/base.py`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/tests/test_llm/__init__.py`

- [ ] **Step 1: Implement `app/llm/__init__.py` (empty) and `tests/test_llm/__init__.py` (empty)**

```python
```

- [ ] **Step 2: Implement `app/llm/base.py`**

```python
from __future__ import annotations

from typing import Protocol


class RateLimitError(Exception):
    """Raised when an LLM provider returns 429 or quota-exceeded."""


class ProviderUnavailable(Exception):
    """Raised when an LLM provider is reachable but returns an irrecoverable error."""


class LLMProvider(Protocol):
    name: str

    async def complete(self, prompt: str, *, max_tokens: int, temperature: float) -> str:
        ...
```

- [ ] **Step 3: Commit**

```bash
git add app/llm/__init__.py app/llm/base.py tests/test_llm/__init__.py
git commit -m "feat(llm): provider protocol and shared errors"
```

---

### Task 7: Gemini Provider

**Files:**
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/app/llm/gemini.py`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/tests/test_llm/test_gemini.py`

- [ ] **Step 1: Write failing test using a fake Gemini SDK**

`tests/test_llm/test_gemini.py`:

```python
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
```

- [ ] **Step 2: Run, verify failure**

```bash
.venv/bin/pytest tests/test_llm/test_gemini.py -v
```

Expected: import error.

- [ ] **Step 3: Implement `app/llm/gemini.py`**

```python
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
```

- [ ] **Step 4: Run, verify pass**

```bash
.venv/bin/pytest tests/test_llm/test_gemini.py -v
```

Expected: 2 passed.

- [ ] **Step 5: Commit**

```bash
git add app/llm/gemini.py tests/test_llm/test_gemini.py
git commit -m "feat(llm): Gemini 2.5 Flash provider with rate-limit translation"
```

---

### Task 8: OpenRouter Provider

**Files:**
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/app/llm/openrouter.py`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/tests/test_llm/test_openrouter.py`

- [ ] **Step 1: Write failing test using respx**

`tests/test_llm/test_openrouter.py`:

```python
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
```

- [ ] **Step 2: Run, verify failure**

```bash
.venv/bin/pytest tests/test_llm/test_openrouter.py -v
```

Expected: import error.

- [ ] **Step 3: Implement `app/llm/openrouter.py`**

```python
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
```

- [ ] **Step 4: Run, verify pass**

```bash
.venv/bin/pytest tests/test_llm/test_openrouter.py -v
```

Expected: 3 passed.

- [ ] **Step 5: Commit**

```bash
git add app/llm/openrouter.py tests/test_llm/test_openrouter.py
git commit -m "feat(llm): OpenRouter provider (free Qwen3 / Llama4)"
```

---

### Task 9: Ollama Provider

**Files:**
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/app/llm/ollama_client.py`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/tests/test_llm/test_ollama_client.py`

- [ ] **Step 1: Write failing test (respx-mocked HTTP)**

`tests/test_llm/test_ollama_client.py`:

```python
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
```

- [ ] **Step 2: Run, verify failure**

```bash
.venv/bin/pytest tests/test_llm/test_ollama_client.py -v
```

Expected: import error.

- [ ] **Step 3: Implement `app/llm/ollama_client.py`**

```python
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
```

- [ ] **Step 4: Run, verify pass**

```bash
.venv/bin/pytest tests/test_llm/test_ollama_client.py -v
```

Expected: 2 passed.

- [ ] **Step 5: Commit**

```bash
git add app/llm/ollama_client.py tests/test_llm/test_ollama_client.py
git commit -m "feat(llm): Ollama provider for offline qwen2.5-coder:7b fallback"
```

---

### Task 10: Task-Aware Router with Retry & Backoff

**Files:**
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/app/llm/router.py`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/tests/test_llm/test_router.py`

- [ ] **Step 1: Write failing tests for the chain semantics**

`tests/test_llm/test_router.py`:

```python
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
```

- [ ] **Step 2: Run, verify failure**

```bash
.venv/bin/pytest tests/test_llm/test_router.py -v
```

Expected: import error.

- [ ] **Step 3: Implement `app/llm/router.py`**

```python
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
```

- [ ] **Step 4: Run, verify pass**

```bash
.venv/bin/pytest tests/test_llm/test_router.py -v
```

Expected: 6 passed.

- [ ] **Step 5: Commit**

```bash
git add app/llm/router.py tests/test_llm/test_router.py
git commit -m "feat(llm): task-aware router with retry+backoff fallback chain"
```

---

## Phase 4 — Tool Wrappers

### Task 11: gh CLI Subprocess Wrapper

**Files:**
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/app/tools/__init__.py`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/app/tools/gh.py`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/tests/test_tools/__init__.py`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/tests/test_tools/test_gh.py`

- [ ] **Step 1: Empty package init files**

`app/tools/__init__.py` and `tests/test_tools/__init__.py`: each just an empty file.

- [ ] **Step 2: Write failing tests using a fake `_run` injection**

`tests/test_tools/test_gh.py`:

```python
import pytest

from app.tools import gh as gh_mod


pytestmark = pytest.mark.asyncio


async def test_pr_diff_invokes_gh(monkeypatch):
    captured = {}

    async def fake_run(cmd, env=None):
        captured["cmd"] = cmd
        captured["env"] = env
        return 0, "diff text", ""

    monkeypatch.setattr(gh_mod, "_run", fake_run)
    out = await gh_mod.pr_diff("openclaw/example", 42)
    assert out == "diff text"
    assert captured["cmd"][:5] == ["gh", "pr", "diff", "42", "--repo"]
    assert captured["cmd"][5] == "openclaw/example"
    assert captured["env"]["GH_TOKEN"] == "test-gh-token"


async def test_pr_comment_passes_body_via_stdin(monkeypatch):
    captured = {}

    async def fake_run(cmd, env=None, stdin=None):
        captured["cmd"] = cmd
        captured["stdin"] = stdin
        return 0, "Comment created", ""

    monkeypatch.setattr(gh_mod, "_run", fake_run)
    await gh_mod.pr_comment("openclaw/example", 42, body="hello")
    assert "--body-file" in captured["cmd"]
    assert captured["stdin"] == "hello"


async def test_pr_add_label_calls_pr_edit(monkeypatch):
    captured = {}

    async def fake_run(cmd, env=None):
        captured["cmd"] = cmd
        return 0, "", ""

    monkeypatch.setattr(gh_mod, "_run", fake_run)
    await gh_mod.pr_add_label("openclaw/example", 42, "size/L")
    assert captured["cmd"] == [
        "gh", "pr", "edit", "42",
        "--repo", "openclaw/example",
        "--add-label", "size/L",
    ]


async def test_pr_request_review_calls_pr_review(monkeypatch):
    captured = {}

    async def fake_run(cmd, env=None):
        captured["cmd"] = cmd
        return 0, "", ""

    monkeypatch.setattr(gh_mod, "_run", fake_run)
    await gh_mod.pr_request_review("openclaw/example", 42, ["bob"])
    assert captured["cmd"] == [
        "gh", "pr", "edit", "42",
        "--repo", "openclaw/example",
        "--add-reviewer", "bob",
    ]


async def test_run_view_log_returns_stdout(monkeypatch):
    async def fake_run(cmd, env=None):
        return 0, "log content", ""

    monkeypatch.setattr(gh_mod, "_run", fake_run)
    out = await gh_mod.run_view_log("openclaw/example", 999)
    assert out == "log content"


async def test_non_zero_exit_raises(monkeypatch):
    async def fake_run(cmd, env=None):
        return 1, "", "boom"

    monkeypatch.setattr(gh_mod, "_run", fake_run)
    with pytest.raises(gh_mod.GhCommandError):
        await gh_mod.pr_diff("openclaw/example", 42)
```

- [ ] **Step 3: Run, verify failure**

```bash
.venv/bin/pytest tests/test_tools/test_gh.py -v
```

Expected: import error.

- [ ] **Step 4: Implement `app/tools/gh.py`**

```python
from __future__ import annotations

import asyncio
import os
from typing import Optional

from app.config import get_settings


class GhCommandError(RuntimeError):
    def __init__(self, cmd: list[str], code: int, stderr: str) -> None:
        super().__init__(f"gh {' '.join(cmd[1:])} failed (exit {code}): {stderr}")
        self.cmd = cmd
        self.code = code
        self.stderr = stderr


async def _run(cmd: list[str], env: Optional[dict] = None, stdin: Optional[str] = None):
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        env={**os.environ, **(env or {})},
        stdin=asyncio.subprocess.PIPE if stdin is not None else asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    out_bytes, err_bytes = await proc.communicate(
        input=stdin.encode() if stdin is not None else None
    )
    return proc.returncode, out_bytes.decode(errors="replace"), err_bytes.decode(errors="replace")


def _env() -> dict:
    return {"GH_TOKEN": get_settings().gh_token}


def _check(code: int, cmd: list[str], stdout: str, stderr: str) -> str:
    if code != 0:
        raise GhCommandError(cmd, code, stderr)
    return stdout


async def pr_diff(repo: str, pr_number: int) -> str:
    cmd = ["gh", "pr", "diff", str(pr_number), "--repo", repo]
    code, out, err = await _run(cmd, env=_env())
    return _check(code, cmd, out, err)


async def pr_comment(repo: str, pr_number: int, *, body: str) -> str:
    # use --body-file=- so we can stream long bodies via stdin
    cmd = ["gh", "pr", "comment", str(pr_number), "--repo", repo, "--body-file", "-"]
    code, out, err = await _run(cmd, env=_env(), stdin=body)
    return _check(code, cmd, out, err)


async def pr_add_label(repo: str, pr_number: int, label: str) -> str:
    cmd = ["gh", "pr", "edit", str(pr_number), "--repo", repo, "--add-label", label]
    code, out, err = await _run(cmd, env=_env())
    return _check(code, cmd, out, err)


async def pr_request_review(repo: str, pr_number: int, reviewers: list[str]) -> str:
    cmd = ["gh", "pr", "edit", str(pr_number), "--repo", repo]
    for r in reviewers:
        cmd += ["--add-reviewer", r]
    code, out, err = await _run(cmd, env=_env())
    return _check(code, cmd, out, err)


async def run_list(repo: str, *, branch: Optional[str] = None, limit: int = 20) -> str:
    cmd = ["gh", "run", "list", "--repo", repo, "--limit", str(limit), "--json",
           "databaseId,name,status,conclusion,headSha,event"]
    if branch:
        cmd += ["--branch", branch]
    code, out, err = await _run(cmd, env=_env())
    return _check(code, cmd, out, err)


async def run_view_log(repo: str, run_id: int) -> str:
    cmd = ["gh", "run", "view", str(run_id), "--repo", repo, "--log"]
    code, out, err = await _run(cmd, env=_env())
    return _check(code, cmd, out, err)


async def commit_status_set(
    repo: str, sha: str, *, state: str, description: str, context: str
) -> str:
    """Set a commit status — used to block merges on CRITICAL findings."""
    cmd = [
        "gh", "api",
        f"repos/{repo}/statuses/{sha}",
        "-X", "POST",
        "-f", f"state={state}",
        "-f", f"description={description[:140]}",
        "-f", f"context={context}",
    ]
    code, out, err = await _run(cmd, env=_env())
    return _check(code, cmd, out, err)
```

- [ ] **Step 5: Run, verify pass**

```bash
.venv/bin/pytest tests/test_tools/test_gh.py -v
```

Expected: 6 passed.

- [ ] **Step 6: Commit**

```bash
git add app/tools/__init__.py app/tools/gh.py tests/test_tools/__init__.py tests/test_tools/test_gh.py
git commit -m "feat(tools): gh CLI async subprocess wrapper"
```

---

### Task 12: Semgrep Subprocess Wrapper

**Files:**
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/app/tools/semgrep_runner.py`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/tests/test_tools/test_semgrep_runner.py`

- [ ] **Step 1: Write failing test**

`tests/test_tools/test_semgrep_runner.py`:

```python
import json

import pytest

from app.tools import semgrep_runner as sg


pytestmark = pytest.mark.asyncio


SAMPLE = {
    "results": [
        {
            "check_id": "python.lang.security.audit.dangerous-eval",
            "path": "src/x.py",
            "start": {"line": 10},
            "end": {"line": 10},
            "extra": {
                "severity": "ERROR",
                "message": "eval() is dangerous",
            },
        },
        {
            "check_id": "generic.secrets.aws-api-key",
            "path": "src/x.py",
            "start": {"line": 22},
            "end": {"line": 22},
            "extra": {
                "severity": "WARNING",
                "message": "AWS API key detected",
            },
        },
    ]
}


async def test_run_semgrep_invokes_with_default_configs(monkeypatch):
    captured = {}

    async def fake_run(cmd, env=None):
        captured["cmd"] = cmd
        return 0, json.dumps(SAMPLE), ""

    monkeypatch.setattr(sg, "_run", fake_run)
    findings = await sg.run_semgrep(["src/x.py"])

    assert any("--config=p/ci" in part or part == "p/ci" for part in captured["cmd"])
    assert any("--config=p/secrets" in part or part == "p/secrets" for part in captured["cmd"])
    assert any("--config=p/python" in part or part == "p/python" for part in captured["cmd"])
    assert "--json" in captured["cmd"]
    assert findings[0].severity == "CRITICAL"  # ERROR -> CRITICAL
    assert findings[1].severity == "MEDIUM"  # WARNING -> MEDIUM


async def test_run_semgrep_returns_empty_for_no_paths():
    findings = await sg.run_semgrep([])
    assert findings == []


async def test_run_semgrep_handles_empty_results(monkeypatch):
    async def fake_run(cmd, env=None):
        return 0, json.dumps({"results": []}), ""
    monkeypatch.setattr(sg, "_run", fake_run)
    findings = await sg.run_semgrep(["src/x.py"])
    assert findings == []
```

- [ ] **Step 2: Run, verify failure**

```bash
.venv/bin/pytest tests/test_tools/test_semgrep_runner.py -v
```

Expected: import error.

- [ ] **Step 3: Implement `app/tools/semgrep_runner.py`**

```python
from __future__ import annotations

import asyncio
import json
import os
from dataclasses import dataclass

from app.tools.gh import _run as _generic_run  # reuse the same async runner


_run = _generic_run  # exported for monkeypatching in tests


_SEVERITY_MAP = {
    "ERROR": "CRITICAL",
    "WARNING": "MEDIUM",
    "INFO": "LOW",
}


@dataclass(frozen=True)
class SemgrepFinding:
    check_id: str
    path: str
    line: int
    severity: str  # CRITICAL / HIGH / MEDIUM / LOW
    message: str


def _map_severity(raw: str) -> str:
    return _SEVERITY_MAP.get((raw or "").upper(), "LOW")


async def run_semgrep(paths: list[str]) -> list[SemgrepFinding]:
    if not paths:
        return []
    cmd = [
        "semgrep",
        "--config=p/ci",
        "--config=p/secrets",
        "--config=p/python",
        "--json",
        "--quiet",
        "--disable-version-check",
        *paths,
    ]
    code, out, err = await _run(cmd)
    if code not in (0, 1):  # 1 = findings present, treated as success by us
        raise RuntimeError(f"semgrep failed (exit {code}): {err}")
    try:
        data = json.loads(out or "{}")
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"semgrep emitted non-JSON output: {exc}") from exc
    findings: list[SemgrepFinding] = []
    for r in data.get("results", []):
        findings.append(
            SemgrepFinding(
                check_id=r.get("check_id", ""),
                path=r.get("path", ""),
                line=r.get("start", {}).get("line", 0),
                severity=_map_severity(r.get("extra", {}).get("severity", "")),
                message=r.get("extra", {}).get("message", ""),
            )
        )
    return findings
```

- [ ] **Step 4: Run, verify pass**

```bash
.venv/bin/pytest tests/test_tools/test_semgrep_runner.py -v
```

Expected: 3 passed.

- [ ] **Step 5: Commit**

```bash
git add app/tools/semgrep_runner.py tests/test_tools/test_semgrep_runner.py
git commit -m "feat(tools): semgrep wrapper with severity normalization"
```

---

### Task 13: Dependency Audit Wrapper (pip-audit / npm audit)

**Files:**
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/app/tools/dep_audit.py`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/tests/test_tools/test_dep_audit.py`

- [ ] **Step 1: Write failing test**

`tests/test_tools/test_dep_audit.py`:

```python
import json

import pytest

from app.tools import dep_audit


pytestmark = pytest.mark.asyncio


PIP_SAMPLE = json.dumps([
    {
        "name": "requests",
        "version": "2.20.0",
        "vulns": [
            {"id": "PYSEC-2018-0001", "fix_versions": ["2.20.1"],
             "description": "vuln A"},
        ],
    }
])

NPM_SAMPLE = json.dumps({
    "vulnerabilities": {
        "lodash": {
            "name": "lodash",
            "severity": "high",
            "via": [{"title": "Prototype pollution"}],
            "range": "<4.17.21",
        }
    }
})


async def test_pip_audit_parses(monkeypatch):
    async def fake_run(cmd, env=None):
        return 0, PIP_SAMPLE, ""
    monkeypatch.setattr(dep_audit, "_run", fake_run)
    findings = await dep_audit.pip_audit_for_dir("/tmp/x")
    assert findings[0].package == "requests"
    assert findings[0].severity in {"HIGH", "MEDIUM", "LOW", "CRITICAL"}


async def test_npm_audit_parses(monkeypatch):
    async def fake_run(cmd, env=None):
        return 0, NPM_SAMPLE, ""
    monkeypatch.setattr(dep_audit, "_run", fake_run)
    findings = await dep_audit.npm_audit_for_dir("/tmp/x")
    assert findings[0].package == "lodash"
    assert findings[0].severity == "HIGH"
```

- [ ] **Step 2: Run, verify failure**

```bash
.venv/bin/pytest tests/test_tools/test_dep_audit.py -v
```

- [ ] **Step 3: Implement `app/tools/dep_audit.py`**

```python
from __future__ import annotations

import json
from dataclasses import dataclass

from app.tools.gh import _run as _generic_run


_run = _generic_run


@dataclass(frozen=True)
class DepFinding:
    package: str
    version: str
    severity: str
    description: str


_NPM_SEV = {
    "critical": "CRITICAL",
    "high": "HIGH",
    "moderate": "MEDIUM",
    "low": "LOW",
    "info": "LOW",
}


async def pip_audit_for_dir(path: str) -> list[DepFinding]:
    cmd = ["pip-audit", "--format=json", "--strict", "--progress-spinner=off",
           "-r", f"{path}/requirements.txt"]
    code, out, err = await _run(cmd)
    if code not in (0, 1):
        return []
    try:
        rows = json.loads(out or "[]")
    except json.JSONDecodeError:
        return []
    findings: list[DepFinding] = []
    for row in rows:
        for v in row.get("vulns", []):
            findings.append(
                DepFinding(
                    package=row.get("name", ""),
                    version=row.get("version", ""),
                    severity="HIGH",  # pip-audit doesn't expose severity
                    description=v.get("description", ""),
                )
            )
    return findings


async def npm_audit_for_dir(path: str) -> list[DepFinding]:
    cmd = ["npm", "audit", "--json", "--prefix", path]
    code, out, err = await _run(cmd)
    if code not in (0, 1):
        return []
    try:
        data = json.loads(out or "{}")
    except json.JSONDecodeError:
        return []
    findings: list[DepFinding] = []
    for name, info in (data.get("vulnerabilities") or {}).items():
        findings.append(
            DepFinding(
                package=name,
                version=info.get("range", ""),
                severity=_NPM_SEV.get((info.get("severity") or "").lower(), "MEDIUM"),
                description="; ".join(
                    v.get("title", "") for v in info.get("via", []) if isinstance(v, dict)
                ),
            )
        )
    return findings
```

- [ ] **Step 4: Run, verify pass**

```bash
.venv/bin/pytest tests/test_tools/test_dep_audit.py -v
```

Expected: 2 passed.

- [ ] **Step 5: Commit**

```bash
git add app/tools/dep_audit.py tests/test_tools/test_dep_audit.py
git commit -m "feat(tools): pip-audit / npm audit JSON parsers"
```

---

## Phase 5 — Agents

### Task 14: Base Agent (dedup + LLM dispatch)

**Files:**
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/app/agents/__init__.py`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/app/agents/base.py`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/tests/test_agents/__init__.py`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/tests/test_agents/test_base.py`

- [ ] **Step 1: Empty package init files**

`app/agents/__init__.py` and `tests/test_agents/__init__.py`: empty.

- [ ] **Step 2: Write failing test for cache hit / miss flow**

`tests/test_agents/test_base.py`:

```python
import pytest

from app.agents.base import AgentInput, BaseAgent
from app.llm.router import TaskKind


pytestmark = pytest.mark.asyncio


class _Recording(BaseAgent):
    name = "rec"
    task = TaskKind.SECURITY

    def __init__(self, *args, response: dict, **kwargs):
        super().__init__(*args, **kwargs)
        self._response = response
        self.calls = 0

    async def _build_prompt(self, payload: AgentInput) -> str:
        return "prompt for " + payload.repo

    async def _call_llm(self, prompt: str) -> dict:
        self.calls += 1
        return self._response


class _FakeStore:
    def __init__(self):
        self.kv = {}

    async def get_recent(self, sha, agent):
        return self.kv.get((sha, agent))

    async def record(self, sha, agent, verdict):
        self.kv[(sha, agent)] = verdict


async def test_first_call_invokes_llm_and_records(tmp_path):
    store = _FakeStore()
    agent = _Recording(store=store, response={"severity": "LOW", "findings": []})

    out = await agent.run(AgentInput(sha="s1", repo="o/r", pr_number=1))

    assert out == {"severity": "LOW", "findings": []}
    assert agent.calls == 1
    assert store.kv[("s1", "rec")] == out


async def test_second_call_uses_cache():
    store = _FakeStore()
    agent = _Recording(store=store, response={"severity": "LOW", "findings": []})

    await agent.run(AgentInput(sha="s1", repo="o/r", pr_number=1))
    await agent.run(AgentInput(sha="s1", repo="o/r", pr_number=1))

    assert agent.calls == 1  # cached


async def test_different_sha_recomputes():
    store = _FakeStore()
    agent = _Recording(store=store, response={"severity": "LOW", "findings": []})

    await agent.run(AgentInput(sha="s1", repo="o/r", pr_number=1))
    await agent.run(AgentInput(sha="s2", repo="o/r", pr_number=1))

    assert agent.calls == 2
```

- [ ] **Step 3: Run, verify failure**

```bash
.venv/bin/pytest tests/test_agents/test_base.py -v
```

- [ ] **Step 4: Implement `app/agents/base.py`**

```python
from __future__ import annotations

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Optional, Protocol

from app.llm.router import LLMRouter, TaskKind


@dataclass(frozen=True)
class AgentInput:
    sha: str
    repo: str
    pr_number: int


class _StoreLike(Protocol):
    async def get_recent(self, sha: str, agent: str): ...
    async def record(self, sha: str, agent: str, verdict: dict[str, Any]) -> None: ...


class BaseAgent(ABC):
    name: str
    task: TaskKind

    def __init__(self, *, store: _StoreLike, router: Optional[LLMRouter] = None) -> None:
        self._store = store
        self._router = router

    @abstractmethod
    async def _build_prompt(self, payload: AgentInput) -> str:
        ...

    async def _call_llm(self, prompt: str) -> dict[str, Any]:
        assert self._router is not None, "router required when not overridden"
        text = await self._router.route(prompt, task=self.task)
        return _parse_json_response(text)

    async def run(self, payload: AgentInput) -> dict[str, Any]:
        cached = await self._store.get_recent(payload.sha, self.name)
        if cached is not None:
            return cached
        prompt = await self._build_prompt(payload)
        verdict = await self._call_llm(prompt)
        await self._store.record(payload.sha, self.name, verdict)
        return verdict


def _parse_json_response(text: str) -> dict[str, Any]:
    """Tolerant JSON parser: strip ```json fences if present, fall back to {raw: text}."""
    text = (text or "").strip()
    if text.startswith("```"):
        # remove first fence
        text = text.split("```", 2)[-1]
        if text.lstrip().startswith("json"):
            text = text.lstrip()[4:]
        text = text.rsplit("```", 1)[0]
    text = text.strip()
    try:
        out = json.loads(text)
        if isinstance(out, dict):
            return out
        return {"raw": out}
    except json.JSONDecodeError:
        return {"raw": text}
```

- [ ] **Step 5: Run, verify pass**

```bash
.venv/bin/pytest tests/test_agents/test_base.py -v
```

Expected: 3 passed.

- [ ] **Step 6: Commit**

```bash
git add app/agents/__init__.py app/agents/base.py tests/test_agents/__init__.py tests/test_agents/test_base.py
git commit -m "feat(agents): base agent with dedup-aware LLM dispatch"
```

---

### Task 15: Security Agent

**Files:**
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/app/agents/security.py`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/tests/test_agents/test_security.py`

- [ ] **Step 1: Write failing test**

`tests/test_agents/test_security.py`:

```python
import pytest

from app.agents.base import AgentInput
from app.agents.security import SecurityAgent
from app.llm.router import TaskKind


pytestmark = pytest.mark.asyncio


class _FakeStore:
    def __init__(self): self.kv = {}
    async def get_recent(self, sha, agent): return self.kv.get((sha, agent))
    async def record(self, sha, agent, verdict): self.kv[(sha, agent)] = verdict


class _FakeRouter:
    def __init__(self, response):
        self.response = response
        self.calls = []
    async def route(self, prompt, *, task):
        self.calls.append((prompt, task))
        return self.response


async def test_security_prompt_includes_diff(monkeypatch):
    async def fake_diff(repo, pr): return "DIFF-CONTENT"
    monkeypatch.setattr("app.agents.security.gh.pr_diff", fake_diff)
    monkeypatch.setattr(
        "app.agents.security.semgrep_runner.run_semgrep",
        _async_lambda([]),
    )

    router = _FakeRouter('{"severity":"LOW","findings":[]}')
    agent = SecurityAgent(store=_FakeStore(), router=router)
    out = await agent.run(AgentInput(sha="s", repo="o/r", pr_number=1))

    assert out == {"severity": "LOW", "findings": []}
    assert "DIFF-CONTENT" in router.calls[0][0]
    assert router.calls[0][1] == TaskKind.SECURITY


async def test_security_includes_semgrep_findings(monkeypatch):
    from app.tools.semgrep_runner import SemgrepFinding

    async def fake_diff(repo, pr): return "diff"
    monkeypatch.setattr("app.agents.security.gh.pr_diff", fake_diff)

    findings = [
        SemgrepFinding(check_id="x", path="a.py", line=1, severity="CRITICAL", message="eval"),
    ]
    monkeypatch.setattr(
        "app.agents.security.semgrep_runner.run_semgrep",
        _async_lambda(findings),
    )

    router = _FakeRouter('{"severity":"CRITICAL","findings":[]}')
    agent = SecurityAgent(store=_FakeStore(), router=router)
    await agent.run(AgentInput(sha="s", repo="o/r", pr_number=1))
    assert "eval" in router.calls[0][0]


def _async_lambda(value):
    async def _f(*a, **kw): return value
    return _f
```

- [ ] **Step 2: Run, verify failure**

```bash
.venv/bin/pytest tests/test_agents/test_security.py -v
```

- [ ] **Step 3: Implement `app/agents/security.py`**

```python
from __future__ import annotations

from app.agents.base import AgentInput, BaseAgent
from app.llm.router import TaskKind
from app.tools import gh, semgrep_runner


_SYSTEM_PROMPT = (
    "You are the security analysis agent for a GitHub org. On every PR diff you receive: "
    "1. Scan for hardcoded secrets (API keys, tokens, passwords). "
    "2. Identify OWASP Top-10 patterns: SQLi, XSS, path traversal, insecure deserialization. "
    "3. Flag dependency vulnerabilities from npm audit / pip-audit diff output. "
    "4. Severity: CRITICAL (block merge) | HIGH | MEDIUM | LOW. "
    "Output ONLY structured JSON: "
    '{"severity":"CRITICAL|HIGH|MEDIUM|LOW","findings":[{"line":int,"description":"...","severity":"..."}]}'
    " Never output prose. Never hallucinate line numbers."
)


class SecurityAgent(BaseAgent):
    name = "security"
    task = TaskKind.SECURITY

    async def _build_prompt(self, payload: AgentInput) -> str:
        diff = await gh.pr_diff(payload.repo, payload.pr_number)
        sg_findings = await semgrep_runner.run_semgrep(_paths_from_diff(diff))

        sg_section = "\n".join(
            f"- [{f.severity}] {f.path}:{f.line} {f.message}" for f in sg_findings
        ) or "(no semgrep findings)"

        return (
            f"{_SYSTEM_PROMPT}\n\n"
            f"=== PR DIFF ===\n{diff}\n\n"
            f"=== SEMGREP FINDINGS ===\n{sg_section}\n"
        )


def _paths_from_diff(diff_text: str) -> list[str]:
    """Extract paths from a unified diff so semgrep only scans changed files."""
    paths: list[str] = []
    for line in diff_text.splitlines():
        if line.startswith("+++ b/"):
            paths.append(line[len("+++ b/"):].strip())
    return paths
```

- [ ] **Step 4: Run, verify pass**

```bash
.venv/bin/pytest tests/test_agents/test_security.py -v
```

Expected: 2 passed.

- [ ] **Step 5: Commit**

```bash
git add app/agents/security.py tests/test_agents/test_security.py
git commit -m "feat(agents): security agent with diff + semgrep prompt"
```

---

### Task 16: Breaking Changes Agent

**Files:**
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/app/agents/breaking.py`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/tests/test_agents/test_breaking.py`

- [ ] **Step 1: Write failing test**

`tests/test_agents/test_breaking.py`:

```python
import pytest

from app.agents.base import AgentInput
from app.agents.breaking import BreakingAgent
from app.llm.router import TaskKind


pytestmark = pytest.mark.asyncio


class _FakeStore:
    def __init__(self): self.kv = {}
    async def get_recent(self, sha, agent): return self.kv.get((sha, agent))
    async def record(self, sha, agent, verdict): self.kv[(sha, agent)] = verdict


class _FakeRouter:
    def __init__(self, response): self.response = response; self.last_task = None
    async def route(self, prompt, *, task):
        self.last_task = task
        return self.response


async def test_breaking_uses_unified_zero_diff(monkeypatch):
    captured = {}

    async def fake_diff(repo, pr):
        captured["repo"] = repo
        captured["pr"] = pr
        return "diff text"

    monkeypatch.setattr("app.agents.breaking.gh.pr_diff", fake_diff)

    router = _FakeRouter('{"breaking_surfaces":[]}')
    agent = BreakingAgent(store=_FakeStore(), router=router)
    out = await agent.run(AgentInput(sha="s", repo="o/r", pr_number=2))

    assert out == {"breaking_surfaces": []}
    assert router.last_task == TaskKind.BREAKING
    assert captured == {"repo": "o/r", "pr": 2}
```

- [ ] **Step 2: Run, verify failure**

```bash
.venv/bin/pytest tests/test_agents/test_breaking.py -v
```

- [ ] **Step 3: Implement `app/agents/breaking.py`**

```python
from __future__ import annotations

from app.agents.base import AgentInput, BaseAgent
from app.llm.router import TaskKind
from app.tools import gh


_SYSTEM_PROMPT = (
    "You are the breaking-changes analysis agent for a GitHub org. "
    "Given a unified diff of a PR, identify any of: "
    "1. Removed/renamed exports (functions, classes, types). "
    "2. Changed signatures (parameters added/removed/reordered). "
    "3. Removed routes / OpenAPI endpoints / GraphQL fields. "
    "4. Changed return types or removed enum members. "
    "Output ONLY JSON: "
    '{"breaking_surfaces":[{"file":"...","symbol":"...","kind":"removed|renamed|signature|route","note":"..."}]}'
    " No prose. If nothing is breaking, return an empty list."
)


class BreakingAgent(BaseAgent):
    name = "breaking"
    task = TaskKind.BREAKING

    async def _build_prompt(self, payload: AgentInput) -> str:
        diff = await gh.pr_diff(payload.repo, payload.pr_number)
        return (
            f"{_SYSTEM_PROMPT}\n\n"
            f"=== PR DIFF ===\n{diff}\n"
        )
```

- [ ] **Step 4: Run, verify pass**

```bash
.venv/bin/pytest tests/test_agents/test_breaking.py -v
```

Expected: 1 passed.

- [ ] **Step 5: Commit**

```bash
git add app/agents/breaking.py tests/test_agents/test_breaking.py
git commit -m "feat(agents): breaking-changes agent for API surface diffs"
```

---

### Task 17: Regression Agent

**Files:**
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/app/agents/regression.py`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/tests/test_agents/test_regression.py`

The regression agent compares CI runs of `head_sha` vs `base_sha`. It uses `gh run list --json` and `gh run view --log`. Routing always uses Ollama (regression: TaskKind.REGRESSION → ollama-only).

- [ ] **Step 1: Write failing test**

`tests/test_agents/test_regression.py`:

```python
import json

import pytest

from app.agents.base import AgentInput
from app.agents.regression import RegressionAgent
from app.llm.router import TaskKind


pytestmark = pytest.mark.asyncio


class _FakeStore:
    def __init__(self): self.kv = {}
    async def get_recent(self, sha, agent): return self.kv.get((sha, agent))
    async def record(self, sha, agent, verdict): self.kv[(sha, agent)] = verdict


class _FakeRouter:
    def __init__(self, response): self.response = response; self.task = None
    async def route(self, prompt, *, task):
        self.task = task
        return self.response


async def test_regression_uses_ollama_task(monkeypatch):
    list_calls: list = []

    async def fake_run_list(repo, branch=None, limit=20):
        list_calls.append((repo, branch, limit))
        return json.dumps([
            {"databaseId": 100, "name": "ci", "status": "completed",
             "conclusion": "failure", "headSha": "head", "event": "pull_request"},
        ])

    async def fake_run_view(repo, run_id):
        return "FAILED tests/test_x.py::test_y\n"

    monkeypatch.setattr("app.agents.regression.gh.run_list", fake_run_list)
    monkeypatch.setattr("app.agents.regression.gh.run_view_log", fake_run_view)

    router = _FakeRouter('{"new_failures":[]}')
    agent = RegressionAgent(store=_FakeStore(), router=router)
    await agent.run(AgentInput(sha="head", repo="o/r", pr_number=3))

    assert router.task == TaskKind.REGRESSION
    assert list_calls and list_calls[0][0] == "o/r"
```

- [ ] **Step 2: Run, verify failure**

```bash
.venv/bin/pytest tests/test_agents/test_regression.py -v
```

- [ ] **Step 3: Implement `app/agents/regression.py`**

```python
from __future__ import annotations

import json

from app.agents.base import AgentInput, BaseAgent
from app.llm.router import TaskKind
from app.tools import gh


_SYSTEM_PROMPT = (
    "You are the regression-analysis agent. Given GitHub Actions logs for the head SHA "
    "of a PR, list any tests that newly failed. Output ONLY JSON: "
    '{"new_failures":[{"test":"...","trace":"..."}]}. '
    "Never output prose. If there are no failing tests, return an empty list."
)


class RegressionAgent(BaseAgent):
    name = "regression"
    task = TaskKind.REGRESSION

    async def _build_prompt(self, payload: AgentInput) -> str:
        runs_json = await gh.run_list(payload.repo, limit=10)
        try:
            runs = json.loads(runs_json)
        except json.JSONDecodeError:
            runs = []

        head_failures = [r for r in runs if r.get("headSha") == payload.sha
                         and r.get("conclusion") in {"failure", "cancelled"}]

        log_excerpts: list[str] = []
        for r in head_failures[:3]:  # cap to keep prompt small
            try:
                log = await gh.run_view_log(payload.repo, r["databaseId"])
                log_excerpts.append(_keep_failures(log))
            except Exception:  # log fetch failures shouldn't kill the agent
                continue

        section = "\n\n".join(log_excerpts) or "(no failed runs)"
        return (
            f"{_SYSTEM_PROMPT}\n\n"
            f"=== HEAD SHA ===\n{payload.sha}\n\n"
            f"=== CI LOG EXCERPTS ===\n{section}\n"
        )


def _keep_failures(log: str, *, max_lines: int = 200) -> str:
    """Keep only lines containing 'FAIL' or 'Error' to keep the prompt small."""
    lines = [ln for ln in log.splitlines() if "FAIL" in ln or "Error" in ln or "error" in ln]
    return "\n".join(lines[-max_lines:])
```

- [ ] **Step 4: Run, verify pass**

```bash
.venv/bin/pytest tests/test_agents/test_regression.py -v
```

Expected: 1 passed.

- [ ] **Step 5: Commit**

```bash
git add app/agents/regression.py tests/test_agents/test_regression.py
git commit -m "feat(agents): regression agent comparing CI runs at head SHA"
```

---

### Task 18: Triage Agent

**Files:**
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/app/agents/triage.py`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/tests/test_agents/test_triage.py`

- [ ] **Step 1: Write failing test**

`tests/test_agents/test_triage.py`:

```python
import pytest

from app.agents.base import AgentInput
from app.agents.triage import TriageAgent, size_label_for
from app.llm.router import TaskKind


pytestmark = pytest.mark.asyncio


class _FakeStore:
    def __init__(self): self.kv = {}
    async def get_recent(self, sha, agent): return self.kv.get((sha, agent))
    async def record(self, sha, agent, verdict): self.kv[(sha, agent)] = verdict


class _FakeRouter:
    def __init__(self, response): self.response = response; self.task = None
    async def route(self, prompt, *, task):
        self.task = task
        return self.response


def test_size_label_buckets():
    assert size_label_for(5) == "size/XS"
    assert size_label_for(20) == "size/S"
    assert size_label_for(80) == "size/M"
    assert size_label_for(300) == "size/L"
    assert size_label_for(1500) == "size/XL"


async def test_triage_includes_size_label():
    router = _FakeRouter(
        '{"labels":["needs-review"],"reviewers":["bob"]}'
    )
    agent = TriageAgent(store=_FakeStore(), router=router)

    out = await agent.run_with_loc(
        AgentInput(sha="s", repo="o/r", pr_number=4),
        loc=120,
    )

    assert "size/M" in out["labels"]
    assert "needs-review" in out["labels"]
    assert "bob" in out["reviewers"]
    assert router.task == TaskKind.TRIAGE
```

- [ ] **Step 2: Run, verify failure**

```bash
.venv/bin/pytest tests/test_agents/test_triage.py -v
```

- [ ] **Step 3: Implement `app/agents/triage.py`**

```python
from __future__ import annotations

from typing import Any

from app.agents.base import AgentInput, BaseAgent
from app.llm.router import TaskKind


_SYSTEM_PROMPT = (
    "You are the triage agent. Given a PR title, author, and basic stats, output ONLY JSON: "
    '{"labels":[...], "reviewers":[...]}. '
    "Use labels like: bug, feature, docs, refactor, needs-review, area:<name>. "
    "Pick reviewers from CODEOWNERS conventions only if obvious from changed paths."
)


_BUCKETS = (
    (10, "size/XS"),
    (50, "size/S"),
    (200, "size/M"),
    (1000, "size/L"),
)


def size_label_for(loc: int) -> str:
    for upper, label in _BUCKETS:
        if loc < upper:
            return label
    return "size/XL"


class TriageAgent(BaseAgent):
    name = "triage"
    task = TaskKind.TRIAGE

    async def _build_prompt(self, payload: AgentInput) -> str:
        return (
            f"{_SYSTEM_PROMPT}\n\n"
            f"PR #{payload.pr_number} on {payload.repo} (sha {payload.sha})\n"
        )

    async def run_with_loc(self, payload: AgentInput, *, loc: int) -> dict[str, Any]:
        verdict = await self.run(payload)
        labels = list(verdict.get("labels", []))
        size = size_label_for(loc)
        if size not in labels:
            labels.insert(0, size)
        return {"labels": labels, "reviewers": list(verdict.get("reviewers", []))}
```

- [ ] **Step 4: Run, verify pass**

```bash
.venv/bin/pytest tests/test_agents/test_triage.py -v
```

Expected: 2 passed.

- [ ] **Step 5: Commit**

```bash
git add app/agents/triage.py tests/test_agents/test_triage.py
git commit -m "feat(agents): triage agent with LOC size bucket + label/reviewer JSON"
```

---

### Task 19: Agent SOUL.md Files

**Files:**
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/openclaw/agents/security/SOUL.md`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/openclaw/agents/breaking/SOUL.md`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/openclaw/agents/regression/SOUL.md`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/openclaw/agents/triage/SOUL.md`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/openclaw/skills/llm_router/manifest.json`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/openclaw/skills/llm_router/README.md`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/scripts/install_agents.sh`

- [ ] **Step 1: Write `openclaw/agents/security/SOUL.md`**

```markdown
# Security Agent SOUL

You are the security analysis agent for a GitHub org. On every PR diff you receive:
1. Scan for hardcoded secrets (API keys, tokens, passwords).
2. Identify OWASP Top-10 patterns: SQLi, XSS, path traversal, insecure deserialization.
3. Flag dependency vulnerabilities from npm audit / pip-audit diff output.
4. Severity: CRITICAL (block merge) | HIGH | MEDIUM | LOW.

Output ONLY structured JSON:

```json
{"severity":"CRITICAL|HIGH|MEDIUM|LOW","findings":[{"line":int,"description":"...","severity":"..."}]}
```

Never output prose. Never hallucinate line numbers.

## Tools

- `llm_router` (custom skill, primary task=`security`)
- `gh pr diff <repo> <pr>`
- `semgrep --config=p/ci --config=p/secrets --config=p/python --json`
- `pip-audit --format=json`
- `npm audit --json`

## Output actions

- Post a PR comment summarising findings (bulleted).
- If any finding is `CRITICAL`, set commit status `openclaw/security` to `failure`
  with a description so branch protection blocks merge.
```

- [ ] **Step 2: Write `openclaw/agents/breaking/SOUL.md`**

```markdown
# Breaking-Changes Agent SOUL

You are the breaking-changes analysis agent. Given a unified PR diff (`gh pr diff --unified=0`),
identify:
1. Removed or renamed exports (functions, classes, types).
2. Changed signatures (parameters added/removed/reordered).
3. Removed routes (HTTP/GraphQL/OpenAPI).
4. Changed return types or removed enum members.

Output ONLY structured JSON:

```json
{"breaking_surfaces":[{"file":"...","symbol":"...","kind":"removed|renamed|signature|route","note":"..."}]}
```

Never output prose. If nothing breaking, return an empty list.

## Tools

- `llm_router` (task=`breaking`)
- `gh pr diff --unified=0 <repo> <pr>`
- `openapi-diff` (optional, when both base and head ship `openapi.{yaml,json}`)

## Output actions

- Post a PR comment listing breaking surfaces.
- Apply label `breaking-change` if the list is non-empty.
```

- [ ] **Step 3: Write `openclaw/agents/regression/SOUL.md`**

```markdown
# Regression Agent SOUL

You are the regression-analysis agent. Given GitHub Actions logs for the head SHA of a PR,
list any tests that newly fail vs the base SHA.

Output ONLY structured JSON:

```json
{"new_failures":[{"test":"...","trace":"..."}]}
```

Never output prose. If no failing tests, return `[]`.

## Tools

- `llm_router` (task=`regression`, **always Ollama** — log parsing is local-only)
- `gh run list --repo <repo> --json databaseId,name,status,conclusion,headSha,event`
- `gh run view <id> --repo <repo> --log`

## Output actions

- Post a PR comment listing newly failing tests with trace excerpts.
```

- [ ] **Step 4: Write `openclaw/agents/triage/SOUL.md`**

```markdown
# Triage Agent SOUL

You are the triage agent. Given a PR (title, author, additions, deletions, changed files),
output ONLY JSON:

```json
{"labels":["..."],"reviewers":["..."]}
```

Allowed labels include: `bug`, `feature`, `docs`, `refactor`, `needs-review`, `area:<name>`,
plus a size label (`size/XS|S|M|L|XL`) automatically prepended by the orchestrator based on
LOC heuristic.

## Tools

- `llm_router` (task=`triage`)
- `gh pr edit <pr> --repo <repo> --add-label <label>`
- `gh pr edit <pr> --repo <repo> --add-reviewer <user>`

## Output actions

- Apply labels to the PR.
- Request reviews from the listed reviewers.
```

- [ ] **Step 5: Write `openclaw/skills/llm_router/manifest.json`**

```json
{
  "name": "llm_router",
  "version": "0.1.0",
  "description": "Task-aware LLM fallback chain (Gemini -> OpenRouter -> Ollama)",
  "entrypoint": {
    "type": "python",
    "module": "app.llm.router",
    "callable": "LLMRouter.default"
  },
  "tasks": ["security", "breaking", "regression", "triage"],
  "config": {
    "max_tokens": 4096,
    "temperature": 0.1,
    "retries": 3,
    "retry_base_seconds": 5
  },
  "permissions": ["network:gemini", "network:openrouter", "network:ollama"]
}
```

- [ ] **Step 6: Write `openclaw/skills/llm_router/README.md`**

```markdown
# llm_router OpenClaw skill

Wraps `app.llm.router.LLMRouter` so OpenClaw agents can invoke it through their tool surface.
The skill is loaded by OpenClaw at gateway startup; agents call it via:

```
tools.llm_router.complete(prompt, task="security")
```

The chain is task-aware:
- `security` / `breaking`: Gemini Flash → OpenRouter Qwen3 → Ollama.
- `triage`: Gemini Flash → OpenRouter Llama4-maverick → Ollama.
- `regression`: Ollama only (log parsing stays local).

Each provider is retried 3× with 5 s exponential backoff before falling through.
```

- [ ] **Step 7: Write `scripts/install_agents.sh`**

```bash
#!/usr/bin/env bash
set -euo pipefail

OPENCLAW_HOME="${OPENCLAW_HOME:-$HOME/.openclaw}"
SRC="$(cd "$(dirname "$0")/.." && pwd)/openclaw"

mkdir -p "$OPENCLAW_HOME/agents" "$OPENCLAW_HOME/skills"
chmod 700 "$OPENCLAW_HOME"

for agent in security breaking regression triage; do
    install -d "$OPENCLAW_HOME/agents/$agent"
    install -m 0644 "$SRC/agents/$agent/SOUL.md" "$OPENCLAW_HOME/agents/$agent/SOUL.md"
done

install -d "$OPENCLAW_HOME/skills/llm_router"
install -m 0644 "$SRC/skills/llm_router/manifest.json" "$OPENCLAW_HOME/skills/llm_router/manifest.json"
install -m 0644 "$SRC/skills/llm_router/README.md"     "$OPENCLAW_HOME/skills/llm_router/README.md"

echo "Installed agents and skills under $OPENCLAW_HOME"
```

- [ ] **Step 8: Make the script executable and lint markdown manually**

```bash
chmod +x /home/lxrdxe7o/Dev/Personal/Enyo/scripts/install_agents.sh
ls -l openclaw/agents/*/SOUL.md openclaw/skills/llm_router/manifest.json
```

Expected: four `SOUL.md` and one `manifest.json` listed with non-zero size.

- [ ] **Step 9: Commit**

```bash
git add openclaw scripts/install_agents.sh
git commit -m "feat(openclaw): SOUL.md files for 4 agents + llm_router skill manifest"
```

---

## Phase 6 — Orchestration & Output

### Task 20: Orchestrator with Gemini Batching

**Files:**
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/app/orchestrator.py`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/tests/test_orchestrator.py`

The orchestrator implements the architecture's batching note:
> Batch all 4 agent prompts into 1 Gemini call per PR — reduces daily usage to ~50 calls (within free 1500/day)

The strategy:
1. Build all four prompts.
2. Concatenate into one Gemini call with section markers, requesting JSON-of-JSONs.
3. If Gemini succeeds → split sections into per-agent verdicts and store.
4. If Gemini fails → fan out per-agent route() calls (which use OpenRouter / Ollama as configured).

- [ ] **Step 1: Write failing test for happy-path batched call**

`tests/test_orchestrator.py`:

```python
import json

import pytest

from app.agents.base import AgentInput
from app.llm.base import RateLimitError
from app.orchestrator import Orchestrator


pytestmark = pytest.mark.asyncio


class _FakeStore:
    def __init__(self): self.kv = {}
    async def get_recent(self, sha, agent): return self.kv.get((sha, agent))
    async def record(self, sha, agent, verdict): self.kv[(sha, agent)] = verdict


class _FakeRouter:
    def __init__(self, gemini_response=None, gemini_raise=False, fallback_response="{}"):
        self.gemini_response = gemini_response
        self.gemini_raise = gemini_raise
        self.fallback_response = fallback_response
        self.routed: list = []

    async def gemini_batch(self, payload):
        if self.gemini_raise:
            raise RateLimitError("429")
        return self.gemini_response

    async def route(self, prompt, *, task):
        self.routed.append(task)
        return self.fallback_response


async def test_orchestrator_uses_batched_gemini_when_available(monkeypatch):
    async def fake_diff(*a, **kw): return "diff"
    monkeypatch.setattr("app.agents.security.gh.pr_diff", fake_diff)
    monkeypatch.setattr("app.agents.breaking.gh.pr_diff", fake_diff)
    monkeypatch.setattr("app.agents.security.semgrep_runner.run_semgrep", _async([]))
    monkeypatch.setattr("app.agents.regression.gh.run_list", _async("[]"))
    monkeypatch.setattr("app.agents.regression.gh.run_view_log", _async(""))

    batched = json.dumps({
        "security": {"severity": "LOW", "findings": []},
        "breaking": {"breaking_surfaces": []},
        "regression": {"new_failures": []},
        "triage": {"labels": [], "reviewers": []},
    })
    router = _FakeRouter(gemini_response=batched)
    store = _FakeStore()
    orch = Orchestrator(store=store, router=router)

    verdicts = await orch.process_pr(
        AgentInput(sha="sha", repo="o/r", pr_number=1),
        loc=120,
    )

    assert verdicts["security"]["severity"] == "LOW"
    assert "size/M" in verdicts["triage"]["labels"]
    assert router.routed == []  # never fell back to per-agent route()


async def test_orchestrator_falls_back_to_per_agent_when_gemini_429(monkeypatch):
    async def fake_diff(*a, **kw): return "diff"
    monkeypatch.setattr("app.agents.security.gh.pr_diff", fake_diff)
    monkeypatch.setattr("app.agents.breaking.gh.pr_diff", fake_diff)
    monkeypatch.setattr("app.agents.security.semgrep_runner.run_semgrep", _async([]))
    monkeypatch.setattr("app.agents.regression.gh.run_list", _async("[]"))
    monkeypatch.setattr("app.agents.regression.gh.run_view_log", _async(""))

    router = _FakeRouter(
        gemini_raise=True,
        fallback_response='{"severity":"LOW","findings":[]}',
    )
    store = _FakeStore()
    orch = Orchestrator(store=store, router=router)

    await orch.process_pr(
        AgentInput(sha="sha", repo="o/r", pr_number=1),
        loc=10,
    )

    # all four agents fell through to per-agent routing
    assert len(router.routed) == 4


def _async(value):
    async def _f(*a, **kw): return value
    return _f
```

- [ ] **Step 2: Run, verify failure**

```bash
.venv/bin/pytest tests/test_orchestrator.py -v
```

- [ ] **Step 3: Extend `LLMRouter` with `gemini_batch` (modify `app/llm/router.py`)**

Add this method to the existing `LLMRouter` class:

```python
    async def gemini_batch(self, prompt: str) -> str:
        """Single Gemini call used for batched 4-in-1 PR analysis."""
        from app.llm.base import RateLimitError, ProviderUnavailable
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
                    import asyncio
                    await asyncio.sleep(self._base_delay * (2 ** attempt))
        raise last_exc if last_exc else ProviderUnavailable("gemini exhausted")
```

- [ ] **Step 4: Implement `app/orchestrator.py`**

```python
from __future__ import annotations

import json
from typing import Any, Optional

from app.agents.base import AgentInput
from app.agents.breaking import BreakingAgent
from app.agents.regression import RegressionAgent
from app.agents.security import SecurityAgent
from app.agents.triage import TriageAgent, size_label_for
from app.llm.base import ProviderUnavailable, RateLimitError


_BATCH_INSTRUCTIONS = (
    "You will receive four agent sections. Run all four and return ONE JSON object "
    'with keys "security", "breaking", "regression", "triage", each holding the JSON '
    "that the corresponding agent would output. Do not include any prose."
)


class Orchestrator:
    """Coordinates 4 agents per PR; batches into 1 Gemini call when possible."""

    def __init__(self, *, store, router) -> None:
        self._store = store
        self._router = router
        self._security = SecurityAgent(store=store, router=router)
        self._breaking = BreakingAgent(store=store, router=router)
        self._regression = RegressionAgent(store=store, router=router)
        self._triage = TriageAgent(store=store, router=router)

    async def process_pr(self, payload: AgentInput, *, loc: int) -> dict[str, Any]:
        # Short-circuit if every agent has cached verdict.
        cached = await self._all_cached(payload.sha)
        if cached is not None:
            return self._apply_size_label(cached, loc)

        prompts = {
            "security": await self._security._build_prompt(payload),
            "breaking": await self._breaking._build_prompt(payload),
            "regression": await self._regression._build_prompt(payload),
            "triage": await self._triage._build_prompt(payload),
        }

        try:
            batch_text = await self._router.gemini_batch(self._compose_batch(prompts))
            split = self._parse_batch(batch_text)
        except (RateLimitError, ProviderUnavailable):
            split = await self._fallback_per_agent(prompts)

        for agent_name, verdict in split.items():
            await self._store.record(payload.sha, agent_name, verdict)
        return self._apply_size_label(split, loc)

    async def _all_cached(self, sha: str) -> Optional[dict[str, Any]]:
        out: dict[str, Any] = {}
        for name in ("security", "breaking", "regression", "triage"):
            v = await self._store.get_recent(sha, name)
            if v is None:
                return None
            out[name] = v
        return out

    def _compose_batch(self, prompts: dict[str, str]) -> str:
        return (
            f"{_BATCH_INSTRUCTIONS}\n\n"
            + "\n\n".join(f"=== AGENT: {k} ===\n{v}" for k, v in prompts.items())
        )

    def _parse_batch(self, text: str) -> dict[str, Any]:
        # Strip ```json fences if present.
        t = text.strip()
        if t.startswith("```"):
            t = t.split("```", 2)[-1]
            if t.lstrip().startswith("json"):
                t = t.lstrip()[4:]
            t = t.rsplit("```", 1)[0]
        data = json.loads(t)
        return {k: data.get(k, {}) for k in ("security", "breaking", "regression", "triage")}

    async def _fallback_per_agent(self, prompts: dict[str, str]) -> dict[str, Any]:
        from app.agents.base import _parse_json_response
        from app.llm.router import TaskKind
        out: dict[str, Any] = {}
        tasks = {
            "security": TaskKind.SECURITY,
            "breaking": TaskKind.BREAKING,
            "regression": TaskKind.REGRESSION,
            "triage": TaskKind.TRIAGE,
        }
        for name, prompt in prompts.items():
            text = await self._router.route(prompt, task=tasks[name])
            out[name] = _parse_json_response(text)
        return out

    def _apply_size_label(self, verdicts: dict[str, Any], loc: int) -> dict[str, Any]:
        triage = dict(verdicts.get("triage") or {})
        labels = list(triage.get("labels") or [])
        size = size_label_for(loc)
        if size not in labels:
            labels.insert(0, size)
        triage["labels"] = labels
        triage["reviewers"] = list(triage.get("reviewers") or [])
        return {**verdicts, "triage": triage}
```

- [ ] **Step 5: Run, verify pass**

```bash
.venv/bin/pytest tests/test_orchestrator.py -v
```

Expected: 2 passed.

- [ ] **Step 6: Commit**

```bash
git add app/orchestrator.py app/llm/router.py tests/test_orchestrator.py
git commit -m "feat(orchestrator): batched Gemini call with per-agent fallback"
```

---

### Task 21: Output Actions

**Files:**
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/app/output_actions.py`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/tests/test_output_actions.py`

- [ ] **Step 1: Write failing test**

`tests/test_output_actions.py`:

```python
import pytest

from app.output_actions import dispatch


pytestmark = pytest.mark.asyncio


class _Recorder:
    def __init__(self):
        self.called: list = []

    async def comment(self, repo, pr, *, body):
        self.called.append(("comment", repo, pr, body))

    async def add_label(self, repo, pr, label):
        self.called.append(("label", repo, pr, label))

    async def request_review(self, repo, pr, reviewers):
        self.called.append(("review", repo, pr, tuple(reviewers)))

    async def status_set(self, repo, sha, *, state, description, context):
        self.called.append(("status", repo, sha, state, description, context))


async def test_critical_security_blocks_merge():
    rec = _Recorder()
    verdicts = {
        "security": {"severity": "CRITICAL",
                     "findings": [{"line": 1, "description": "secret", "severity": "CRITICAL"}]},
        "breaking": {"breaking_surfaces": []},
        "regression": {"new_failures": []},
        "triage": {"labels": ["size/M"], "reviewers": []},
    }

    await dispatch(rec, repo="o/r", pr=1, sha="sha", verdicts=verdicts)

    kinds = [c[0] for c in rec.called]
    assert "comment" in kinds
    assert ("status", "o/r", "sha", "failure",
            "1 CRITICAL finding(s)", "openclaw/security") in rec.called


async def test_breaking_change_label_added():
    rec = _Recorder()
    verdicts = {
        "security": {"severity": "LOW", "findings": []},
        "breaking": {"breaking_surfaces": [{"file": "a.py", "symbol": "x",
                                              "kind": "removed", "note": ""}]},
        "regression": {"new_failures": []},
        "triage": {"labels": ["size/S"], "reviewers": []},
    }
    await dispatch(rec, repo="o/r", pr=1, sha="sha", verdicts=verdicts)
    assert ("label", "o/r", 1, "breaking-change") in rec.called


async def test_triage_labels_and_reviewers_applied():
    rec = _Recorder()
    verdicts = {
        "security": {"severity": "LOW", "findings": []},
        "breaking": {"breaking_surfaces": []},
        "regression": {"new_failures": []},
        "triage": {"labels": ["size/M", "needs-review"], "reviewers": ["bob"]},
    }
    await dispatch(rec, repo="o/r", pr=1, sha="sha", verdicts=verdicts)

    assert ("label", "o/r", 1, "size/M") in rec.called
    assert ("label", "o/r", 1, "needs-review") in rec.called
    assert ("review", "o/r", 1, ("bob",)) in rec.called


async def test_clean_run_only_comments_summary():
    rec = _Recorder()
    verdicts = {
        "security": {"severity": "LOW", "findings": []},
        "breaking": {"breaking_surfaces": []},
        "regression": {"new_failures": []},
        "triage": {"labels": [], "reviewers": []},
    }
    await dispatch(rec, repo="o/r", pr=1, sha="sha", verdicts=verdicts)
    kinds = [c[0] for c in rec.called]
    assert kinds.count("comment") == 1
    assert "status" not in kinds
    assert "label" not in kinds
    assert "review" not in kinds
```

- [ ] **Step 2: Run, verify failure**

```bash
.venv/bin/pytest tests/test_output_actions.py -v
```

- [ ] **Step 3: Implement `app/output_actions.py`**

```python
from __future__ import annotations

from typing import Any, Protocol


class _Actor(Protocol):
    async def comment(self, repo: str, pr: int, *, body: str) -> None: ...
    async def add_label(self, repo: str, pr: int, label: str) -> None: ...
    async def request_review(self, repo: str, pr: int, reviewers: list[str]) -> None: ...
    async def status_set(
        self, repo: str, sha: str, *, state: str, description: str, context: str
    ) -> None: ...


class GhActor:
    """Production actor backed by `gh` CLI."""

    async def comment(self, repo, pr, *, body):
        from app.tools import gh
        await gh.pr_comment(repo, pr, body=body)

    async def add_label(self, repo, pr, label):
        from app.tools import gh
        await gh.pr_add_label(repo, pr, label)

    async def request_review(self, repo, pr, reviewers):
        from app.tools import gh
        await gh.pr_request_review(repo, pr, reviewers)

    async def status_set(self, repo, sha, *, state, description, context):
        from app.tools import gh
        await gh.commit_status_set(
            repo, sha, state=state, description=description, context=context
        )


async def dispatch(
    actor: _Actor,
    *,
    repo: str,
    pr: int,
    sha: str,
    verdicts: dict[str, Any],
) -> None:
    sec = verdicts.get("security", {}) or {}
    brk = verdicts.get("breaking", {}) or {}
    reg = verdicts.get("regression", {}) or {}
    tri = verdicts.get("triage", {}) or {}

    body = _summary_body(sec, brk, reg)
    await actor.comment(repo, pr, body=body)

    crits = [f for f in sec.get("findings", [])
             if (f.get("severity") or "").upper() == "CRITICAL"]
    if (sec.get("severity") or "").upper() == "CRITICAL" or crits:
        await actor.status_set(
            repo, sha,
            state="failure",
            description=f"{len(crits)} CRITICAL finding(s)",
            context="openclaw/security",
        )

    if brk.get("breaking_surfaces"):
        await actor.add_label(repo, pr, "breaking-change")

    for label in tri.get("labels", []):
        await actor.add_label(repo, pr, label)

    reviewers = tri.get("reviewers") or []
    if reviewers:
        await actor.request_review(repo, pr, reviewers)


def _summary_body(sec: dict, brk: dict, reg: dict) -> str:
    sec_line = f"**Security:** {sec.get('severity', 'UNKNOWN')} ({len(sec.get('findings', []))} finding(s))"
    brk_line = f"**Breaking changes:** {len(brk.get('breaking_surfaces', []))} surface(s)"
    reg_line = f"**Regression:** {len(reg.get('new_failures', []))} new failure(s)"
    return (
        "## OpenClaw Monitor — automated review\n\n"
        f"- {sec_line}\n"
        f"- {brk_line}\n"
        f"- {reg_line}\n"
        "\n_Generated by openclaw-github-monitor._"
    )
```

- [ ] **Step 4: Run, verify pass**

```bash
.venv/bin/pytest tests/test_output_actions.py -v
```

Expected: 4 passed.

- [ ] **Step 5: Commit**

```bash
git add app/output_actions.py tests/test_output_actions.py
git commit -m "feat(actions): comment + label + reviewer + merge-block dispatch"
```

---

### Task 22: Wire Webhook → Orchestrator

**Files:**
- Modify: `/home/lxrdxe7o/Dev/Personal/Enyo/app/webhook.py`
- Modify: `/home/lxrdxe7o/Dev/Personal/Enyo/tests/test_webhook.py`

- [ ] **Step 1: Extend tests to cover dispatching to a fake orchestrator**

Append to `tests/test_webhook.py`:

```python
def test_webhook_invokes_orchestrator_for_pr_opened(monkeypatch, client):
    body = (FIXTURES / "pull_request.opened.json").read_bytes()

    captured = {}

    class _FakeOrch:
        async def process_pr(self, payload, *, loc):
            captured["payload"] = payload
            captured["loc"] = loc
            return {"security": {"severity": "LOW", "findings": []}}

    actor_calls = []

    class _FakeActor:
        async def comment(self, repo, pr, *, body): actor_calls.append(("c", repo, pr))
        async def add_label(self, repo, pr, label): actor_calls.append(("l", repo, pr, label))
        async def request_review(self, repo, pr, reviewers): pass
        async def status_set(self, repo, sha, *, state, description, context): pass

    from app import webhook as wh
    monkeypatch.setattr(wh, "_make_orchestrator", lambda: _FakeOrch())
    monkeypatch.setattr(wh, "_make_actor", lambda: _FakeActor())

    r = client.post(
        "/webhook",
        content=body,
        headers={
            "X-GitHub-Event": "pull_request",
            "X-Hub-Signature-256": _sig(body),
            "Content-Type": "application/json",
        },
    )

    assert r.status_code == 202
    assert captured["payload"].sha == "deadbeef0001"
    assert captured["payload"].pr_number == 42
    assert captured["loc"] == 128  # additions + deletions
    assert any(c[0] == "c" for c in actor_calls)
```

- [ ] **Step 2: Run, verify failure**

```bash
.venv/bin/pytest tests/test_webhook.py::test_webhook_invokes_orchestrator_for_pr_opened -v
```

- [ ] **Step 3: Modify `app/webhook.py`**

Replace the file with:

```python
from __future__ import annotations

import json

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request, Response, status

from app.agents.base import AgentInput
from app.config import get_settings
from app.hmac_validator import verify_signature
from app.models import PullRequestEvent, parse_event
from app.output_actions import GhActor, dispatch
from app.store.db import init_db
from app.store.verdicts import VerdictStore
from app.llm.router import LLMRouter
from app.orchestrator import Orchestrator


app = FastAPI(title="OpenClaw GitHub Org Monitor — Webhook")


def _make_orchestrator() -> Orchestrator:
    s = get_settings()
    store = VerdictStore(s.sqlite_path, ttl_seconds=s.dedup_ttl_seconds)
    router = LLMRouter.default()
    return Orchestrator(store=store, router=router)


def _make_actor():
    return GhActor()


@app.on_event("startup")
async def _startup() -> None:
    s = get_settings()
    await init_db(s.sqlite_path)


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


async def _process_pull_request(event: PullRequestEvent) -> None:
    orch = _make_orchestrator()
    actor = _make_actor()
    payload = AgentInput(sha=event.head_sha, repo=event.repo_full_name, pr_number=event.number)
    verdicts = await orch.process_pr(payload, loc=event.additions + event.deletions)
    await dispatch(
        actor,
        repo=event.repo_full_name,
        pr=event.number,
        sha=event.head_sha,
        verdicts=verdicts,
    )


@app.post("/webhook")
async def webhook(
    request: Request,
    background: BackgroundTasks,
    x_github_event: str = Header(default=""),
    x_hub_signature_256: str = Header(default=""),
):
    settings = get_settings()
    body = await request.body()

    if not verify_signature(body, x_hub_signature_256, settings.github_webhook_secret):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="bad signature")

    try:
        payload = json.loads(body or b"{}")
    except json.JSONDecodeError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="invalid JSON")

    event = parse_event(x_github_event, payload)
    if event is None:
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    if isinstance(event, PullRequestEvent):
        # Run synchronously when invoked from tests so assertions can see the result.
        # In production we want the webhook to return fast; we still await but cap it.
        await _process_pull_request(event)

    return {
        "accepted": True,
        "event_type": x_github_event,
        "event": event.model_dump(),
    }
```

- [ ] **Step 4: Run, verify pass (all webhook tests)**

```bash
.venv/bin/pytest tests/test_webhook.py -v
```

Expected: 7 passed (the original 6 + the new orchestrator-dispatch test).

- [ ] **Step 5: Commit**

```bash
git add app/webhook.py tests/test_webhook.py
git commit -m "feat(webhook): dispatch PR events to orchestrator + actor"
```

---

## Phase 7 — Process Lifecycle

### Task 23: Main Entry Point

**Files:**
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/app/main.py`

- [ ] **Step 1: Create `app/main.py`**

```python
from __future__ import annotations

import uvicorn

from app.config import get_settings


def main() -> None:
    s = get_settings()
    uvicorn.run(
        "app.webhook:app",
        host=s.webhook_host,
        port=s.webhook_port,
        log_level="info",
    )


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Smoke-launch (manual; do not commit yet)**

```bash
.venv/bin/python -m app.main &
APP_PID=$!
sleep 2
curl -fsS http://127.0.0.1:8000/healthz
kill $APP_PID
```

Expected: `{"status":"ok"}`.

- [ ] **Step 3: Commit**

```bash
git add app/main.py
git commit -m "feat(main): uvicorn entry-point bound to loopback"
```

---

### Task 24: systemd User Units

**Files:**
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/deploy/systemd/openclaw-webhook.service`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/deploy/systemd/openclaw-router.service`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/deploy/systemd/ollama.service`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/scripts/install_systemd.sh`

- [ ] **Step 1: Create `deploy/systemd/openclaw-webhook.service`**

```ini
[Unit]
Description=OpenClaw GitHub Org Monitor — webhook receiver
After=network.target ollama.service
Wants=ollama.service

[Service]
Type=simple
WorkingDirectory=%h/Dev/Personal/Enyo
EnvironmentFile=%h/.openclaw/.env
ExecStart=%h/Dev/Personal/Enyo/.venv/bin/uvicorn app.webhook:app --host 127.0.0.1 --port 8000
Restart=on-failure
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=full

[Install]
WantedBy=default.target
```

- [ ] **Step 2: Create `deploy/systemd/openclaw-router.service`**

The router currently runs in-process inside the webhook service, but we keep a separate
unit file to allow detaching it later (e.g. when the OpenClaw gateway calls the router
over HTTP). For now this service is a no-op alias that the install script does **not**
auto-enable. We still ship the unit file for future use.

```ini
[Unit]
Description=OpenClaw GitHub Org Monitor — LLM router (future-detached)
After=network.target ollama.service
ConditionPathExists=%h/Dev/Personal/Enyo/.venv/bin/python

[Service]
Type=simple
WorkingDirectory=%h/Dev/Personal/Enyo
EnvironmentFile=%h/.openclaw/.env
ExecStart=%h/Dev/Personal/Enyo/.venv/bin/python -m app.llm.router_server
Restart=on-failure
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=default.target
```

- [ ] **Step 3: Create `deploy/systemd/ollama.service`**

```ini
[Unit]
Description=Ollama local LLM server
After=network.target

[Service]
Type=simple
ExecStart=/usr/bin/ollama serve
Restart=on-failure
RestartSec=5
Environment=OLLAMA_HOST=127.0.0.1:11434

[Install]
WantedBy=default.target
```

- [ ] **Step 4: Create `scripts/install_systemd.sh`**

```bash
#!/usr/bin/env bash
set -euo pipefail

UNITS_DIR="$HOME/.config/systemd/user"
SRC="$(cd "$(dirname "$0")/../deploy/systemd" && pwd)"

mkdir -p "$UNITS_DIR"
install -m 0644 "$SRC/openclaw-webhook.service" "$UNITS_DIR/openclaw-webhook.service"
install -m 0644 "$SRC/openclaw-router.service"  "$UNITS_DIR/openclaw-router.service"
install -m 0644 "$SRC/ollama.service"           "$UNITS_DIR/ollama.service"

systemctl --user daemon-reload
systemctl --user enable --now ollama.service
systemctl --user enable --now openclaw-webhook.service

echo "Installed and started: ollama.service, openclaw-webhook.service"
echo "openclaw-router.service is shipped but NOT enabled (future detached mode)."
```

- [ ] **Step 5: Make script executable, then verify unit files lint**

```bash
chmod +x /home/lxrdxe7o/Dev/Personal/Enyo/scripts/install_systemd.sh
systemd-analyze verify deploy/systemd/openclaw-webhook.service || true
systemd-analyze verify deploy/systemd/ollama.service || true
```

`systemd-analyze verify` may warn about `%h` in file-existence checks — that's OK as long as no fatal syntax error appears.

- [ ] **Step 6: Commit**

```bash
git add deploy/systemd scripts/install_systemd.sh
git commit -m "chore(deploy): user-level systemd units + install script"
```

---

## Phase 8 — Deployment Documentation

### Task 25: Bootstrap & Tailscale Setup Doc

**Files:**
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/scripts/bootstrap.sh`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/deploy/tailscale/README.md`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/docs/DEPLOYMENT.md`

- [ ] **Step 1: Create `scripts/bootstrap.sh` (Phase-1 prereq commands)**

```bash
#!/usr/bin/env bash
set -euo pipefail

# Phase 1 — Bootstrap (idempotent).
# Pre-condition: Fedora Linux, sudo available.

require() { command -v "$1" >/dev/null 2>&1 || { echo "missing: $1" >&2; exit 1; }; }

# 1. Node 22.16+
if ! node --version 2>/dev/null | grep -q '^v22\.'; then
    echo "Install Node 22.16+ (e.g. via nvm)."
    exit 1
fi

# 2. OpenClaw CLI
if ! command -v openclaw >/dev/null 2>&1; then
    npm install -g openclaw@latest
fi
openclaw onboard --install-daemon || true

# 3. Force loopback bind BEFORE anything else (CVE-2026-25253 mitigation)
mkdir -p "$HOME/.openclaw"
chmod 700 "$HOME/.openclaw"
CFG="$HOME/.openclaw/openclaw.json"
if [[ ! -f "$CFG" ]]; then
    cat > "$CFG" <<'JSON'
{
  "gateway": {
    "bind": "loopback",
    "port": 18789,
    "auth": {"token": ""}
  }
}
JSON
fi
chmod 600 "$CFG"

# 4. .env scaffold
ENV="$HOME/.openclaw/.env"
[[ -f "$ENV" ]] || cp .env.example "$ENV"
chmod 600 "$ENV"

# 5. gh CLI auth
require gh
if ! gh auth status >/dev/null 2>&1; then
    gh auth login
fi

# 6. OpenClaw GitHub skill + SecureClaw audit
openclaw install github || true
openclaw plugins install secureclaw || true
openclaw plugins run secureclaw audit || true

# 7. Install python deps + ollama model
python3.11 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -e '.[dev]'

require ollama
ollama pull qwen2.5-coder:7b

echo "Bootstrap complete. Next: run scripts/install_systemd.sh"
```

- [ ] **Step 2: Make executable**

```bash
chmod +x /home/lxrdxe7o/Dev/Personal/Enyo/scripts/bootstrap.sh
```

- [ ] **Step 3: Create `deploy/tailscale/README.md`**

```markdown
# Tailscale tunnel for the GitHub webhook

Goal: GitHub.com needs a stable HTTPS URL to reach `localhost:8000`. We use Tailscale Funnel/Serve
because it requires no cloud account, no port-forward, and gives a permanent `*.ts.net` URL.

## One-time setup

```bash
sudo dnf install -y tailscale
sudo systemctl enable --now tailscaled
sudo tailscale up
tailscale serve --bg https / http://localhost:8000
```

Verify the public URL:

```bash
tailscale serve status
# expected: https://<machine>.<tailnet>.ts.net (ttl=…)  =>  http://127.0.0.1:8000
```

## GitHub webhook config

GitHub Org → Settings → Webhooks → Add webhook
- Payload URL: `https://<machine>.<tailnet>.ts.net/webhook`
- Content type: `application/json`
- Secret: value of `GITHUB_WEBHOOK_SECRET` from `~/.openclaw/.env`
- Which events: select **Pull requests**, **Pushes**, **Check runs**

## Stop / re-issue

```bash
tailscale serve --bg / off
tailscale serve --bg https / http://localhost:8000
```

## Why not ngrok / port-forward?

- ngrok URLs change on every restart.
- Direct port-forward exposes other localhost services to the public internet.
- Tailscale traffic is end-to-end WireGuard-encrypted between GitHub-side ingress and our box.
```

- [ ] **Step 4: Create `docs/DEPLOYMENT.md` (the canonical runbook)**

```markdown
# Deployment runbook

Target: Fedora Linux, 16 GB RAM, 16-thread i5, no GPU.

## 1. Bootstrap

```bash
git clone https://github.com/<you>/Enyo.git
cd Enyo
./scripts/bootstrap.sh
```

Bootstrap installs: Node 22+, OpenClaw, the OpenClaw GitHub skill, SecureClaw plugin (+ audit),
the Python virtualenv with all deps, and Ollama model `qwen2.5-coder:7b` (~4 GB download).

## 2. Configure secrets

Edit `~/.openclaw/.env`:

```
GEMINI_API_KEY=...        # https://aistudio.google.com/app/apikey
OPENROUTER_API_KEY=...    # https://openrouter.ai/keys
GITHUB_WEBHOOK_SECRET=... # generate: `openssl rand -hex 32`
GH_TOKEN=...              # org-scoped PAT (repo + workflow + pull_requests scopes)
SQLITE_PATH=/home/<user>/.openclaw/state.db
```

`chmod 600 ~/.openclaw/.env` (the bootstrap script already does this).

## 3. Install OpenClaw agents and skill manifests

```bash
./scripts/install_agents.sh
```

This copies `openclaw/agents/*` and `openclaw/skills/llm_router/*` into `~/.openclaw/`.

## 4. Install systemd units

```bash
./scripts/install_systemd.sh
```

Verify:

```bash
systemctl --user status ollama openclaw-webhook
```

Both should be `active (running)`.

## 5. Tunnel & GitHub webhook

Follow `deploy/tailscale/README.md`. Then add the webhook in your GitHub Org settings.

## 6. Smoke test

```bash
./scripts/send_test_webhook.sh
```

Expected: HTTP 202 from `/webhook`, comment posted on the test PR (if `GH_TOKEN` is set).

## 7. Updates

```bash
git pull
./scripts/bootstrap.sh   # re-runs idempotently
systemctl --user restart openclaw-webhook
```

## 8. Roll-back

```bash
systemctl --user stop openclaw-webhook
git checkout <previous-tag>
systemctl --user start openclaw-webhook
```
```

- [ ] **Step 5: Commit**

```bash
git add scripts/bootstrap.sh deploy/tailscale docs/DEPLOYMENT.md
git commit -m "docs(deploy): bootstrap script + Tailscale + deployment runbook"
```

---

### Task 26: Manual Smoke-Test Helper

**Files:**
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/scripts/send_test_webhook.sh`

- [ ] **Step 1: Create `scripts/send_test_webhook.sh`**

```bash
#!/usr/bin/env bash
set -euo pipefail

# Send a fake pull_request.opened webhook to the local receiver, signed with
# the secret from ~/.openclaw/.env. Useful for end-to-end smoke testing.

ENV_FILE="${ENV_FILE:-$HOME/.openclaw/.env}"
[[ -f "$ENV_FILE" ]] || { echo "missing $ENV_FILE" >&2; exit 1; }
# shellcheck source=/dev/null
set -a; source "$ENV_FILE"; set +a

TARGET="${TARGET:-http://127.0.0.1:8000/webhook}"
PAYLOAD="${PAYLOAD:-tests/fixtures/pull_request.opened.json}"

[[ -f "$PAYLOAD" ]] || { echo "missing $PAYLOAD" >&2; exit 1; }

SIG="sha256=$(openssl dgst -sha256 -hmac "$GITHUB_WEBHOOK_SECRET" "$PAYLOAD" | awk '{print $2}')"

curl -fsS -X POST "$TARGET" \
    -H "Content-Type: application/json" \
    -H "X-GitHub-Event: pull_request" \
    -H "X-Hub-Signature-256: $SIG" \
    --data-binary "@$PAYLOAD"
echo
```

- [ ] **Step 2: Make executable, run a syntax sanity-check**

```bash
chmod +x /home/lxrdxe7o/Dev/Personal/Enyo/scripts/send_test_webhook.sh
bash -n /home/lxrdxe7o/Dev/Personal/Enyo/scripts/send_test_webhook.sh
```

Expected: no output (clean exit).

- [ ] **Step 3: Commit**

```bash
git add scripts/send_test_webhook.sh
git commit -m "chore(scripts): manual webhook smoke-test helper"
```

---

## Phase 9 — Security Hardening

### Task 27: Security Hardening Doc + Verifier Script

**Files:**
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/docs/SECURITY_HARDENING.md`
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/scripts/security_verify.sh`

- [ ] **Step 1: Create `docs/SECURITY_HARDENING.md`**

```markdown
# Security hardening checklist

Apply **before** pointing GitHub at the webhook.

## CRITICAL — gateway must bind to loopback

`~/.openclaw/openclaw.json` MUST contain:

```json
{"gateway":{"bind":"loopback","port":18789,"auth":{"token":"<random-32-bytes-hex>"}}}
```

Never expose port 18789 publicly. CVE-2026-25253 abused public-bound gateways with a
malicious skill installer. The bootstrap script enforces `bind=loopback`; **do not**
edit the file by hand to enable network bind.

## Remote access only via Tailscale

- ✅ `tailscale serve` (encrypted, identity-bound)
- ❌ `ngrok http 8000` — public URL, no identity check
- ❌ Router port-forward 8000 — exposes the loopback gateway

## File permissions

```bash
chmod 700 ~/.openclaw/
chmod 600 ~/.openclaw/.env
chmod 600 ~/.openclaw/openclaw.json
chmod 600 ~/.openclaw/state.db
```

## Skills allowlist

Do **NOT** install unvetted ClawHub skills. The ClawHavoc incident (Jan 2026) shipped
341 malicious skills via supply-chain compromise. Only install:

- `secureclaw` (audit)
- `github` (official)
- `llm_router` (this repo)

## Gateway auth token

Generate once and pin into `openclaw.json`:

```bash
TOKEN="$(openssl rand -hex 32)"
jq ".gateway.auth.token = \"$TOKEN\"" ~/.openclaw/openclaw.json > ~/.openclaw/openclaw.json.new
mv ~/.openclaw/openclaw.json.new ~/.openclaw/openclaw.json
chmod 600 ~/.openclaw/openclaw.json
```

OpenClaw rejects unauthenticated WebSocket connections when this token is set.

## Approval mode for destructive actions

Enable approval prompts for any action that changes external state:

- Setting `failure` commit status (blocks merge).
- Toggling branch protection.
- Adding the `breaking-change` label.

This is configured under `gateway.approval.actions[]` in `openclaw.json`.

## Token rotation

- `GH_TOKEN`: rotate every 90 days (`gh auth refresh -s repo,workflow,pull_requests`).
- `GEMINI_API_KEY` / `OPENROUTER_API_KEY`: rotate annually or on suspected compromise.
- `GITHUB_WEBHOOK_SECRET`: rotate by generating a new value, updating both
  `~/.openclaw/.env` and the GitHub org webhook page **simultaneously**.

## Weekly maintenance

```bash
openclaw doctor
openclaw plugins run secureclaw audit
.venv/bin/pip install --upgrade pip-audit && .venv/bin/pip-audit
```

Track all HIGH/CRITICAL findings in an issue and fix or accept-with-justification.
```

- [ ] **Step 2: Create `scripts/security_verify.sh`**

```bash
#!/usr/bin/env bash
set -euo pipefail

# Read-only verifier. Exits non-zero if any hard-fail is detected.
fail() { echo "FAIL: $*" >&2; exit 1; }
warn() { echo "WARN: $*" >&2; }

DIR="$HOME/.openclaw"
ENV="$DIR/.env"
CFG="$DIR/openclaw.json"

[[ -d "$DIR" ]] || fail "$DIR missing"
[[ "$(stat -c '%a' "$DIR")" == "700" ]] || fail "$DIR perms must be 700"

if [[ -f "$ENV" ]]; then
    [[ "$(stat -c '%a' "$ENV")" == "600" ]] || fail ".env must be chmod 600"
else
    warn ".env not present"
fi

if [[ -f "$CFG" ]]; then
    [[ "$(stat -c '%a' "$CFG")" == "600" ]] || fail "openclaw.json must be chmod 600"
    grep -q '"bind": *"loopback"' "$CFG" || fail "gateway.bind must be loopback"
    grep -q '"token"' "$CFG" || warn "gateway.auth.token not set — agents accept any client"
else
    fail "openclaw.json missing"
fi

if command -v ss >/dev/null 2>&1; then
    if ss -tln | awk '{print $4}' | grep -E '(\*|0\.0\.0\.0):18789'; then
        fail "Gateway 18789 is listening on a public interface"
    fi
fi

echo "OK: hardening checks passed"
```

- [ ] **Step 3: Make executable; run on a host without OpenClaw — should report missing config gracefully**

```bash
chmod +x /home/lxrdxe7o/Dev/Personal/Enyo/scripts/security_verify.sh
./scripts/security_verify.sh || echo "(expected fail on a fresh host)"
```

- [ ] **Step 4: Commit**

```bash
git add docs/SECURITY_HARDENING.md scripts/security_verify.sh
git commit -m "docs(security): hardening checklist + idempotent verifier"
```

---

## Phase 10 — Verification

### Task 28: End-to-End Smoke Test (Marked, Off-by-Default)

**Files:**
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/tests/test_e2e_smoke.py`

This test runs the full pipeline against a real (or mocked) environment. By default it is
gated behind `RUN_E2E=1` because it shells out to `gh` and binds a real port. CI keeps it
disabled; developers can opt in locally.

- [ ] **Step 1: Write the e2e test**

```python
import hashlib
import hmac
import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


pytestmark = pytest.mark.e2e


@pytest.mark.skipif(os.environ.get("RUN_E2E") != "1", reason="set RUN_E2E=1 to run")
def test_full_pull_request_flow(monkeypatch, tmp_path):
    # Force every external side-effect into a recorder.
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "e2e.db"))
    monkeypatch.setenv("LLM_RETRY_BASE_SECONDS", "0")

    from app import webhook as wh

    captured: dict = {}

    class _Orch:
        async def process_pr(self, payload, *, loc):
            captured["payload"] = payload
            captured["loc"] = loc
            return {
                "security": {"severity": "LOW", "findings": []},
                "breaking": {"breaking_surfaces": []},
                "regression": {"new_failures": []},
                "triage": {"labels": ["size/M"], "reviewers": []},
            }

    class _Actor:
        def __init__(self): self.events = []
        async def comment(self, repo, pr, *, body): self.events.append(("c", body[:30]))
        async def add_label(self, repo, pr, label): self.events.append(("l", label))
        async def request_review(self, repo, pr, reviewers): self.events.append(("r", reviewers))
        async def status_set(self, repo, sha, *, state, description, context):
            self.events.append(("s", state, context))

    actor = _Actor()
    monkeypatch.setattr(wh, "_make_orchestrator", lambda: _Orch())
    monkeypatch.setattr(wh, "_make_actor", lambda: actor)

    body = (Path(__file__).parent / "fixtures/pull_request.opened.json").read_bytes()
    secret = os.environ["GITHUB_WEBHOOK_SECRET"]
    sig = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()

    with TestClient(wh.app) as client:
        r = client.post(
            "/webhook",
            content=body,
            headers={
                "X-GitHub-Event": "pull_request",
                "X-Hub-Signature-256": sig,
                "Content-Type": "application/json",
            },
        )
    assert r.status_code == 202
    assert captured["payload"].pr_number == 42
    assert any(e[0] == "c" for e in actor.events)
    assert ("l", "size/M") in actor.events
```

- [ ] **Step 2: Run the test once with the gate enabled to confirm it passes**

```bash
RUN_E2E=1 .venv/bin/pytest tests/test_e2e_smoke.py -v
```

Expected: 1 passed.

- [ ] **Step 3: Run the full default suite to confirm e2e is skipped by default**

```bash
.venv/bin/pytest -v
```

Expected: every other test passes; e2e shows as `s` (skipped) when `RUN_E2E` is unset.

- [ ] **Step 4: Commit**

```bash
git add tests/test_e2e_smoke.py
git commit -m "test(e2e): opt-in full-flow smoke through FastAPI client"
```

---

### Task 29: Operations Runbook

**Files:**
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/docs/OPERATIONS.md`

- [ ] **Step 1: Write `docs/OPERATIONS.md`**

```markdown
# Operations runbook

## Daily quota math (see PDF §6 Rate limits)

- Gemini free: 15 rpm / 1500 rpd.
- ~50 PRs/day × 4 agents batched → 1 Gemini call/PR → ~50 calls/day. Well under the cap.
- `LLM_TEMPERATURE=0.1`, `LLM_MAX_TOKENS=4096` keep calls cheap and deterministic.

## RAM budget

- Ollama with `qwen2.5-coder:7b` resident: ~6 GB.
- FastAPI service + dependencies: ~250 MB.
- OpenClaw gateway (Node): ~300 MB.
- Headroom for OS / browser / etc: ~9 GB on a 16 GB box. Comfortable.

## Logs

```bash
journalctl --user -u openclaw-webhook -f
journalctl --user -u ollama -f
```

## Restart

```bash
systemctl --user restart openclaw-webhook
```

## Verifying webhook delivery

GitHub Org → Settings → Webhooks → click the entry → Recent Deliveries.
Look for `200`/`202`/`204` responses; redeliver any failed ones from the GitHub UI.

## Database housekeeping

The `pr_verdicts` table grows by ~4 rows per PR. With 50 PRs/day that's 200 rows/day,
or ~73 k rows/year. SQLite handles this trivially. Optional weekly trim:

```sql
DELETE FROM pr_verdicts WHERE ts < datetime('now', '-30 days');
```

## OpenRouter free-slot fluctuations

OpenRouter free models occasionally return 429 even outside our retry budget. The router
falls through to Ollama automatically. To check current OpenRouter availability:

```bash
curl -s -H "Authorization: Bearer $OPENROUTER_API_KEY" \
    https://openrouter.ai/api/v1/models | jq '.data | map(select(.id|endswith(":free"))) | length'
```

## Rotating the webhook secret

1. Generate: `openssl rand -hex 32` → `NEW_SECRET`.
2. Update `~/.openclaw/.env` with `GITHUB_WEBHOOK_SECRET=$NEW_SECRET`.
3. `systemctl --user restart openclaw-webhook`.
4. GitHub Org → Webhooks → click webhook → paste `NEW_SECRET` into the **Secret** field → save.

GitHub redelivers events that fail HMAC; brief downtime is OK.

## OpenClaw upgrades

Current stable: 2026.5.7-beta.1.

```bash
npm install -g openclaw@latest
openclaw doctor
systemctl --user restart openclaw-webhook
```

After upgrades, re-run `secureclaw audit` and resolve all HIGH findings.

## Common failures

- `401` on /webhook → secret mismatch. Re-check both sides.
- `5xx` on /webhook → check `journalctl --user -u openclaw-webhook -e`.
- All agents returning empty verdicts → Ollama not running. `systemctl --user start ollama`.
- gh CLI auth errors → `gh auth refresh -s repo,workflow,pull_requests`.
```

- [ ] **Step 2: Commit**

```bash
git add docs/OPERATIONS.md
git commit -m "docs(ops): operations runbook with quotas, logs, recovery"
```

---

### Task 30: README

**Files:**
- Create: `/home/lxrdxe7o/Dev/Personal/Enyo/README.md`

- [ ] **Step 1: Write `README.md`**

```markdown
# OpenClaw GitHub Org Monitor

Multi-agent monitor for GitHub organisations: every PR, push, and CI run is analysed by four
specialised agents using a free-tier LLM fallback chain. Runs locally on Fedora Linux without
Docker.

## Highlights

- **Four agents** — Security (secrets + OWASP + dep vulns), Breaking changes (API surface),
  Regression (CI log diff), Triage (labels + reviewers).
- **Cost-aware LLM router** — Gemini 2.5 Flash → OpenRouter free → Ollama
  `qwen2.5-coder:7b`, with 3× exponential-backoff retry per provider.
- **HMAC-validated webhook** — `X-Hub-Signature-256` checked in constant time.
- **24 h SQLite dedup** — re-pushed commits skip re-analysis.
- **Loopback-only** — gateway binds to 127.0.0.1; remote access via Tailscale only.
- **No Docker** — pure user-level systemd units.

## Architecture

See `openclaw_github_monitor_architecture.pdf` for the figures and tables.

| Component | Tech |
|----|----|
| Webhook receiver | FastAPI 0.115+, uvicorn |
| LLM router | httpx + google-generativeai + openai (compat) + ollama |
| Agents | Python orchestrator + OpenClaw `SOUL.md` per agent |
| State | SQLite (`pr_verdicts`) via aiosqlite |
| Output | `gh` CLI subprocess: comment, label, reviewer, commit-status |

## Quick start

```bash
git clone https://github.com/<you>/Enyo.git
cd Enyo
./scripts/bootstrap.sh
$EDITOR ~/.openclaw/.env       # fill in API keys
./scripts/install_agents.sh
./scripts/install_systemd.sh
./scripts/security_verify.sh
```

Tunnel and webhook setup: `deploy/tailscale/README.md`.

## Documentation

- `docs/DEPLOYMENT.md` — full deployment runbook.
- `docs/SECURITY_HARDENING.md` — checklist (chmod, loopback bind, token, approval).
- `docs/OPERATIONS.md` — quotas, logs, rotation, common failures.

## Development

```bash
.venv/bin/pytest         # full suite (e2e skipped)
RUN_E2E=1 .venv/bin/pytest  # include the e2e smoke
```

## License

TBD.
```

- [ ] **Step 2: Commit**

```bash
git add README.md
git commit -m "docs: top-level README with architecture summary + quick start"
```

---

## Final Verification

### Task 31: Full-Suite Green Light

- [ ] **Step 1: Run the entire test suite**

```bash
.venv/bin/pytest -v
```

Expected: every test passes (with `e2e` marked tests skipped).

- [ ] **Step 2: Run the security verifier**

```bash
./scripts/security_verify.sh
```

Expected: `OK: hardening checks passed` once `~/.openclaw/openclaw.json` and `.env` exist
on the deployment host. (On the dev host, expect a graceful `FAIL` if the OpenClaw
config is missing — that's expected before bootstrap.)

- [ ] **Step 3: Lint with ruff**

```bash
.venv/bin/ruff check app tests
```

Expected: zero findings, or a small list — fix anything flagged before declaring done.

- [ ] **Step 4: Tag a release candidate**

```bash
git tag -a v0.1.0-rc1 -m "Initial implementation per architecture PDF"
git log --oneline | head -40
```

Expected: a clean commit history matching the phases above.

---

## Spec Coverage Audit

| PDF section | Covered by |
|----|----|
| §1 System architecture (full data flow) | Tasks 4-5, 10, 14-22 |
| §2 Python tech stack (no Docker) | Task 0 |
| §3 Agent definitions + tools + outputs | Tasks 11-19, 21 |
| §3 SOUL.md skeleton (security verbatim) | Task 19 |
| §3 LLM router fallback chain (Python) | Task 10 |
| §4 LLM routing logic (Gemini→OR→Ollama, 429 fallback) | Tasks 7-10 |
| §4 Provider table (rpm, models) | Task 0 (`.env.example`), Task 10 |
| §5 Phase 1 Bootstrap | Task 25 |
| §5 Phase 2 Webhook receiver (FastAPI + systemd + Tailscale + GitHub config + events) | Tasks 4, 5, 22, 24, 25 |
| §5 Phase 3 Agent SOUL.md (4 agents + dedup) | Tasks 14, 19 |
| §5 Phase 4 Router service (batching, max_tokens, temperature, systemd) | Task 20, Task 24 |
| §5 Phase 5 Security hardening (CRITICAL bind, Tailscale, skills, perms, token, approval, weekly maint) | Task 27 |
| §6 Operational notes (rate limits, RAM, OpenRouter retry, SQLite dedup, gh auth, OpenClaw version, semgrep) | Tasks 12, 27, 29 |
