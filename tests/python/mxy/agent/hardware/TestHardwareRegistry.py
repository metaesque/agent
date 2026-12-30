"""Unit tests for mxy.agent.hardware.HardwareRegistry loading and persistence."""

import io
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
        """Verify 80-col compact and 160-col 3-segment --details conduit tables."""
        import importlib.util

        aud_path = PROJECT_ROOT / "bin" / "audit_conduits.py"
        spec = importlib.util.spec_from_file_location("_audit_conduits", aud_path)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        self.assertEqual(mod.formatNegotiated(2500, "net"), "2.5GbE")
        self.assertEqual(mod.formatNegotiated(10000, "net"), "10GbE")
        self.assertEqual(mod.classifyConduit(39.0, 1050.0, 480, None, 1250.0, 1050.0), "USB2-CABLE!")
        self.assertEqual(mod.classifyConduit(39.0, 60.0, 480, None, 60.0, 1050.0), "USB2-PORT!")
        self.assertEqual(mod.classifyConduit(915.0, 1250.0, 10000, None, 1250.0, 2000.0), "10G-CAP(73%)")
        self.assertEqual(mod.classifyConduit(960.0, 2000.0, 10000), "10G-HOSTCAP")

        pbuf = io.StringIO()
        mod.emitProgress(pbuf, "cable_dac -> 11800 MB/s [rdma]", 2.35)
        self.assertIn("(2.35s)", pbuf.getvalue())

        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            net_d = base / "net" / "enP2p1s0f0np0" / "device" / "infiniband" / "roceP2p1s0f0"
            ib_p = base / "ib" / "roceP2p1s0f0" / "ports" / "1"
            (ib_p / "gids").mkdir(parents=True)
            (ib_p / "gid_attrs" / "types").mkdir(parents=True)
            net_d.mkdir(parents=True)
            (ib_p / "state").write_text("4: ACTIVE\n", encoding="utf-8")
            (ib_p / "gids" / "3").write_text("0000:0000:0000:0000:0000:ffff:0a63:0001\n", encoding="utf-8")
            (ib_p / "gid_attrs" / "types" / "3").write_text("RoCE v2\n", encoding="utf-8")
            self.assertEqual(
                mod.resolveRoceEndpoint("enP2p1s0f0np0", ["10.99.0.1"], base / "net", base / "ib"),
                {"ib_dev": "roceP2p1s0f0", "gid_idx": 3},
            )

        rows = [
            mod._makeRow(
                "t9_2tb_black", "control/dir", "control:USB10G", 1250.0,
                "USB4-40G", 5000.0, "t9_2tb_:USB20G", 2000.0,
                "USB 10000M", 1250.0, 915.0, "ddx2", "10G-CAP(73%)",
            ),
            mod._makeRow(
                "t7_1tb_gray", "control/dir", "control:USB10G", 1250.0,
                "USB4-40G", 5000.0, "t7_1tb_:USB10G", 1050.0,
                "USB 480M", 60.0, 42.0, "ddx2", "USB2-CABLE!",
            ),
        ]
        compact = mod.renderConduitTable(rows, details=False)
        self.assertTrue(all(len(ln) <= 80 for ln in compact.splitlines()))
        detailed = mod.renderConduitTable(rows, details=True)
        dlines = detailed.splitlines()
        self.assertIn("THEO MB/s", dlines[1])
        self.assertIn("LIVE MB/s", dlines[1])
        self.assertTrue(all(len(ln) <= 160 for ln in dlines))

        ollama_pull = PROJECT_ROOT / "services" / "runners" / "ollama" / "pull_models.py"
        ospec = importlib.util.spec_from_file_location("_ollama_dumb", ollama_pull)
        assert ospec is not None and ospec.loader is not None
        omod = importlib.util.module_from_spec(ospec)
        ospec.loader.exec_module(omod)
        self.assertTrue(omod.isDumbTerminal({"TERM": "dumb"}, isatty=True))


if __name__ == "__main__":
    unittest.main()
