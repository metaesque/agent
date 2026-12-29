#!/usr/bin/env bash
set -euo pipefail

# Captures and diffs openclaw.json in evacuated state/agent before and after UI edits.
if [ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ]; then
    echo "Usage: compare_config.sh [save|diff]"
    exit 0
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
AGENT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
MXY_PY_PATH="$AGENT_ROOT/lib/python:$AGENT_ROOT/../core/lib/python"

STATE_DIR="$(PYTHONPATH="$MXY_PY_PATH" python3 -c "from mxy.agent import core; print(core.HostPaths.resolveAgentStateDir('$AGENT_ROOT'))" 2>/dev/null || echo "$AGENT_ROOT/../../../../state/agent")"
STATE_CFG="$STATE_DIR/services/gateways/openclaw/config/openclaw.json"
LEGACY_CFG="$AGENT_ROOT/services/gateways/openclaw/config/openclaw.json"

if [ -f "$STATE_CFG" ] || [ ! -f "$LEGACY_CFG" ]; then
    CONFIG_PATH="$STATE_CFG"
else
    CONFIG_PATH="$LEGACY_CFG"
fi
BACKUP_PATH="${CONFIG_PATH}.bak"

if [ ! -f "$CONFIG_PATH" ]; then
    echo "Error: $CONFIG_PATH not found. Is the gateway service running?"
    exit 1
fi

case "${1:-}" in
    save)
        cp "$CONFIG_PATH" "$BACKUP_PATH"
        echo "Saved baseline config to $BACKUP_PATH."
        ;;
    diff)
        if [ ! -f "$BACKUP_PATH" ]; then
            echo "No backup found. Run 'compare_config.sh save' first."
            exit 1
        fi
        echo "--- Config Changes Made by Agent Provider ---"
        if command -v git >/dev/null 2>&1; then
            git diff --no-index "$BACKUP_PATH" "$CONFIG_PATH" || true
        else
            diff -u "$BACKUP_PATH" "$CONFIG_PATH" || true
        fi
        ;;
    *)
        echo "Usage: compare_config.sh [save|diff]"
        exit 1
        ;;
esac
