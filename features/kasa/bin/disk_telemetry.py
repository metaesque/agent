#!/usr/bin/env python3
"""Zero-CWD local and external SSD Influx Line Protocol exporter for Telegraf."""

import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from typing import Any, Optional, Sequence, Set

_SCRIPT_DIR = Path(__file__).resolve().parent
_AGENT_ROOT = _SCRIPT_DIR.parents[2]
for _py_dir in (
    _AGENT_ROOT / "lib" / "python",
    _AGENT_ROOT.parent / "core" / "lib" / "python",
):
    if _py_dir.is_dir() and str(_py_dir) not in sys.path:
        sys.path.insert(0, str(_py_dir))

from mxy.agent import core, hardware  # HardwareRegistry, HostPaths  # noqa: E402


def getAttachedUuids() -> Set[str]:
    """Return lowercase block-device UUIDs physically attached to this host."""
    attached: Set[str] = set()
    try:
        res = subprocess.run(
            ["lsblk", "-J", "-o", "NAME,UUID"],
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode != 0 or not res.stdout.strip():
            return attached
        data = json.loads(res.stdout)
    except (OSError, ValueError):
        return attached

    def walkBlocks(blocks: Sequence[Any]) -> None:
        for blk in blocks:
            if not isinstance(blk, dict):
                continue
            uuid = blk.get("uuid")
            if uuid:
                attached.add(str(uuid).lower())
            children = blk.get("children")
            if isinstance(children, list):
                walkBlocks(children)

    walkBlocks(data.get("blockdevices") or [])
    return attached


def _emitStatvfs(metric_device: str, mount_path: str) -> None:
    """Emit one disk_telemetry Influx line when mount_path statvfs succeeds."""
    try:
        st = os.statvfs(mount_path)
    except OSError:
        return
    total = int(st.f_blocks * st.f_frsize)
    free = int(st.f_bavail * st.f_frsize)
    if total <= 0:
        return
    used = total - free
    percent = (used / total) * 100.0
    print(
        f"disk_telemetry,device={metric_device} "
        f"used_bytes={used}i,total_bytes={total}i,used_percent={percent:.2f}"
    )


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Export root and attached external SSD capacity lines for current host."""
    _ = argv
    agent_root = core.HostPaths.inferAgentRoot(__file__)
    cfg_dir = core.HostPaths.resolveConfigDir(agent_root)
    hostfs_cfg = Path(f"/hostfs{cfg_dir}")
    if not cfg_dir.is_dir() and hostfs_cfg.is_dir():
        cfg_dir = hostfs_cfg

    devices = hardware.HardwareRegistry(
        agent_root=agent_root, config_dir=cfg_dir
    ).loadDevices()
    cur_host = socket.gethostname().lower()
    attached_uuids = getAttachedUuids()

    for uid, dev in devices.items():
        if dev.device_type in ("node", "compute_node"):
            if cur_host in uid.lower() or cur_host in dev.name.lower():
                root_mp = "/hostfs" if os.path.exists("/hostfs") else "/"
                _emitStatvfs(f"{uid}_root", root_mp)
        elif dev.device_type == "ssd":
            for mount in dev.mounts():
                uuid = str(mount.get("uuid") or "").lower()
                mp = str(mount.get("mountpoint") or "")
                if not uuid or not mp or uuid not in attached_uuids:
                    continue
                host_mp = f"/hostfs{mp}"
                target_mp = host_mp if os.path.exists(host_mp) else mp
                _emitStatvfs(uid, target_mp)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
