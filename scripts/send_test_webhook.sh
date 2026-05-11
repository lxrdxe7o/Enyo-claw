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
