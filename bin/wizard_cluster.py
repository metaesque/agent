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
from typing import Any, Mapping, Optional, Sequence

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


def _isVllmNode(node: Mapping[str, Any]) -> bool:
    """Return True when a profile node runs the distributed vLLM runner."""
    providers = node.get("providers") or {}
    runner = providers.get("runner") if isinstance(providers, Mapping) else None
    if isinstance(runner, str) and "vllm" in runner.lower():
        return True
    if isinstance(runner, (list, tuple)):
        if any("vllm" in str(item).lower() for item in runner):
            return True
    for key in ("vllm_node_rank", "vllm_headless", "vllm"):
        if node.get(key) is not None:
            return True
    return False


def _vllmRankInfo(node: Mapping[str, Any], implicit_rank: int) -> tuple[bool, int]:
    """Return (is_worker, rank) for one vLLM node using explicit or implicit rank."""
    vllm_cfg = node.get("vllm") if isinstance(node.get("vllm"), Mapping) else {}
    headless = bool(
        node.get("headless")
        or node.get("vllm_headless")
        or vllm_cfg.get("headless")
    )
    raw_rank = None
    for cand in (
        node.get("vllm_node_rank"),
        node.get("node_rank"),
        vllm_cfg.get("node_rank"),
        vllm_cfg.get("rank"),
    ):
        if cand is not None:
            raw_rank = cand
            break
    try:
        rank = int(raw_rank) if raw_rank is not None else implicit_rank
    except (TypeError, ValueError):
        rank = implicit_rank
    return (headless or rank > 0), rank


def orderWizardNodes(nodes: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """Order headless/worker vLLM nodes before rank-0 head while keeping others fixed."""
    ordered = list(nodes)
    vllm_slots: list[int] = []
    vllm_entries: list[tuple[bool, int, int, Mapping[str, Any]]] = []
    for idx, node in enumerate(ordered):
        if not isinstance(node, Mapping) or not _isVllmNode(node):
            continue
        is_worker, rank = _vllmRankInfo(node, len(vllm_slots))
        vllm_slots.append(idx)
        vllm_entries.append((is_worker, rank, idx, node))
    if len(vllm_entries) <= 1:
        return ordered
    vllm_entries.sort(key=lambda item: (0 if item[0] else 1, item[1], item[2]))
    for slot_idx, entry in zip(vllm_slots, vllm_entries):
        ordered[slot_idx] = entry[3]
    return ordered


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

    for node in orderWizardNodes(profile.get("nodes", [])):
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
