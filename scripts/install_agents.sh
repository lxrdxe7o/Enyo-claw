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
