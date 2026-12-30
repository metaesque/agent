"""Unit tests for mxy.agent.hardware.HardwareRegistry loading and persistence."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

PROJECT_ROOT = Path(__file__).resolve().parents[5]
PROJECTS_ROOT = PROJECT_ROOT.parent
for _lib in (
    PROJECT_ROOT / "lib" / "python",
    PROJECTS_ROOT / "core" / "lib" / "python",
):
    if _lib.is_dir() and str(_lib) not in sys.path:
        sys.path.insert(0, str(_lib))

from mxy.agent import hardware  # ComputeNode, Device, HardwareRegistry  # noqa: E402


class TestHardwareRegistry(unittest.TestCase):
    """Verifies hardware directory resolution, typed loading, and node matching."""

    @staticmethod
    def _scaffoldNested(base: Path) -> tuple[Path, Path]:
        """Create synthetic METACLAW_PARENT/local and nested agent directory."""
        parent = base / "mc_umbrella"
        agent_root = parent / "workspace" / "src" / "projects" / "agent"
        for sub in ("bin", "services", "lib"):
            (agent_root / sub).mkdir(parents=True, exist_ok=True)
        cfg_dir = parent / "local"
        (cfg_dir / "data" / "hardware" / "node").mkdir(parents=True, exist_ok=True)
        (cfg_dir / "data" / "hardware" / "power").mkdir(parents=True, exist_ok=True)
        return agent_root, cfg_dir

    def test_hardwareDir_nested(self) -> None:
        """Resolve data/hardware inside METACLAW_PARENT/local by default."""
        with tempfile.TemporaryDirectory() as td:
            agent_root, cfg_dir = self._scaffoldNested(Path(td).resolve())
            reg = hardware.HardwareRegistry(agent_root=agent_root, environ={})
            self.assertEqual(reg.hardwareDir(), cfg_dir / "data" / "hardware")

    def test_hardwareDir_direct(self) -> None:
        """Support flat METACLAW_CONFIG/hardware layouts when data/ is absent."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            cfg = base / "flat_cfg"
            (cfg / "hardware").mkdir(parents=True)
            reg = hardware.HardwareRegistry(
                agent_root=base, config_dir=cfg, environ={}
            )
            self.assertEqual(reg.hardwareDir(), cfg / "hardware")

    def test_loadRaw(self) -> None:
        """Load valid hardware JSON files and ignore corrupt JSON artifacts."""
        with tempfile.TemporaryDirectory() as td:
            agent_root, cfg_dir = self._scaffoldNested(Path(td).resolve())
            node_dir = cfg_dir / "data" / "hardware" / "node"
            (node_dir / "spark1.json").write_text(
                json.dumps({"name": "Spark 1", "type": "node"}), encoding="utf-8"
            )
            (node_dir / "broken.json").write_text("{bad json", encoding="utf-8")
            reg = hardware.HardwareRegistry(agent_root=agent_root, environ={})
            raw = reg.loadRaw()
            self.assertEqual(list(raw.keys()), ["spark1"])
            self.assertEqual(raw["spark1"]["name"], "Spark 1")

    def test_saveDevice(self) -> None:
        """Update an existing hardware record atomically and create on demand."""
        with tempfile.TemporaryDirectory() as td:
            agent_root, cfg_dir = self._scaffoldNested(Path(td).resolve())
            target = cfg_dir / "data" / "hardware" / "node" / "control.json"
            target.write_text(
                json.dumps({"name": "control", "type": "node", "ram_gb": 32}),
                encoding="utf-8",
            )
            reg = hardware.HardwareRegistry(agent_root=agent_root, environ={})
            saved = reg.saveDevice(
                "control", {"name": "control", "type": "node", "ram_gb": 64}
            )
            self.assertEqual(saved, target)
            self.assertEqual(reg.loadRaw()["control"]["ram_gb"], 64)
            self.assertIsNone(reg.saveDevice("missing", {"type": "node"}))
            created = reg.saveDevice(
                "spark2", {"name": "spark2", "type": "node"}, create_missing=True
            )
            self.assertIsNotNone(created)
            self.assertTrue(created.is_file() if created else False)

    def test_loadDevices(self) -> None:
        """Instantiate ComputeNode for nodes and Device for other asset types."""
        with tempfile.TemporaryDirectory() as td:
            agent_root, cfg_dir = self._scaffoldNested(Path(td).resolve())
            hw_dir = cfg_dir / "data" / "hardware"
            (hw_dir / "node" / "compute.json").write_text(
                json.dumps({"name": "compute", "type": "node"}), encoding="utf-8"
            )
            (hw_dir / "power" / "kasa1.json").write_text(
                json.dumps({"type": "power", "plugs": {"0": "compute"}}),
                encoding="utf-8",
            )
            reg = hardware.HardwareRegistry(agent_root=agent_root, environ={})
            devs = reg.loadDevices()
            self.assertIsInstance(devs["compute"], hardware.ComputeNode)
            self.assertIsInstance(devs["kasa1"], hardware.Device)
            self.assertNotIsInstance(devs["kasa1"], hardware.ComputeNode)

    def test_findNode(self) -> None:
        """Match nodes across UID, display name, and FQDN hostnames."""
        with tempfile.TemporaryDirectory() as td:
            agent_root, cfg_dir = self._scaffoldNested(Path(td).resolve())
            (cfg_dir / "data" / "hardware" / "node" / "evo_x2.json").write_text(
                json.dumps({"name": "compute", "type": "node"}), encoding="utf-8"
            )
            reg = hardware.HardwareRegistry(agent_root=agent_root, environ={})
            by_uid = reg.findNode("evo_x2")
            by_fqdn = reg.findNode("compute.tailnet.ts.net")
            self.assertIsNotNone(by_uid)
            self.assertIsNotNone(by_fqdn)
            self.assertEqual(by_uid.uid if by_uid else "", "evo_x2")
            self.assertEqual(by_fqdn.uid if by_fqdn else "", "evo_x2")
            self.assertIsNone(reg.findNode("nonexistent"))

    def test_mapProfileNodes(self) -> None:
        """Map profile.json hostnames to hardware JSON records by key or name."""
        with tempfile.TemporaryDirectory() as td:
            agent_root, cfg_dir = self._scaffoldNested(Path(td).resolve())
            node_dir = cfg_dir / "data" / "hardware" / "node"
            (node_dir / "control.json").write_text(
                json.dumps({"name": "K8 Plus", "type": "node"}), encoding="utf-8"
            )
            (node_dir / "gx10_a.json").write_text(
                json.dumps({"name": "spark1", "type": "node"}), encoding="utf-8"
            )
            reg = hardware.HardwareRegistry(agent_root=agent_root, environ={})
            mapped = reg.mapProfileNodes(
                [{"hostname": "control"}, {"hostname": "spark1"}, {"hostname": "ghost"}]
            )
            self.assertEqual(sorted(mapped.keys()), ["control", "spark1"])
            self.assertEqual(mapped["control"]["name"], "K8 Plus")

    def test_flow_conduitAuditor(self) -> None:
        """Verify NVMe/USB theoretical scaling, cable downgrades, and 80-col table."""
        import importlib.util

        aud_path = PROJECT_ROOT / "bin" / "audit_conduits.py"
        spec = importlib.util.spec_from_file_location("_audit_conduits", aud_path)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        self.assertEqual(
            mod.resolveTheoreticalMbs(
                "ssd", {"read_speed_gbps": 7.0, "arch": "PCIe 4.0 NVMe"}
            ),
            7000.0,
        )
        self.assertEqual(
            mod.resolveTheoreticalMbs(
                "ssd", {"read_speed_gbps": 16.0, "arch": "USB 3.2 Gen 2x2"}
            ),
            2000.0,
        )
        self.assertEqual(mod.classifyConduit(39.0, 1050.0, 480), "USB2-CABLE!")
        self.assertEqual(mod.classifyConduit(440.0, 2000.0, 5000), "5G-HUB-CAP")
        self.assertEqual(mod.classifyConduit(960.0, 2000.0, 10000), "10G-HOSTCAP")
        self.assertEqual(
            mod.classifyConduit(11000.0, 25000.0, 200000, 1500), "MTU1500(44%)"
        )
        self.assertEqual(
            mod.classifyConduit(22500.0, 25000.0, 200000, 9000), "OK (90%)"
        )

        table = mod.renderConduitTable(
            [
                {
                    "conduit": "cable_dac (QSFP56)",
                    "path": "s1->s2",
                    "theo_mbs": 25000.0,
                    "negotiated": "200G/m9000",
                    "actual_mbs": 22500.0,
                    "method": "rdma",
                    "status": "OK (90%)",
                },
                {
                    "conduit": "t7_1tb_gray",
                    "path": "control",
                    "theo_mbs": 1050.0,
                    "negotiated": "USB 480M",
                    "actual_mbs": 39.0,
                    "method": "dd",
                    "status": "USB2-CABLE!",
                },
            ]
        )
        self.assertTrue(all(len(ln) <= 80 for ln in table.splitlines()))
        self.assertTrue("USB2-CABLE!" in table)

        ollama_pull = PROJECT_ROOT / "services" / "runners" / "ollama" / "pull_models.py"
        ospec = importlib.util.spec_from_file_location("_ollama_dumb", ollama_pull)
        assert ospec is not None and ospec.loader is not None
        omod = importlib.util.module_from_spec(ospec)
        ospec.loader.exec_module(omod)
        self.assertTrue(omod.isDumbTerminal({"TERM": "dumb"}, isatty=True))
        self.assertTrue(
            omod.isDumbTerminal({"TERM": "xterm-256color", "INSIDE_EMACS": "29.4"}, isatty=True)
        )
        self.assertFalse(omod.isDumbTerminal({"TERM": "xterm-256color"}, isatty=True))

    def test_flow_conduitAuditor(self) -> None:
        """Verify TextTable MB/s group header, 2.5GbE format, and USB hub audit."""
        import importlib.util

        aud_path = PROJECT_ROOT / "bin" / "audit_conduits.py"
        spec = importlib.util.spec_from_file_location("_audit_conduits", aud_path)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        self.assertEqual(mod.formatNegotiated(2500, "net"), "2.5GbE")
        self.assertEqual(mod.formatNegotiated(10000, "net"), "10GbE")
        self.assertEqual(mod.formatNegotiated(200000, "dac", 1500), "200G/m1500")
        self.assertEqual(
            mod.resolveTheoreticalMbs(
                "ssd", {"read_speed_gbps": 7.0, "arch": "PCIe 4.0 NVMe"}
            ),
            7000.0,
        )
        self.assertEqual(
            mod.resolveTheoreticalMbs(
                "ssd", {"read_speed_gbps": 16.0, "arch": "USB 3.2 Gen 2x2"}
            ),
            2000.0,
        )
        self.assertEqual(mod.classifyConduit(39.0, 1050.0, 480), "USB2-CABLE!")
        self.assertEqual(mod.classifyConduit(440.0, 2000.0, 5000), "5G-HUB-CAP")
        self.assertEqual(mod.classifyConduit(960.0, 2000.0, 10000), "10G-HOSTCAP")
        self.assertEqual(
            mod.classifyConduit(11000.0, 25000.0, 200000, 1500), "MTU1500(44%)"
        )
        self.assertEqual(
            mod.classifyConduit(22500.0, 25000.0, 200000, 9000), "OK (90%)"
        )

        with tempfile.TemporaryDirectory() as td:
            usb_dir = Path(td).resolve()
            for bus_p, spd in (("1-2", "480"), ("2-2", "10000"), ("1-4", "480")):
                d = usb_dir / bus_p
                d.mkdir()
                (d / "bDeviceClass").write_text("09\n", encoding="utf-8")
                (d / "speed").write_text(f"{spd}\n", encoding="utf-8")
            hubs = mod.probeLocalUsbHubs(usb_dir)
            self.assertEqual(
                hubs,
                [
                    {"port": "2", "speed_mbps": 10000},
                    {"port": "4", "speed_mbps": 480},
                ],
            )

        table = mod.renderConduitTable(
            [
                {
                    "conduit": "cable_dac (QSFP56)",
                    "path": "s1->s2",
                    "theo_mbs": 25000.0,
                    "negotiated": "200G/m9000",
                    "actual_mbs": 22500.0,
                    "method": "rdma",
                    "status": "OK (90%)",
                },
                {
                    "conduit": "t7_1tb_gray",
                    "path": "control/hub",
                    "theo_mbs": 1050.0,
                    "negotiated": "USB 480M",
                    "actual_mbs": 39.0,
                    "method": "dd",
                    "status": "USB2-CABLE!",
                },
            ]
        )
        lines = table.splitlines()
        self.assertTrue("--- MB/s ---" in lines[1])
        self.assertTrue(all(len(ln) <= 80 for ln in lines))
        self.assertTrue("USB2-CABLE!" in table)


if __name__ == "__main__":
    unittest.main()
