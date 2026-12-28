#!/usr/bin/env python3
"""Zero-CWD CLI entrypoint for Meta(Agent) node service orchestration."""

import argparse
from pathlib import Path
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

from mxy.agent import core  # HostPaths, NodeOrchestrator  # noqa: E402


def buildParser() -> argparse.ArgumentParser:
    """Build zero-CWD CLI argument parser for orchestrate.py."""
    parser = argparse.ArgumentParser(
        description="Reconcile local node symlinks, 0600 secrets, and cluster DNS."
    )
    parser.add_argument(
        "--profile",
        default=None,
        help="Optional explicit path to profile.json.",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Run NodeOrchestrator reconciliation against profile.json."""
    args = buildParser().parse_args(argv)
    agent_root = core.HostPaths.inferAgentRoot(__file__)
    orch = core.NodeOrchestrator(agent_root=agent_root)
    res = orch.reconcile(profile_path=args.profile)
    if not res.get("ok"):
        reason = res.get("reason")
        if reason == "missing_profile":
            print("[Orchestrator] No profile.json found. Run sysprofile.py first.")
        else:
            print(
                f"[Orchestrator] FATAL: Node '{res.get('hostname')}' "
                "not found in profile.json."
            )
        return 0
    print(
        f"[Orchestrator] Successfully mapped {res['mapped_count']} local services.\n"
        "Distributed DNS (.env.cluster) generated."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
