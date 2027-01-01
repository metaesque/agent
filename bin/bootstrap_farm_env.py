#!/usr/bin/env python3
"""Zero-CWD transactional farm uv, ~/.bashrc, and venv bootstrap CLI."""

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

from mxy.agent import core  # FarmEnvBootstrapper, HostPaths  # noqa: E402


def buildParser() -> argparse.ArgumentParser:
    """Build zero-CWD argument parser for transactional farm env bootstrap."""
    parser = argparse.ArgumentParser(
        description="Audit or bootstrap uv, ~/.bashrc METAXY_ROOT, and venvs."
    )
    mode_grp = parser.add_mutually_exclusive_group()
    mode_grp.add_argument(
        "--dry-run",
        action="store_true",
        help="Audit remote nodes without mutating ~/.bashrc or installing uv.",
    )
    mode_grp.add_argument(
        "--apply",
        action="store_true",
        help="Install uv, back up/migrate ~/.bashrc, and run make install-env.",
    )
    parser.add_argument(
        "--profile", default=None, help="Override path to cluster profile.json."
    )
    parser.add_argument(
        "--nodes",
        default=None,
        help="Comma-separated hostnames to target (default: all profile nodes).",
    )
    parser.add_argument(
        "--metaxy-root",
        default=None,
        help="Override remote METAXY_ROOT path (default: $HOME/workspace/src/projects).",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Print per-node raw SSH stdout and stderr.",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Execute dry-run or apply transactional bootstrap across farm nodes."""
    args = buildParser().parse_args(argv)
    agent_root = core.HostPaths.inferAgentRoot(__file__)
    boot = core.FarmEnvBootstrapper(agent_root=agent_root)
    selected = (
        [n.strip() for n in str(args.nodes).split(",") if n.strip()]
        if args.nodes
        else None
    )
    try:
        result = boot.bootstrapCluster(
            profile_path=args.profile,
            apply=bool(args.apply),
            nodes_filter=selected,
            metaxy_root_expr=args.metaxy_root,
            verbose=bool(args.verbose),
        )
    except (FileNotFoundError, ValueError) as exc:
        sys.stderr.write(f"FATAL: {exc}\n")
        return 1
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
