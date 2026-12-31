#!/usr/bin/env python3
"""
ClawDisk Setup
Configures local mounts, NFS exports, and AutoFS mesh maps for distributed storage.
Operates as a modular MetaClaw Feature to prevent God-Object bloat in lib.devices.
"""
import json
import os
import platform
import shutil
import subprocess
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple
from pathlib import Path
import socket
import sys

_SCRIPT_DIR = Path(__file__).resolve().parent
_AGENT_ROOT = _SCRIPT_DIR.parents[2]
for _py_dir in (
    _AGENT_ROOT / "lib" / "python",
    _AGENT_ROOT.parent / "core" / "lib" / "python",
):
    if _py_dir.is_dir() and str(_py_dir) not in sys.path:
        sys.path.insert(0, str(_py_dir))

from mxy.agent import core, hardware  # ClawDiskManager, HostPaths


def setup_clawdisk(my_uid: str) -> None:
    """Delegate ClawDisk setup to zero-CWD hardware.ClawDiskManager."""
    agent_root = core.HostPaths.inferAgentRoot(__file__)
    hardware.ClawDiskManager(agent_root=agent_root).setupNode(my_uid)

if __name__ == "__main__":
    node_uid = sys.argv[1] if len(sys.argv) > 1 else socket.gethostname().lower()
    setup_clawdisk(node_uid)
