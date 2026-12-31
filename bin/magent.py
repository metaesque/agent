#!/usr/bin/env python3
"""Zero-CWD Meta(Agent) CLI entrypoint for cluster sync, setup, and diagnostics."""

import importlib.util
import inspect
import json
from typing import Any, Dict, List, Optional, Sequence, Tuple
import argparse
from pathlib import Path
import sys
from typing import Dict, Optional, Sequence, Tuple

_SCRIPT_DIR = Path(__file__).resolve().parent
_AGENT_ROOT = _SCRIPT_DIR.parent
for _py_dir in (
    _AGENT_ROOT / "lib" / "python",
    _AGENT_ROOT.parent / "core" / "lib" / "python",
):
    if _py_dir.is_dir() and str(_py_dir) not in sys.path:
        sys.path.insert(0, str(_py_dir))

from mxy.agent import core  # AgentCli, HostPaths  # noqa: E402

SUBCOMMAND_SCRIPTS: Dict[str, Tuple[str, str]] = {
    "status": (
        "cluster_status.py",
        "Verify cluster Git SHA parity and optional service health.",
    ),
    "pull": (
        "pull_sync.py",
        "Fast-forward cluster Git worktrees, sync config, and check SHA parity.",
    ),
    "setup": (
        "cluster_setup.py",
        "Profile cluster hardware topology and configure 0600 secrets.",
    ),
    "orchestrate": (
        "orchestrate.py",
        "Reconcile local node service symlinks and .env.cluster DNS.",
    ),
    "symlinks": (
        "orchestrate.py",
        "Alias for orchestrate local service symlink reconciliation.",
    ),
    "env": (
        "env_instantiate.py",
        "Instantiate .env templates or migrate legacy secrets to SecretStore.",
    ),
    "todo": (
        "todo.py",
        "Display roadmap and validate service taxonomy metadata.",
    ),
}


def buildParser() -> argparse.ArgumentParser:
    """Delegate top-level parser construction to core.AgentCli."""
    return core.AgentCli.buildParser()



def runDoctor(agent_root: Path, argv: Sequence[str]) -> int:
    """Delegate magent doctor to core.AgentCli."""
    return core.AgentCli(agent_root=agent_root).runDoctor(argv)


def runSecrets(agent_root: Path, argv: Sequence[str]) -> int:
    """Delegate magent secrets to core.AgentCli."""
    return core.AgentCli(agent_root=agent_root).runSecrets(argv)


def runTopology(agent_root: Path, argv: Sequence[str]) -> int:
    """Delegate magent topology to core.AgentCli."""
    return core.AgentCli(agent_root=agent_root).runTopology(argv)


def runHarness(agent_root: Path, argv: Sequence[str]) -> int:
    """Delegate magent harness to core.AgentCli."""
    return core.AgentCli(agent_root=agent_root).runHarness(argv)


def runCli(argv: Optional[Sequence[str]] = None) -> int:
    """Execute magent CLI via zero-CWD core.AgentCli."""
    agent_root = core.HostPaths.inferAgentRoot(__file__)
    return core.AgentCli(agent_root=agent_root).run(argv)


def main() -> int:
    """CLI entrypoint returning POSIX exit status."""
    return runCli()


if __name__ == "__main__":
    raise SystemExit(main())
