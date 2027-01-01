#!/usr/bin/env python3
"""Zero-CWD CLI synchronizing state/agent/profile.json across cluster nodes."""

import argparse
import getpass
import json
import os
from pathlib import Path
import shlex
import socket
import subprocess
import sys
from typing import Optional, Sequence

_SCRIPT_DIR = Path(__file__).resolve().parent
_AGENT_ROOT = _SCRIPT_DIR.parent
for _py_dir in (
    _AGENT_ROOT / "lib" / "python",
    _AGENT_ROOT.parent / "core" / "lib" / "python",
):
    if _py_dir.is_dir() and str(_py_dir) not in sys.path:
        sys.path.insert(0, str(_py_dir))

from mxy.agent import core  # HostPaths  # noqa: E402


def getLocalIp() -> str:
    """Return primary outbound IPv4 address or 127.0.0.1 fallback."""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.connect(("8.8.8.8", 80))
        ip_addr = str(sock.getsockname()[0])
        sock.close()
        return ip_addr
    except OSError:
        return "127.0.0.1"


def buildParser() -> argparse.ArgumentParser:
    """Build zero-CWD CLI argument parser for sync_cluster.py."""
    parser = argparse.ArgumentParser(
        description="Synchronize state/agent/profile.json across cluster nodes."
    )
    parser.add_argument(
        "--profile",
        default=None,
        help="Optional explicit override path to profile.json.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print rsync commands without executing them.",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Rsync evacuated profile.json to ~/state/agent/ across remote nodes."""
    args = buildParser().parse_args(argv)
    agent_root = core.HostPaths.inferAgentRoot(__file__)
    profile_path = core.HostPaths.resolveProfilePath(
        agent_root, profile_path=args.profile
    )
    if not profile_path.is_file():
        print(
            f"[Cluster Sync] ERROR: profile.json not found at {profile_path}. "
            "Run bin/sysprofile.py first."
        )
        return 1

    try:
        profile = json.loads(profile_path.read_text(encoding="utf-8"))
    except ValueError:
        print("[Cluster Sync] ERROR: profile.json is corrupted.")
        return 1

    local_ip = getLocalIp()
    local_host = socket.gethostname()
    default_user = os.environ.get("USER") or getpass.getuser()
    ssh_key = Path.home() / ".ssh" / "id_ed25519_metaesque"
    ssh_parts = [
        "ssh",
        "-o",
        "StrictHostKeyChecking=accept-new",
        "-o",
        "LogLevel=ERROR",
    ]
    if ssh_key.is_file():
        ssh_parts.extend(["-i", str(ssh_key)])
    ssh_expr = " ".join(shlex.quote(p) for p in ssh_parts)

    targets: list[tuple[str, str]] = []
    for node in profile.get("nodes", []):
        node_ip = str((node.get("hardware") or {}).get("ip_address") or "")
        node_host = str(node.get("hostname") or "")
        node_user = str(node.get("ssh_user") or default_user)
        if (
            node_ip
            and node_ip not in ("127.0.0.1", local_ip)
            and node_host != local_host
        ):
            targets.append((node_user, node_ip))

    if not targets:
        print("[Cluster Sync] No remote nodes found in profile.json.")
        return 0

    remote_rsync = (
        "mkdir -p ~/state/agent && "
        "rm -f ~/workspace/src/projects/agent/profile.json ~/repo/profile.json && "
        "rsync"
    )
    print(f"[Cluster Sync] Pushing {profile_path} from {local_host}...")
    for user, ip_addr in sorted(set(targets)):
        cmd = [
            "rsync",
            "-avz",
            "-e",
            ssh_expr,
            f"--rsync-path={remote_rsync}",
            str(profile_path),
            f"{user}@{ip_addr}:~/state/agent/profile.json",
        ]
        if args.dry_run:
            print(f"[DRY RUN] {' '.join(cmd)}")
            continue
        print(f"  -> Syncing to {ip_addr}...")
        try:
            subprocess.run(cmd, check=True)
            print(f"  -> SUCCESS: Synced to {ip_addr}")
        except subprocess.CalledProcessError as exc:
            print(f"  -> FAILED: Could not sync to {ip_addr}: {exc}")
            return 1

    print("[Cluster Sync] Complete. Run 'make cluster-apply' to enact changes.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
