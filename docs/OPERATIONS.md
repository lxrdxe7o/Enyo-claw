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
