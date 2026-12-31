"""Unit tests for mxy.agent.hardware.KasaTelemetry fail-closed control plane."""

import asyncio
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from typing import Any, Dict, List

PROJECT_ROOT = Path(__file__).resolve().parents[5]
PROJECTS_ROOT = PROJECT_ROOT.parent
for _lib in (
    PROJECT_ROOT / "lib" / "python",
    PROJECTS_ROOT / "core" / "lib" / "python",
):
    if _lib.is_dir() and str(_lib) not in sys.path:
        sys.path.insert(0, str(_lib))

from mxy.agent import hardware  # KasaTelemetry  # noqa: E402


class _FakeEnergy:
    """Offline Kasa energy module double."""

    def __init__(self, watts: float, volts: float, amps: float) -> None:
        self.current_consumption = watts
        self.voltage = volts
        self.current = amps


class _FakePlug:
    """Offline Kasa strip child outlet double."""

    def __init__(self, watts: float, volts: float = 120.5, amps: float = 0.5) -> None:
        self.modules = {"energy": _FakeEnergy(watts, volts, amps)}


class _FakeStrip:
    """Offline Kasa HS300 strip double."""

    device_type = "strip"

    def __init__(self, mac: str, children: List[_FakePlug]) -> None:
        self.mac = mac
        self.children = children
        self.updated = False

    async def update(self) -> None:
        self.updated = True


class _FakeDiscover:
    """Offline Kasa Discover double returning pre-seeded strip fixtures."""

    def __init__(self, by_ip: Dict[str, _FakeStrip]) -> None:
        self._by_ip = by_ip

    async def discover_single(self, ip: str, timeout: int = 2) -> Any:
        return self._by_ip.get(ip)

    async def discover(self, timeout: int = 2) -> Dict[str, Any]:
        return dict(self._by_ip)


class _StubType:
    """Stub DeviceType enum matching _FakeStrip."""

    Strip = "strip"


class _StubMod:
    """Stub Module enum matching _FakePlug."""

    Energy = "energy"


class TestKasaTelemetry(unittest.TestCase):
    """Verify fail-closed isControlPlane, ARP lookup, and Influx line output."""

    @staticmethod
    def _scaffold(base: Path, write_profile: bool = True) -> tuple[Path, Path, Path]:
        """Build synthetic nested agent_root, state/agent, and hardware JSON."""
        parent = base / "mc"
        agent_root = parent / "workspace" / "src" / "projects" / "agent"
        (agent_root / "bin").mkdir(parents=True)
        hw_node = parent / "local" / "data" / "hardware" / "node"
        hw_pow = parent / "local" / "data" / "hardware" / "power"
        hw_node.mkdir(parents=True)
        hw_pow.mkdir(parents=True)
        (hw_node / "control.json").write_text(
            json.dumps(
                {
                    "name": "control",
                    "type": "node",
                    "price": {"purchased": {"date": "2026-01-01"}},
                }
            ),
            encoding="utf-8",
        )
        (hw_pow / "kasa1.json").write_text(
            json.dumps(
                {
                    "type": "power_strip",
                    "mac_address": "AA:BB:CC:DD:EE:FF",
                    "ip_address": "10.0.0.50",
                    "plugs": {"0": "control", "1": "spark1"},
                }
            ),
            encoding="utf-8",
        )
        state_dir = parent / "state" / "agent"
        state_dir.mkdir(parents=True)
        if write_profile:
            (state_dir / "profile.json").write_text(
                json.dumps(
                    {
                        "nodes": [
                            {
                                "hostname": "control",
                                "planes": ["control"],
                                "hardware": {"ip_address": "100.64.0.10"},
                            },
                            {
                                "hostname": "spark1",
                                "planes": ["compute"],
                                "hardware": {"ip_address": "100.64.0.20"},
                            },
                        ]
                    }
                ),
                encoding="utf-8",
            )
        return agent_root, state_dir, hw_node

    def test_isControlPlane_absent(self) -> None:
        """Fail closed to False when profile.json is missing on disk."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            agent_root, _st, _hw = self._scaffold(base, write_profile=False)
            kasa = hardware.KasaTelemetry(
                agent_root=agent_root,
                environ={},
                hostname="control",
                hostfs_root=base / "no_hostfs",
            )
            self.assertFalse(kasa.isControlPlane())

    def test_isControlPlane_roles(self) -> None:
        """Return True on control plane host and False on compute-only host."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            agent_root, _st, _hw = self._scaffold(base, write_profile=True)
            ctrl = hardware.KasaTelemetry(
                agent_root=agent_root,
                environ={},
                hostname="control",
                hostfs_root=base / "no_hostfs",
            )
            comp = hardware.KasaTelemetry(
                agent_root=agent_root,
                environ={},
                hostname="spark1",
                hostfs_root=base / "no_hostfs",
            )
            self.assertTrue(ctrl.isControlPlane())
            self.assertFalse(comp.isControlPlane())

    def test_findIpInArpTable(self) -> None:
        """Resolve IPv4 address from Linux ARP table matching normalized MAC."""
        with tempfile.TemporaryDirectory() as td:
            arp = Path(td).resolve() / "arp"
            arp.write_text(
                "IP address       HW type     Flags       HW address            Mask     Device\n"
                "10.0.0.55        0x1         0x2         aa:bb:cc:dd:ee:ff     *        eth0\n",
                encoding="utf-8",
            )
            kasa = hardware.KasaTelemetry(
                agent_root=Path(td).resolve(), environ={}, arp_paths=[arp]
            )
            self.assertEqual(kasa.findIpInArpTable("AA-BB-CC-DD-EE-FF"), "10.0.0.55")
            self.assertIsNone(kasa.findIpInArpTable("UNKNOWN"))

    def test_emitHardwareMetadata(self) -> None:
        """Emit host_metadata lines only for purchased compute nodes."""
        buf = io.StringIO()
        with tempfile.TemporaryDirectory() as td:
            kasa = hardware.KasaTelemetry(
                agent_root=Path(td).resolve(), environ={}, stream=buf
            )
            lines = kasa.emitHardwareMetadata(
                {
                    "control": {"type": "node", "price": {"purchased": {"date": "2026-01-01"}}},
                    "unbought": {"type": "node", "price": {}},
                    "kasa1": {"type": "power_strip"},
                }
            )
            self.assertEqual(lines, ["host_metadata,host=control active=1i"])
            out = buf.getvalue()
            self.assertTrue("host_metadata,host=control active=1i" in out)

    def test_flow_exportMetrics(self) -> None:
        """Export host_metadata and kasa_power lines on control plane only."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            agent_root, _st, _hw = self._scaffold(base, write_profile=True)
            strip = _FakeStrip(
                "aa-bb-cc-dd-ee-ff", [_FakePlug(42.5, 121.0, 0.35), _FakePlug(120.0)]
            )
            out_buf = io.StringIO()
            kasa = hardware.KasaTelemetry(
                agent_root=agent_root,
                environ={},
                hostname="control",
                hostfs_root=base / "no_hostfs",
                arp_paths=[],
                discover_cls=_FakeDiscover({"10.0.0.50": strip}),
                device_type_cls=_StubType,
                module_cls=_StubMod,
                stream=out_buf,
                err_stream=io.StringIO(),
            )
            lines = asyncio.run(kasa.exportMetrics())
            joined = "\n".join(lines)
            self.assertTrue(strip.updated)
            self.assertTrue("host_metadata,host=control active=1i" in joined)
            self.assertTrue("kasa_power,device=control watts=42.500" in joined)
            self.assertTrue("kasa_power,device=spark1 watts=120.000" in joined)


if __name__ == "__main__":
    unittest.main()
