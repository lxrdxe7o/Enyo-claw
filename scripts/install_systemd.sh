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
