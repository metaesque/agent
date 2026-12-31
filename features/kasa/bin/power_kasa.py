#!/usr/bin/env python3
"""Zero-CWD CLI wrapper delegating Kasa HS300 export to hardware.KasaTelemetry."""

import asyncio
from pathlib import Path
import sys
from typing import Any, Dict, Mapping

_SCRIPT_DIR = Path(__file__).resolve().parent
_AGENT_ROOT = _SCRIPT_DIR.parents[2]
for _py_dir in (
    _AGENT_ROOT / "lib" / "python",
    _AGENT_ROOT.parent / "core" / "lib" / "python",
):
    if _py_dir.is_dir() and str(_py_dir) not in sys.path:
        sys.path.insert(0, str(_py_dir))

from mxy.agent import core, hardware  # HostPaths, KasaTelemetry  # noqa: E402


def _telemetry() -> hardware.KasaTelemetry:
    """Build zero-CWD KasaTelemetry bound to this agent repository."""
    return hardware.KasaTelemetry(agent_root=core.HostPaths.inferAgentRoot(__file__))


def is_control_plane() -> bool:
    """Delegate fail-closed control-plane check to hardware.KasaTelemetry."""
    return _telemetry().isControlPlane()


def get_hardware_registry() -> Dict[str, Dict[str, Any]]:
    """Delegate hardware registry loading to hardware.KasaTelemetry."""
    return _telemetry().loadRawDevices()


def save_device_registry(uid: str, data: Mapping[str, Any]) -> None:
    """Delegate hardware registry persistence to hardware.KasaTelemetry."""
    _telemetry().saveDevice(uid, data)


async def run_telegraf_export() -> None:
    """Run Kasa HS300 Telegraf export via hardware.KasaTelemetry."""
    await _telemetry().exportMetrics()


if __name__ == "__main__":
    asyncio.run(run_telegraf_export())
