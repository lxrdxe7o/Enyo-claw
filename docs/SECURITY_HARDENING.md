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
