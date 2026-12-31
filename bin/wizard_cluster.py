#!/usr/bin/env python3
"""Zero-CWD distributed cluster wizard-batch deployment runner."""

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


def buildParser() -> argparse.ArgumentParser:
    """Build zero-CWD argument parser for distributed cluster wizard deployment."""
    parser = argparse.ArgumentParser(
        description="Deploy wizard-batch sequentially across all cluster nodes."
    )
    parser.add_argument(
        "--profile",
        default=None,
        help="Optional explicit path override for cluster profile.json.",
    )
    return parser


def getRequiredSshKey() -> str:
    """Return deployment SSH private key path or raise FileNotFoundError."""
    key_path = Path.home() / ".ssh" / "id_ed25519_metaesque"
    if not key_path.is_file():
        raise FileNotFoundError(f"Required SSH key not found at {key_path}")
    return str(key_path)


def buildSshCmd(
    ssh_key: str, ssh_user: str, ip_addr: str, remote_sh: str
) -> list[str]:
    """Build interactive OpenSSH argv with accept-new host key verification."""
    return [
        "ssh",
        "-i",
        ssh_key,
        "-o",
        "StrictHostKeyChecking=accept-new",
        "-o",
        "LogLevel=ERROR",
        "-t",
        f"{ssh_user}@{ip_addr}",
        remote_sh,
    ]

def main(argv: Optional[Sequence[str]] = None) -> int:
    """Run make wizard-batch locally and over SSH across profile.json nodes."""
    args = buildParser().parse_args(argv)
    print("==================================================")
    print(" MetaClaw Distributed Wizard Bootstrapper")
    print("==================================================")

    agent_root = core.HostPaths.inferAgentRoot(__file__)
    profile_path = core.HostPaths.resolveProfilePath(
        agent_root, profile_path=args.profile
    )
    if not profile_path.is_file():
        sys.stderr.write(
            f"FATAL: profile.json not found at {profile_path}. Run make setup first.\n"
        )
        return 1

    try:
        ssh_key = getRequiredSshKey()
    except FileNotFoundError as exc:
        sys.stderr.write(f"FATAL: {exc}\n")
        return 1

    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    local_host = socket.gethostname()
    default_user = os.environ.get("USER") or getpass.getuser()

    for node in profile.get("nodes", []):
        hostname = node.get("hostname")
        is_local = hostname == local_host
        role_lbl = "Local" if is_local else "Remote"
        print(f"\n[Wizard] Provisioning node: {hostname} ({role_lbl})")
        print("-" * 60)

        if is_local:
            res = subprocess.run(
                ["make", "-C", str(agent_root), "wizard-batch"], check=False
            )
            if res.returncode != 0:
                sys.stderr.write(f"FATAL: Local wizard-batch failed on {hostname}.\n")
                return 1
        else:
            ip_addr = str((node.get("hardware") or {}).get("ip_address") or "")
            ssh_user = str(node.get("ssh_user") or default_user)
            remote_sh = (
                "if [ -f ~/workspace/src/projects/agent/Makefile ]; then "
                "cd ~/workspace/src/projects/agent; else cd ~/repo; fi && "
                "make wizard-batch"
            )
            ssh_cmd = buildSshCmd(ssh_key, ssh_user, ip_addr, remote_sh)
            res = subprocess.run(ssh_cmd, check=False)
            if res.returncode != 0:
                sys.stderr.write(
                    f"FATAL: Remote wizard-batch failed on {hostname} "
                    f"(rc={res.returncode}).\n"
                )
                return 1

    print("\n==================================================")
    print(" SUCCESS: Cluster-wide wizard-batch complete.")
    print("==================================================")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
