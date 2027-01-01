#!/usr/bin/env python3
"""Zero-CWD cluster Git fast-forward, config rsync, and SHA parity CLI."""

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

from mxy.agent import core  # ClusterSyncer, HostPaths  # noqa: E402


def buildParser() -> argparse.ArgumentParser:
    """Build zero-CWD argument parser for distributed pull synchronization."""
    parser = argparse.ArgumentParser(
        description="Fast-forward Git worktrees, sync config, and verify SHA parity."
    )
    parser.add_argument(
        "--profile", default=None, help="Override path to cluster profile.json."
    )
    parser.add_argument(
        "--hard",
        action="store_true",
        help="Force git reset --hard to origin branch on each node.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Probe cluster worktrees without pulling or running rsync.",
    )
    parser.add_argument(
        "--skip-config",
        action="store_true",
        help="Skip rsyncing METACLAW_CONFIG directory to remote nodes.",
    )
    parser.add_argument(
        "--local-url",
        default=None,
        help="Git URL for private local overlay repo (sparse-clones if absent).",
    )
    parser.add_argument(
        "--sparse-dirs",
        default="config,agent",
        help="Comma-separated sparse-checkout dirs for local overlay clones.",
    )
    parser.add_argument(
        "--skip-local",
        action="store_true",
        help="Skip local overlay repository probing and synchronization.",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Print per-node raw SSH, Git, and rsync command output.",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Execute distributed cluster Git pull, config rsync, and SHA parity gate."""
    args = buildParser().parse_args(argv)
    agent_root = core.HostPaths.inferAgentRoot(__file__)
    syncer = core.ClusterSyncer(agent_root=agent_root)
    sparse_dirs = tuple(
        d.strip() for d in str(args.sparse_dirs or "").split(",") if d.strip()
    )
    try:
        result = syncer.syncCluster(
            profile_path=args.profile,
            force_hard=bool(args.hard),
            dry_run=bool(args.dry_run),
            skip_config=bool(args.skip_config),
            verbose=bool(args.verbose),
            local_url=args.local_url,
            sparse_dirs=sparse_dirs,
            skip_local=bool(args.skip_local),
        )
    except (FileNotFoundError, ValueError) as exc:
        sys.stderr.write(f"FATAL: {exc}\n")
        return 1
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
