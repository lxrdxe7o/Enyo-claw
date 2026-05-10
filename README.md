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
