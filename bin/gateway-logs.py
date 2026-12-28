#!/usr/bin/env python3
"""Zero-CWD OpenClaw Gateway container JSONL log formatter."""

import argparse
from datetime import datetime, timezone
import json
import subprocess
import sys
from typing import Optional, Sequence


def buildParser() -> argparse.ArgumentParser:
    """Build zero-CWD argument parser for OpenClaw Gateway log inspection."""
    parser = argparse.ArgumentParser(
        description="Fetch and format recent JSONL log entries from openclaw-gateway."
    )
    parser.add_argument(
        "-n",
        "--lines",
        type=int,
        default=15,
        help="Number of trailing log lines to read from the gateway container.",
    )
    parser.add_argument(
        "--container",
        default="openclaw-gateway",
        help="Docker container name hosting OpenClaw Gateway.",
    )
    parser.add_argument(
        "--date",
        default=None,
        help="Optional UTC YYYY-MM-DD override for the daily log filename.",
    )
    return parser


def _formatLogLine(line: str) -> str:
    """Format one OpenClaw JSONL log record or fall back to raw line output."""
    try:
        data = json.loads(line)
    except json.JSONDecodeError:
        return f"RAW: {line}"

    meta = data.get("_meta") or {}
    timestamp = data.get("time", "UNKNOWN_TIME")
    level = meta.get("logLevelName", "INFO")
    raw_name = str(meta.get("name") or "unknown")
    if raw_name.startswith("{"):
        try:
            subsystem = json.loads(raw_name).get("subsystem", "gateway")
        except json.JSONDecodeError:
            subsystem = raw_name
    else:
        subsystem = raw_name

    numeric_keys = sorted(
        (k for k in data.keys() if str(k).isdigit()), key=lambda k: int(k)
    )
    parts = [
        json.dumps(data[k]) if isinstance(data[k], dict) else str(data[k])
        for k in numeric_keys
    ]
    return f"[{timestamp}] [{level}] [{subsystem}] {' | '.join(parts)}"


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Tail and pretty-print OpenClaw Gateway logs from the active container."""
    args = buildParser().parse_args(argv)
    date_str = args.date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    log_file = f"/tmp/openclaw/openclaw-{date_str}.log"
    cmd = ["docker", "exec", args.container, "tail", "-n", str(args.lines), log_file]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError) as exc:
        err_detail = getattr(exc, "stderr", None) or str(exc)
        sys.stderr.write(
            "FATAL: Failed to fetch logs from OpenClaw gateway.\n"
            f"Command: {' '.join(cmd)}\nError: {err_detail}\n"
        )
        return 1

    print(f"\n--- Cleaned Gateway Logs ({log_file}) ---\n")
    for raw_line in result.stdout.splitlines():
        clean = raw_line.strip()
        if clean:
            print(_formatLogLine(clean))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
