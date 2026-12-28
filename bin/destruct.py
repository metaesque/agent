#!/usr/bin/env python3
"""Zero-CWD CLI splitting monolithic structure.json into taxonomy fragments."""

import argparse
import json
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

from mxy.agent import core, taxonomy  # HostPaths, ServiceCatalog  # noqa: E402


def buildParser() -> argparse.ArgumentParser:
    """Build zero-CWD CLI argument parser for taxonomy destructuring."""
    parser = argparse.ArgumentParser(
        description="Split monolithic structure.json into modular taxonomy JSON."
    )
    parser.add_argument(
        "-i",
        "--input",
        default=None,
        help="Override path to monolithic structure.json.",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Read structure.json and write modular service/plane/tier fragments."""
    args = buildParser().parse_args(argv)
    agent_root = core.HostPaths.inferAgentRoot(__file__)
    struct_path = (
        Path(args.input).expanduser().resolve()
        if args.input
        else (agent_root / "bin" / "structure.json")
    )
    if not struct_path.is_file():
        sys.stderr.write(f"FATAL: {struct_path} not found.\n")
        return 1

    print(f"Reading monolithic taxonomy from {struct_path}...")
    try:
        struct_data = json.loads(struct_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        sys.stderr.write(f"FATAL: Failed to parse {struct_path}: {exc}\n")
        return 1

    if not isinstance(struct_data, dict):
        sys.stderr.write(f"FATAL: Expected JSON object in {struct_path}.\n")
        return 1

    print("Destructuring taxonomy into modular JSON fragments...")
    catalog = taxonomy.ServiceCatalog(agent_root=agent_root)
    catalog.destructure(struct_data)
    print("SUCCESS: Meta(Agent) taxonomy has been modularized.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
