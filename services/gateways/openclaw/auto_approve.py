#!/usr/bin/env python3
"""Zero-CWD OpenClaw Control UI browser launcher and gated device pairing tool."""

import argparse
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time
from typing import Callable, List, Optional, Sequence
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
    """Build zero-CWD CLI parser for gated OpenClaw device pairing."""
    parser = argparse.ArgumentParser(
        description="Launch OpenClaw UI URL and approve confirmed device pairing."
    )
    parser.add_argument(
        "url",
        help="Target OpenClaw Control UI URL including authentication token.",
    )
    parser.add_argument(
        "--approve-first",
        action="store_true",
        default=False,
        help="Approve strictly the first pending device UUID without prompting.",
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
        print(f"[Pairing] JSON parsing error: {exc}", flush=True)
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


def confirmDevice(
    req_id: str,
    approve_first: bool = False,
    input_fn: Callable[[str], str] = input,
) -> bool:
    """Return True when --approve-first is active or operator enters y/yes."""
    if approve_first:
        return True
    try:
        answer = input_fn(f"Approve pending device {req_id}? [y/N]: ")
    except EOFError:
        return False
    return answer.strip().lower() in {"y", "yes"}


def approveDevice(req_id: str) -> bool:
    """Approve one pending device UUID inside openclaw-gateway."""
    print(f"\n[Pairing] Approving pending device ({req_id})...", flush=True)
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
        print(f"[Pairing] Successfully approved {req_id}", flush=True)
        return True
    print(f"[Pairing] Approval failed: {res.stdout}", flush=True)
    return False


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Open or print dashboard URL and approve explicitly confirmed devices."""
    args = buildParser().parse_args(argv)
    agent_root = core.HostPaths.inferAgentRoot(_SERVICE_DIR)

    if isHeadless(agent_root):
        bar = "=" * 80
        print(f"\n{bar}\nPLEASE MANUALLY NAVIGATE TO: {args.url}\n{bar}")
        print("\n[INSTRUCTIONS]")
        print("1. Open the URL above in your browser to initiate pairing.")
        print("2. Confirm the displayed device UUID when prompted below.")
        print("3. Once approved, click Connect in your browser.\n")
        input("Press <Enter> once the URL has been loaded in your browser... ")
    else:
        print(f"\n[Pairing] Launching browser to: {args.url}")
        webbrowser.open(args.url)

    print("\n[Pairing] Watching for pending device pairing requests...", flush=True)
    declined: set[str] = set()
    for _ in range(15):
        for req_id in getPendingUuids():
            if req_id in declined:
                continue
            if not confirmDevice(req_id, approve_first=args.approve_first):
                print(f"[Pairing] Skipped device {req_id}.", flush=True)
                declined.add(req_id)
                continue
            if approveDevice(req_id):
                print("\n[Pairing] Device pairing complete.", flush=True)
                return 0
        time.sleep(2)

    print("\n[Pairing] Watch loop finished with no approved requests.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
