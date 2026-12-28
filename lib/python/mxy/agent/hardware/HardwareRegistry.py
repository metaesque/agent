"""Zero-CWD hardware JSON registry loader, saver, and typed asset factory."""

import os
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Sequence

from mxy.agent import core  # HostPaths
from mxy.core import platform  # AtomicUtf8Io

from .ComputeNode import ComputeNode
from .Device import Device


class HardwareRegistry:
    """Loads and persists hardware JSON records under METACLAW_CONFIG."""

    NODE_TYPES: frozenset[str] = frozenset({"node", "compute_node"})

    def __init__(
        self,
        agent_root: Optional[str | Path] = None,
        config_dir: Optional[str | Path] = None,
        environ: Optional[Mapping[str, str]] = None,
    ) -> None:
        """Bind agent root, optional explicit config directory, and env seam."""
        self.environ: Mapping[str, str] = (
            environ if environ is not None else os.environ
        )
        self.agent_root: Path = (
            Path(agent_root).expanduser().resolve()
            if agent_root is not None
            else core.HostPaths.inferAgentRoot(environ=self.environ)
        )
        self._explicit_cfg: Optional[Path] = (
            Path(config_dir).expanduser().resolve()
            if config_dir is not None
            else None
        )

    def hardwareDir(self) -> Path:
        """Resolve METACLAW_CONFIG hardware directory across nested/direct layouts."""
        cfg_dir = (
            self._explicit_cfg
            if self._explicit_cfg is not None
            else core.HostPaths.resolveConfigDir(
                self.agent_root, environ=self.environ
            )
        )
        direct_hw = cfg_dir / "hardware"
        nested_hw = cfg_dir / "data" / "hardware"
        if direct_hw.is_dir() and not nested_hw.is_dir():
            return direct_hw
        return nested_hw

    def loadRaw(self) -> Dict[str, Dict[str, Any]]:
        """Load all valid hardware JSON records keyed by filename stem UID."""
        hw_dir = self.hardwareDir()
        registry: Dict[str, Dict[str, Any]] = {}
        if not hw_dir.is_dir():
            return registry
        for json_path in sorted(hw_dir.rglob("*.json")):
            if not json_path.is_file():
                continue
            try:
                loaded = platform.AtomicUtf8Io.readJson(json_path, default=None)
            except (OSError, ValueError):
                continue
            if isinstance(loaded, dict):
                registry[json_path.stem] = loaded
        return registry

    def saveDevice(
        self,
        uid: str,
        data: Mapping[str, Any],
        create_missing: bool = False,
    ) -> Optional[Path]:
        """Persist updated device dictionary back to its hardware JSON file."""
        hw_dir = self.hardwareDir()
        target_name = f"{uid}.json"
        if hw_dir.is_dir():
            for cand in sorted(hw_dir.rglob(target_name)):
                if cand.is_file():
                    platform.AtomicUtf8Io.writeJsonAtomic(cand, dict(data))
                    return cand
        if not create_missing:
            return None
        subdir = (
            "node"
            if str(data.get("type") or "") in self.NODE_TYPES
            else str(data.get("type") or "misc")
        )
        dest = hw_dir / subdir / target_name
        dest.parent.mkdir(parents=True, exist_ok=True)
        platform.AtomicUtf8Io.writeJsonAtomic(dest, dict(data))
        return dest

    @classmethod
    def buildDevice(cls, uid: str, data: Mapping[str, Any]) -> Device:
        """Instantiate ComputeNode or base Device from a hardware record."""
        dtype = str(data.get("type") or "").strip().lower()
        if dtype in cls.NODE_TYPES:
            return ComputeNode(uid, data)
        return Device(uid, data)

    def loadDevices(self) -> Dict[str, Device]:
        """Instantiate typed Device and ComputeNode objects for all records."""
        raw_map = self.loadRaw()
        return {
            uid: self.buildDevice(uid, rec) for uid, rec in raw_map.items()
        }

    def findNode(self, host_or_uid: str) -> Optional[Device]:
        """Match a device by UID, name, or short hostname case-insensitively."""
        needle = str(host_or_uid or "").strip().lower()
        if not needle:
            return None
        short = needle.split(".", 1)[0]
        devices = self.loadDevices()
        if needle in devices:
            return devices[needle]
        if short in devices:
            return devices[short]
        for uid, dev in devices.items():
            candidates = {uid.lower(), dev.name.lower()}
            if needle in candidates or short in candidates:
                return dev
        return None

    def mapProfileNodes(
        self, profile_nodes: Sequence[Mapping[str, Any]]
    ) -> Dict[str, Dict[str, Any]]:
        """Cross-reference profile.json nodes against static hardware JSON records."""
        hw_map = self.loadRaw()
        lower_by_name = {
            str(rec.get("name") or "").strip().lower(): rec
            for rec in hw_map.values()
            if isinstance(rec, dict) and str(rec.get("name") or "").strip()
        }
        matched: Dict[str, Dict[str, Any]] = {}
        for node in profile_nodes:
            hostname = str(node.get("hostname") or "").strip()
            if not hostname:
                continue
            short = hostname.lower().split(".", 1)[0]
            if hostname in hw_map:
                matched[hostname] = hw_map[hostname]
            elif short in hw_map:
                matched[hostname] = hw_map[short]
            elif hostname.lower() in lower_by_name:
                matched[hostname] = lower_by_name[hostname.lower()]
            elif short in lower_by_name:
                matched[hostname] = lower_by_name[short]
        return matched
