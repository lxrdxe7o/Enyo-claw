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
