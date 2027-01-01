#!/usr/bin/env python3
"""Zero-CWD CLI to execute a Make target across all configured cluster nodes."""

import argparse
import getpass
import json
import os
from pathlib import Path
import shlex
import socket
import subprocess
import sys
from typing import Mapping, Optional, Sequence

_SCRIPT_DIR = Path(__file__).resolve().parent
_AGENT_ROOT = _SCRIPT_DIR.parent
for _py_dir in (
    _AGENT_ROOT / "lib" / "python",
    _AGENT_ROOT.parent / "core" / "lib" / "python",
):
    if _py_dir.is_dir() and str(_py_dir) not in sys.path:
        sys.path.insert(0, str(_py_dir))

from mxy.agent import core  # HostPaths  # noqa: E402


def isDumbTerminal(environ: Optional[Mapping[str, str]] = None) -> bool:
    """Return True inside Emacs subshells, TRAMP pipes, or TERM=dumb."""
    env = environ if environ is not None else os.environ
    term = str(env.get("TERM") or "").strip().lower()
    if not sys.stdout.isatty() or term in ("", "dumb"):
        return True
    return bool(env.get("INSIDE_EMACS") or env.get("NO_COLOR"))


def buildParser() -> argparse.ArgumentParser:
    """Build zero-CWD argument parser for distributed Make target execution."""
    parser = argparse.ArgumentParser(
        description="Execute a Meta(Agent) Make target across all cluster nodes."
    )
    parser.add_argument(
        "target",
        metavar="MAKE_TARGET",
        help="Target defined in agent/Makefile to invoke on each node.",
    )
    parser.add_argument(
        "--profile",
        default=None,
        help="Optional explicit path override for cluster profile.json.",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Run requested Make target locally and over SSH across profile.json nodes."""
    args = buildParser().parse_args(argv)
    agent_root = core.HostPaths.inferAgentRoot(__file__)
    profile_path = core.HostPaths.resolveProfilePath(
        agent_root, profile_path=args.profile
    )
    if not profile_path.is_file():
        sys.stderr.write(
            f"FATAL: No profile.json found at {profile_path}. Run make setup first.\n"
        )
        return 1

    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    local_host = socket.gethostname()
    default_user = os.environ.get("USER") or getpass.getuser()
    ssh_key = Path.home() / ".ssh" / "id_ed25519_metaesque"
    target_q = shlex.quote(args.target)
    dumb = isDumbTerminal()

    for node in profile.get("nodes", []):
        hostname = node.get("hostname")
        ip_addr = (node.get("hardware") or {}).get("ip_address")
        user = node.get("ssh_user") or default_user
        print(
            f"\n[Cluster Exec] Executing 'make {args.target}' on "
            f"{hostname} ({ip_addr})...",
            flush=True,
        )
        print("-" * 60, flush=True)

        if hostname == local_host:
            subprocess.run(["make", "-C", str(agent_root), args.target], check=False)
        else:
            cmd = ["ssh"]
            if not dumb:
                cmd.append("-t")
            cmd.extend(
                ["-o", "StrictHostKeyChecking=accept-new", "-o", "LogLevel=ERROR"]
            )
            if ssh_key.is_file():
                cmd.extend(["-i", str(ssh_key)])
            env_prefix = "TERM=dumb NO_COLOR=1 " if dumb else ""
            remote_sh = (
                "if [ -f ~/workspace/src/projects/agent/Makefile ]; then "
                "cd ~/workspace/src/projects/agent; else cd ~/repo; fi && "
                f"{env_prefix}make {target_q}"
            )
            cmd.extend([f"{user}@{ip_addr}", remote_sh])
            subprocess.run(cmd, check=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
