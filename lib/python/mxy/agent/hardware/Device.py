"""Base hardware asset model covering nodes, storage, networking, and power."""

from typing import Any, Dict, List, Mapping, Optional


class Device:
    """Represents a physical or logical infrastructure asset from hardware JSON."""

    def __init__(self, uid: str, data: Optional[Mapping[str, Any]] = None) -> None:
        """Bind device UID and normalize hardware metadata dictionary."""
        raw = dict(data) if isinstance(data, Mapping) else {}
        self.uid: str = str(uid)
        self.data: Dict[str, Any] = raw
        self.name: str = str(raw.get("name") or self.uid)
        self.device_type: str = str(raw.get("type") or "unknown")
        self.location: str = str(raw.get("location") or "Unknown")

    @property
    def ip(self) -> Optional[str]:
        """Return configured IPv4 or Tailscale address when present."""
        val = self.data.get("ip_address") or self.data.get("ip")
        return str(val) if val else None

    def info(self) -> Dict[str, str]:
        """Return summary identity, type, and location metadata dictionary."""
        return {
            "uid": self.uid,
            "name": self.name,
            "type": self.device_type,
            "location": self.location,
        }

    def macAddress(self) -> Optional[str]:
        """Return normalized uppercase colon-delimited MAC address if present."""
        raw = self.data.get("mac_address")
        if not raw:
            return None
        return str(raw).strip().upper().replace("-", ":")

    def plugs(self) -> Dict[str, str]:
        """Return outlet index to device UID mapping for smart power strips."""
        raw = self.data.get("plugs")
        if not isinstance(raw, Mapping):
            return {}
        return {str(k): str(v) for k, v in raw.items()}

    def mounts(self) -> List[Dict[str, Any]]:
        """Return configured filesystem mount descriptors for storage assets."""
        raw = self.data.get("mounts")
        if not isinstance(raw, list):
            return []
        return [dict(item) for item in raw if isinstance(item, Mapping)]
