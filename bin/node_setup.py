#!/usr/bin/env python3
"""Zero-CWD local node hardware profile matcher and ClawDisk mesh launcher."""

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

from mxy.agent import core, hardware  # HardwareRegistry, HostPaths  # noqa: E402


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Match current host in HardwareRegistry and run ClawDisk when applicable."""
    _ = argv
    agent_root = core.HostPaths.inferAgentRoot(__file__)
    print("==================================================")
    print(" Meta(Agent) Node Initialization")
    print("==================================================")

    hostname = socket.gethostname()
    print(f"Initializing node: {hostname}")

    registry = hardware.HardwareRegistry(agent_root=agent_root)
    my_device = registry.findNode(hostname)
    if my_device is None:
        print(
            f"WARNING: Hostname '{hostname}' not found in hardware registry. "
            "Skipping node-specific setup."
        )
        return 0

    print(f"Device profile matched: {my_device.uid} ({my_device.device_type})")
    if my_device.device_type in ("node", "compute_node"):
        clawdisk_script = (
            agent_root / "features" / "clawdisk" / "bin" / "clawdisk_setup.py"
        )
        if clawdisk_script.is_file():
            print(f"Executing ClawDisk storage mesh for {my_device.uid}...")
            subprocess.run(
                [sys.executable, str(clawdisk_script), my_device.uid],
                check=True,
            )
            print("ClawDisk setup verified.")
        else:
            print("ClawDisk feature not found. Skipping storage mesh setup.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
