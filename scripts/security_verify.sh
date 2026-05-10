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
