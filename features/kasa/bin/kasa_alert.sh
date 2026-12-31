#!/usr/bin/env bash
set -euo pipefail

# Watchdog script to monitor Kasa power telemetry freshness in VictoriaMetrics.
# Submits an alert to a Google Chat webhook if kasa_power_watts is stale.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" >/dev/null 2>&1 && pwd)"
FRAMEWORK_ROOT="$(cd "$SCRIPT_DIR/../../.." && pwd)"
DEFAULT_STATE_DIR="$(cd "$FRAMEWORK_ROOT/../../../.." 2>/dev/null && pwd)/state/agent"

for env_cand in \
    "${AGENT_STATE_DIR:-$DEFAULT_STATE_DIR}/.env" \
    "${AGENT_STATE_DIR:-$DEFAULT_STATE_DIR}/.env.cluster" \
    "${SCRIPT_DIR}/.env"; do
    if [ -f "$env_cand" ]; then
        set -a
        # shellcheck disable=SC1090
        source "$env_cand"
        set +a
    fi
done

if [ -z "${WEBHOOK_URL:-}" ]; then
    echo "Error: WEBHOOK_URL is not set." >&2
    exit 1
fi

VM_HOST="${ACTIVE_TSDB_HOST:-127.0.0.1}"
VM_PORT="${VICTORIAMETRICS_PORT:-8428}"
VM_URL="${VICTORIAMETRICS_URL:-http://${VM_HOST}:${VM_PORT}}"
STALE_THRESHOLD="${KASA_ALERT_STALE_SEC:-120}"

VM_RESP="$(curl -fsS --max-time 5 \
    --get --data-urlencode 'query=max(timestamp(kasa_power_watts))' \
    "${VM_URL%/}/api/v1/query" 2>/dev/null || true)"

LAST_POLL="$(python3 -c '
import json, sys
try:
    data = json.loads(sys.argv[1])
    res = data.get("data", {}).get("result") or []
    print(int(float(res[0]["value"][1])) if res else 0)
except Exception:
    print(0)
' "$VM_RESP")"

NOW="$(date +%s)"
DIFF=$((NOW - LAST_POLL))

if [ "$LAST_POLL" -eq 0 ] || [ "$DIFF" -gt "$STALE_THRESHOLD" ]; then
    MESSAGE="Kasa Power Telemetry Alert: No kasa_power_watts sample in VictoriaMetrics (${VM_URL}) for ${DIFF} seconds."
    PAYLOAD="$(python3 -c 'import json, sys; print(json.dumps({"text": sys.argv[1]}))' "$MESSAGE")"
    curl -fsS -X POST \
        -H "Content-Type: application/json" \
        -d "$PAYLOAD" \
        "$WEBHOOK_URL" > /dev/null
fi
