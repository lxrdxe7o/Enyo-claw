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
