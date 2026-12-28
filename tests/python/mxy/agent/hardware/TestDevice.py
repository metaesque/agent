"""Unit tests for mxy.agent.hardware.Device metadata and power/mount helpers."""

from pathlib import Path
import sys
import unittest

PROJECT_ROOT = Path(__file__).resolve().parents[5]
PROJECTS_ROOT = PROJECT_ROOT.parent
for _lib in (
    PROJECT_ROOT / "lib" / "python",
    PROJECTS_ROOT / "core" / "lib" / "python",
):
    if _lib.is_dir() and str(_lib) not in sys.path:
        sys.path.insert(0, str(_lib))

from mxy.agent import hardware  # Device  # noqa: E402


class TestDevice(unittest.TestCase):
    """Verifies Device identity defaults, MAC normalization, plugs, and mounts."""

    def test_info_defaults(self) -> None:
        """Populate fallback name, type, and location when data is sparse."""
        dev = hardware.Device("t7_shield", {})
        self.assertEqual(
            dev.info(),
            {
                "uid": "t7_shield",
                "name": "t7_shield",
                "type": "unknown",
                "location": "Unknown",
            },
        )
        self.assertIsNone(dev.ip)

    def test_info_explicit(self) -> None:
        """Preserve explicit name, type, location, and IP metadata."""
        dev = hardware.Device(
            "sw1",
            {
                "name": "Core Switch",
                "type": "network",
                "location": "Rack A",
                "ip_address": "10.99.0.2",
            },
        )
        self.assertEqual(dev.name, "Core Switch")
        self.assertEqual(dev.device_type, "network")
        self.assertEqual(dev.location, "Rack A")
        self.assertEqual(dev.ip, "10.99.0.2")

    def test_macAddress(self) -> None:
        """Normalize hyphenated lowercase MAC strings to uppercase colons."""
        strip = hardware.Device("kasa1", {"mac_address": "aa-bb-cc-dd-ee-ff"})
        self.assertEqual(strip.macAddress(), "AA:BB:CC:DD:EE:FF")
        self.assertIsNone(hardware.Device("plain", {}).macAddress())

    def test_plugs(self) -> None:
        """Return stringified outlet index to device UID mapping."""
        strip = hardware.Device(
            "kasa1",
            {"type": "power", "plugs": {0: "control", "1": "compute"}},
        )
        self.assertEqual(strip.plugs(), {"0": "control", "1": "compute"})
        self.assertEqual(hardware.Device("ups", {"type": "power"}).plugs(), {})

    def test_mounts(self) -> None:
        """Return defensive copies of valid mount dictionaries."""
        ssd = hardware.Device(
            "nvme_ext",
            {
                "type": "ssd",
                "mounts": [{"uuid": "abcd-1234", "mountpoint": "/mnt/data"}],
            },
        )
        mounts = ssd.mounts()
        self.assertEqual(len(mounts), 1)
        self.assertEqual(mounts[0]["uuid"], "abcd-1234")


if __name__ == "__main__":
    unittest.main()
