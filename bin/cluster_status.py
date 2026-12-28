#!/usr/bin/env python3
"""Zero-CWD cluster Git SHA parity and optional service status CLI."""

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
    """Build zero-CWD argument parser for cluster Git parity and status checks."""
    parser = argparse.ArgumentParser(
        description="Verify cluster Git SHA parity and optional service health."
    )
    parser.add_argument(
        "--profile", default=None, help="Override path to cluster profile.json."
    )
    parser.add_argument(
        "--fetch",
        action="store_true",
        help="Run git fetch origin on each repository before comparing SHAs.",
    )
    parser.add_argument(
        "--services",
        action="store_true",
        help="Include per-node accessible disk and container status dumps.",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Print raw SSH probe output and per-node service diagnostics.",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Execute quiet cluster Git parity table and optional service diagnostics."""
    args = buildParser().parse_args(argv)
    agent_root = core.HostPaths.inferAgentRoot(__file__)
    syncer = core.ClusterSyncer(agent_root=agent_root)
    try:
        result = syncer.statusCluster(
            profile_path=args.profile,
            fetch_remote=bool(args.fetch),
            show_services=bool(args.services),
            verbose=bool(args.verbose),
        )
    except (FileNotFoundError, ValueError) as exc:
        sys.stderr.write(f"FATAL: {exc}\n")
        return 1
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
