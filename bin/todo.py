#!/usr/bin/env python3
"""Zero-CWD roadmap viewer and service taxonomy metadata validator."""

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


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Print current roadmap document and validate service taxonomy fields."""
    _ = argv
    agent_root = core.HostPaths.inferAgentRoot(__file__)
    bar = "=" * 80
    print(bar)
    print(" CURRENT ROADMAP")
    print(bar)

    roadmap_candidates = (
        agent_root / "docs" / "ROADMAP.md",
        agent_root / "docs" / "legacy" / "ROADMAP.md",
    )
    roadmap_path = next((p for p in roadmap_candidates if p.is_file()), None)
    if roadmap_path is not None:
        print(roadmap_path.read_text(encoding="utf-8"))
    else:
        print("ROADMAP.md not found.")

    print("\n" + bar)
    print(" TAXONOMY VALIDATION (MISSING DATA)")
    print(bar)
    catalog = taxonomy.ServiceCatalog(agent_root=agent_root)
    catalog.validate(emit=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
