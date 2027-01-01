#!/usr/bin/env python3
"""Zero-CWD CLI to pull per-node hardware JSON files back into METACLAW_CONFIG."""

import argparse
import getpass
import json
import os
from pathlib import Path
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


def getSshKey(home_dir: Optional[Path] = None) -> Optional[str]:
    """Return MetaClaw deployment SSH key path when available on disk."""
    base_home = home_dir if home_dir is not None else Path.home()
    key = base_home / ".ssh" / "id_ed25519_metaesque"
    return str(key) if key.is_file() else None


def buildParser() -> argparse.ArgumentParser:
    """Build zero-CWD CLI argument parser for fetch_hardware_state.py."""
    parser = argparse.ArgumentParser(
        description="Pull remote node hardware JSON files into METACLAW_CONFIG."
    )
    parser.add_argument(
        "--profile", default=None, help="Override path to profile.json."
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Print rsync commands only."
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Pull remote hardware/node/<host>.json records into METACLAW_CONFIG."""
    args = buildParser().parse_args(argv)
    agent_root = core.HostPaths.inferAgentRoot(__file__)
    profile_path = core.HostPaths.resolveProfilePath(
        agent_root, profile_path=args.profile
    )
    if not profile_path.is_file():
        print(
            f"FATAL: profile.json not found at {profile_path}. "
            "Run make setup first."
        )
        return 1

    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    local_host = socket.gethostname()
    ssh_key = getSshKey()
    config_dir = core.HostPaths.resolveConfigDir(agent_root)
    local_node_dir = config_dir / "data" / "hardware" / "node"
    local_node_dir.mkdir(parents=True, exist_ok=True)
    print(f"Synchronizing remote hardware state back to: {local_node_dir}")

    default_user = os.environ.get("USER") or getpass.getuser()
    for node in profile.get("nodes", []):
        hostname = node.get("hostname", "")
        ip = (node.get("hardware") or {}).get("ip_address", "")
        user = node.get("ssh_user") or default_user
        if not hostname or hostname == local_host or not ip or ip == "127.0.0.1":
            continue
        print(
            f"\n[Pull Config] Pulling hardware configuration from "
            f"{hostname} ({ip})..."
        )
        ssh_opts = "ssh -o StrictHostKeyChecking=accept-new -o LogLevel=ERROR"
        if ssh_key:
            ssh_opts += f" -i {ssh_key}"
        remote_dir = "~/local" if config_dir.name == "local" else "~/config"
        remote_file = f"{remote_dir}/data/hardware/node/{hostname}.json"
        cmd = [
            "rsync",
            "-avz",
            "-e",
            ssh_opts,
            f"{user}@{ip}:{remote_file}",
            f"{local_node_dir}/",
        ]
        if args.dry_run:
            print(f"  [DRY RUN] {' '.join(cmd)}")
            continue
        try:
            subprocess.run(cmd, check=True)
        except subprocess.CalledProcessError as exc:
            print(f"  -> FAILED: Could not fetch from {hostname}. Error: {exc}")

    print("\nSUCCESS: Hardware state synchronized to local config drop-zone.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
