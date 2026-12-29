#!/usr/bin/env python3
"""Zero-CWD OpenClaw Control UI browser launcher and device pairing watcher."""

import argparse
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time
from typing import List, Optional, Sequence
import webbrowser

_SERVICE_DIR = Path(__file__).resolve().parent
_AGENT_ROOT = _SERVICE_DIR.parents[2]
for _py_dir in (
    _AGENT_ROOT / "lib" / "python",
    _AGENT_ROOT.parent / "core" / "lib" / "python",
):
    if _py_dir.is_dir() and str(_py_dir) not in sys.path:
        sys.path.insert(0, str(_py_dir))

from mxy.agent import core  # HostPaths  # noqa: E402

UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
    re.IGNORECASE,
)


def buildParser() -> argparse.ArgumentParser:
    """Build zero-CWD CLI parser for OpenClaw UI pairing auto-approval."""
    parser = argparse.ArgumentParser(
        description="Launch OpenClaw UI URL and auto-approve device pairing."
    )
    parser.add_argument(
        "url",
        help="Target OpenClaw Control UI URL including authentication token.",
    )
    return parser


def isHeadless(agent_root: Path) -> bool:
    """Return True when local node is marked headless in profile.json or OS."""
    prof_path = core.HostPaths.resolveProfilePath(agent_root)
    if prof_path.is_file():
        try:
            profile = json.loads(prof_path.read_text(encoding="utf-8"))
            hostname = socket.gethostname()
            for node in profile.get("nodes") or []:
                if node.get("hostname") == hostname:
                    return bool(
                        (node.get("hardware") or {}).get("headless", False)
                    )
        except (OSError, ValueError):
            pass

    if sys.platform == "linux":
        if not os.environ.get("DISPLAY") and not os.environ.get(
            "WAYLAND_DISPLAY"
        ):
            return True
    return False


def getPendingUuids() -> List[str]:
    """Query openclaw-gateway container for pending device pairing UUIDs."""
    try:
        res = subprocess.run(
            [
                "docker",
                "exec",
                "openclaw-gateway",
                "openclaw",
                "devices",
                "list",
                "--json",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode != 0:
            return []
        data = json.loads(res.stdout)
    except (OSError, ValueError) as exc:
        print(f"[Auto-Approve] JSON parsing error: {exc}", flush=True)
        return []

    found: set[str] = set()
    for item in data.get("pending") or []:
        if not isinstance(item, dict):
            continue
        req_id = item.get("requestId")
        if isinstance(req_id, str) and UUID_RE.match(req_id):
            found.add(req_id)
        else:
            for val in item.values():
                if isinstance(val, str) and UUID_RE.match(val):
                    found.add(val)
    return sorted(found)


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Open or print dashboard URL and approve pending pairing requests."""
    args = buildParser().parse_args(argv)
    agent_root = core.HostPaths.inferAgentRoot(_SERVICE_DIR)

    if isHeadless(agent_root):
        bar = "=" * 80
        print(f"\n{bar}\nPLEASE MANUALLY NAVIGATE TO: {args.url}\n{bar}")
        print("\n[INSTRUCTIONS]")
        print("1. Open the URL above in your browser to initiate pairing.")
        print("2. This watcher will approve the pending UUID automatically.")
        print("3. Once approved below, click Connect in your browser.\n")
        input("Press <Enter> once the URL has been loaded in your browser... ")
    else:
        print(f"\n[Auto-Approve] Launching browser to: {args.url}")
        webbrowser.open(args.url)

    print("\n[Auto-Approve] Starting watch loop...", flush=True)
    approved = 0
    for _ in range(15):
        for req_id in getPendingUuids():
            print(
                f"\n[Auto-Approve] Approving pending device ({req_id})...",
                flush=True,
            )
            res = subprocess.run(
                [
                    "docker",
                    "exec",
                    "openclaw-gateway",
                    "openclaw",
                    "devices",
                    "approve",
                    req_id,
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            if "Approved" in res.stdout:
                print(
                    f"[Auto-Approve] Successfully approved {req_id}",
                    flush=True,
                )
                approved += 1
            else:
                print(
                    f"[Auto-Approve] Approval failed: {res.stdout}",
                    flush=True,
                )
        if approved > 0:
            print("\n[Auto-Approve] Device pairing complete.", flush=True)
            return 0
        time.sleep(2)

    print(
        "\n[Auto-Approve] Watch loop finished with no pending requests.",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
