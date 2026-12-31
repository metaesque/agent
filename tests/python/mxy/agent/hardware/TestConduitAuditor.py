"""Unit tests for mxy.agent.hardware.ConduitAuditor classification and tables."""

import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from typing import Any, Dict, Optional, Tuple

PROJECT_ROOT = Path(__file__).resolve().parents[5]
PROJECTS_ROOT = PROJECT_ROOT.parent
for _lib in (
    PROJECT_ROOT / "lib" / "python",
    PROJECTS_ROOT / "core" / "lib" / "python",
):
    if _lib.is_dir() and str(_lib) not in sys.path:
        sys.path.insert(0, str(_lib))

from mxy.agent import hardware  # ConduitAuditor, ConduitProber  # noqa: E402


class _FakeProber(hardware.ConduitProber):
    """Offline ConduitProber double returning deterministic local telemetry."""

    def probeLocalPayload(
        self, sample_mb: int, skip_disk: bool = False, details: bool = False
    ) -> Dict[str, Any]:
        return {
            "nics": [{"iface": "eth0", "speed_mbps": 2500, "mtu": 1500, "ips": ["10.0.0.10"], "roce": None}],
            "gateway": {"gw_ip": "10.0.0.1", "iface": "eth0"},
            "hubs": [{"port": "1", "speed_mbps": 10000}],
            "storage": [
                {
                    "dev": "/dev/sda1",
                    "uuid": "SSD-UUID-1",
                    "mountpoint": "/mnt/cluster/ext/t9",
                    "usb_mbps": 10000,
                    "host_port_mbps": 10000,
                    "hub_mbps": None,
                    "via_hub": False,
                    "actual_mbs": 915.0,
                    "probe": "dd",
                }
            ],
        }

    def measureGatewayRttMs(self, gw_ip: str) -> Optional[float]:
        return 0.4

    def measureWanDownMbs(
        self, sample_mb: int = 32, details: bool = False
    ) -> Tuple[Optional[float], str]:
        return 110.0, "https"


class TestConduitAuditor(unittest.TestCase):
    """Verify formatting, 3-segment classification, row assembly, and TextTable."""

    def test_emitProgress(self) -> None:
        """Write TERM=dumb-safe progress line with two-decimal elapsed seconds."""
        buf = io.StringIO()
        hardware.ConduitAuditor.emitProgress(buf, "cable_dac -> 11800 MB/s [rdma]", 2.35)
        text = buf.getvalue()
        self.assertTrue("[conduits] cable_dac" in text)
        self.assertTrue("(2.35s)" in text)

    def test_formatNegotiated(self) -> None:
        """Format net GbE, DAC speed/MTU, and USB Mb/s strings compactly."""
        self.assertEqual(hardware.ConduitAuditor.formatNegotiated(2500, "net"), "2.5GbE")
        self.assertEqual(hardware.ConduitAuditor.formatNegotiated(10000, "net"), "10GbE")
        self.assertEqual(hardware.ConduitAuditor.formatNegotiated(200000, "dac", 9000), "200G/m9000")
        self.assertEqual(hardware.ConduitAuditor.formatNegotiated(480, "usb"), "USB 480M")

    def test_formatUsbTier(self) -> None:
        """Map Mb/s link speeds into compact USB tier tags."""
        self.assertEqual(hardware.ConduitAuditor.formatUsbTier(20000), "USB20G")
        self.assertEqual(hardware.ConduitAuditor.formatUsbTier(480), "USB480M")
        self.assertEqual(hardware.ConduitAuditor.formatUsbTier(None), "USB")

    def test_resolveTheoreticalMbs(self) -> None:
        """Convert Gbps links and PCIe NVMe specs into decimal MB/s."""
        self.assertEqual(hardware.ConduitAuditor.resolveTheoreticalMbs("dac", {"speed_gbps": 200}), 25000.0)
        self.assertEqual(hardware.ConduitAuditor.resolveTheoreticalMbs("net", {"speed_gbps": 10}), 1250.0)
        self.assertEqual(
            hardware.ConduitAuditor.resolveTheoreticalMbs("ssd", {"arch": "nvme", "read_speed_gbps": 7.0}),
            7000.0,
        )

    def test_classifyConduit_usb(self) -> None:
        """Distinguish USB2 cable bottlenecks, USB2 host ports, and 10G caps."""
        self.assertEqual(
            hardware.ConduitAuditor.classifyConduit(39.0, 1050.0, 480, None, 1250.0, 1050.0),
            "USB2-CABLE!",
        )
        self.assertEqual(
            hardware.ConduitAuditor.classifyConduit(39.0, 60.0, 480, None, 60.0, 1050.0),
            "USB2-PORT!",
        )
        self.assertEqual(
            hardware.ConduitAuditor.classifyConduit(915.0, 1250.0, 10000, None, 1250.0, 2000.0),
            "10G-CAP(73%)",
        )
        self.assertEqual(
            hardware.ConduitAuditor.classifyConduit(960.0, 2000.0, 10000),
            "10G-HOSTCAP",
        )

    def test_classifyConduit_mtu(self) -> None:
        """Flag 200GbE DAC links constrained by 1500-byte MTU."""
        self.assertEqual(
            hardware.ConduitAuditor.classifyConduit(None, 25000.0, 200000, 1500),
            "MTU-1500",
        )
        self.assertEqual(
            hardware.ConduitAuditor.classifyConduit(10000.0, 25000.0, 200000, 1500),
            "MTU1500(40%)",
        )

    def test_renderConduitTable_widths(self) -> None:
        """Enforce <=80 cols in compact mode and <=160 cols in --details mode."""
        rows = [
            hardware.ConduitAuditor.makeRow(
                "t9_2tb_black", "control/dir", "control:USB10G", 1250.0,
                "USB4-40G", 5000.0, "t9_2tb_:USB20G", 2000.0,
                "USB 10000M", 1250.0, 915.0, "ddx2", "10G-CAP(73%)",
            ),
            hardware.ConduitAuditor.makeRow(
                "t7_1tb_gray", "control/dir", "control:USB10G", 1250.0,
                "USB4-40G", 5000.0, "t7_1tb_:USB10G", 1050.0,
                "USB 480M", 60.0, 42.0, "ddx2", "USB2-CABLE!",
            ),
        ]
        compact = hardware.ConduitAuditor.renderConduitTable(rows, details=False)
        self.assertTrue(all(len(ln) <= 80 for ln in compact.splitlines()))
        detailed = hardware.ConduitAuditor.renderConduitTable(rows, details=True)
        dlines = detailed.splitlines()
        self.assertTrue("THEO MB/s" in dlines[1])
        self.assertTrue("LIVE MB/s" in dlines[1])
        self.assertTrue(all(len(ln) <= 160 for ln in dlines))

    def test_flow_collectClusterRows(self) -> None:
        """Assemble gateway, WAN, LAN, USB hub, and SSD rows offline."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            parent = base / "mc"
            agent_root = parent / "workspace" / "src" / "projects" / "agent"
            (agent_root / "bin").mkdir(parents=True)
            ssd_dir = parent / "local" / "data" / "hardware" / "ssd"
            ssd_dir.mkdir(parents=True)
            (ssd_dir / "t9_2tb.json").write_text(
                json.dumps(
                    {
                        "type": "ssd",
                        "read_speed_gbps": 16.0,
                        "mounts": [{"uuid": "SSD-UUID-1", "mountpoint": "/mnt/cluster/ext/t9"}],
                    }
                ),
                encoding="utf-8",
            )
            auditor = hardware.ConduitAuditor(
                agent_root=agent_root,
                environ={},
                prober=_FakeProber(),
                hostname="control",
                home_dir=base,
            )
            rows = auditor.collectClusterRows(
                sample_mb=64, skip_disk=False, skip_net=False, skip_wan=False, local_only=True
            )
            conduits = [r["conduit"] for r in rows]
            self.assertTrue("lan_gateway" in conduits)
            self.assertTrue("wan_internet" in conduits)
            self.assertTrue("t9_2tb" in conduits)
            self.assertTrue(any(c.startswith("usb_hub") for c in conduits))


if __name__ == "__main__":
    unittest.main()
