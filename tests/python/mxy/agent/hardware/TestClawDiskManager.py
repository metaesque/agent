"""Unit tests for mxy.agent.hardware.ClawDiskManager storage and NFS safety."""

import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from typing import Any, List, Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[5]
PROJECTS_ROOT = PROJECT_ROOT.parent
for _lib in (
    PROJECT_ROOT / "lib" / "python",
    PROJECTS_ROOT / "core" / "lib" / "python",
):
    if _lib.is_dir() and str(_lib) not in sys.path:
        sys.path.insert(0, str(_lib))

from mxy.agent import hardware  # ClawDiskManager, Device, HardwareRegistry  # noqa: E402


class _FakeRunner:
    """Deterministic subprocess recorder for ClawDiskManager unit tests."""

    def __init__(self, lsblk_payload: str = '{"blockdevices": []}') -> None:
        self.commands: List[List[str]] = []
        self.lsblk_payload = lsblk_payload

    def __call__(self, cmd: Sequence[str], **_kwargs: Any) -> subprocess.CompletedProcess[str]:
        argv = [str(c) for c in cmd]
        self.commands.append(argv)
        if argv[:1] == ["lsblk"]:
            return subprocess.CompletedProcess(argv, 0, self.lsblk_payload, "")
        if argv[:2] == ["sudo", "mv"] and len(argv) >= 4:
            src = Path(argv[2])
            if src.exists():
                src.unlink(missing_ok=True)
        return subprocess.CompletedProcess(argv, 0, "", "")


class TestClawDiskManager(unittest.TestCase):
    """Verify /32 NFS exports, hard AutoFS options, and zero chmod 0777 calls."""

    @staticmethod
    def _scaffold(base: Path) -> tuple[Path, Path, Path]:
        """Create synthetic agent_root, hardware dir, and state profile.json."""
        parent = base / "mc_umbrella"
        agent_root = parent / "workspace" / "src" / "projects" / "agent"
        (agent_root / "bin").mkdir(parents=True)
        hw_node = parent / "local" / "data" / "hardware" / "node"
        hw_ssd = parent / "local" / "data" / "hardware" / "ssd"
        hw_node.mkdir(parents=True)
        hw_ssd.mkdir(parents=True)
        (hw_node / "control.json").write_text(
            json.dumps({"name": "control", "type": "node"}), encoding="utf-8"
        )
        (hw_node / "spark1.json").write_text(
            json.dumps({"name": "spark1", "type": "node", "dac_ip": "10.99.0.1"}),
            encoding="utf-8",
        )
        (hw_ssd / "ssd_a.json").write_text(
            json.dumps(
                {
                    "name": "ssd_a",
                    "type": "ssd",
                    "mounts": [
                        {
                            "uuid": "ABCD-1234",
                            "mountpoint": "/mnt/cluster/ext/ssd_a",
                            "fstype": "ext4",
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        state_dir = parent / "state" / "agent"
        state_dir.mkdir(parents=True)
        (state_dir / "profile.json").write_text(
            json.dumps(
                {
                    "nodes": [
                        {"hostname": "control", "hardware": {"ip_address": "100.64.0.10"}},
                        {"hostname": "spark1", "hardware": {"ip_address": "100.64.0.20"}},
                    ]
                }
            ),
            encoding="utf-8",
        )
        return agent_root, state_dir, hw_node

    def test_loadProfileIps(self) -> None:
        """Parse valid IPv4 host addresses from state/agent/profile.json."""
        with tempfile.TemporaryDirectory() as td:
            agent_root, _st, _hw = self._scaffold(Path(td).resolve())
            mgr = hardware.ClawDiskManager(agent_root=agent_root, environ={})
            ips = mgr.loadProfileIps()
            self.assertEqual(ips, {"control": "100.64.0.10", "spark1": "100.64.0.20"})

    def test_detectDacIface(self) -> None:
        """Detect Mellanox 0x15b3 NIC while skipping loopback and bridge devices."""
        with tempfile.TemporaryDirectory() as td:
            net_root = Path(td).resolve() / "net"
            (net_root / "lo").mkdir(parents=True)
            cx7 = net_root / "enp1s0f0" / "device"
            cx7.mkdir(parents=True)
            (cx7 / "vendor").write_text("0x15b3\n", encoding="utf-8")
            mgr = hardware.ClawDiskManager(
                agent_root=Path(td).resolve(), environ={}, net_root=net_root
            )
            self.assertEqual(mgr.detectDacIface(), "enp1s0f0")

    def test_scanLsblkUuids(self) -> None:
        """Collect attached UUIDs and /dev device paths from lsblk JSON output."""
        payload = json.dumps(
            {
                "blockdevices": [
                    {
                        "name": "sda",
                        "children": [{"name": "sda1", "uuid": "abcd-1234"}],
                    }
                ]
            }
        )
        fake = _FakeRunner(lsblk_payload=payload)
        with tempfile.TemporaryDirectory() as td:
            mgr = hardware.ClawDiskManager(
                agent_root=Path(td).resolve(), environ={}, runner=fake
            )
            uuids, dev_map = mgr.scanLsblkUuids()
            self.assertTrue("ABCD-1234" in uuids)
            self.assertEqual(dev_map["ABCD-1234"], "/dev/sda1")

    def test_resolveExportPaths_safe(self) -> None:
        """Block /home/metaclaw and secret dirs while keeping shared and ext paths."""
        paths = hardware.ClawDiskManager.resolveExportPaths(
            "control",
            [{"mountpoint": "/mnt/cluster/ext/ssd_a"}, {"mountpoint": "/"}],
            shared_subdirs=(
                "/home/metaclaw",
                "/home/metaclaw/.ssh",
                "/home/metaclaw/.config/mxy/agent/secrets",
                "/home/metaclaw/shared",
            ),
        )
        self.assertEqual(paths, ["/home/metaclaw/shared", "/mnt/cluster/ext/ssd_a"])

    def test_buildExportsLines_cidr(self) -> None:
        """Scope every export entry strictly to /32 peer IPs with incrementing fsid."""
        lines = hardware.ClawDiskManager.buildExportsLines(
            ["/home/metaclaw/shared", "/mnt/cluster/ext/ssd_a", "/home/metaclaw"],
            ["100.64.0.20", "10.99.0.1", "invalid-ip"],
        )
        self.assertEqual(len(lines), 4)
        self.assertTrue(all("/32(" in ln for ln in lines))
        self.assertFalse(any("100.64.0.0/10" in ln for ln in lines))
        self.assertFalse(any(ln.startswith("/home/metaclaw ") for ln in lines))
        self.assertTrue("fsid=1)" in lines[0])
        self.assertTrue("fsid=2)" in lines[2])

    def test_buildExportsLines_empty(self) -> None:
        """Fail closed to zero export lines when no valid peer IPs exist."""
        lines = hardware.ClawDiskManager.buildExportsLines(
            ["/mnt/cluster/ext/ssd_a"], []
        )
        self.assertEqual(lines, [])

    def test_buildAutofsLines_hard(self) -> None:
        """Emit hard,noatime,timeo=150,retrans=3 maps without exporting /home/metaclaw."""
        fake = _FakeRunner()
        with tempfile.TemporaryDirectory() as td:
            agent_root, _st, _hw = self._scaffold(Path(td).resolve())
            mgr = hardware.ClawDiskManager(
                agent_root=agent_root, environ={}, runner=fake, stream=io.StringIO()
            )
            devs = mgr.registry.loadDevices()
            ips = mgr.loadProfileIps()
            lines = mgr.buildAutofsLines(devs["control"], devs, set(), ips)
            joined = "\n".join(lines)
            self.assertTrue("hard,noatime,timeo=150,retrans=3" in joined)
            self.assertFalse("soft,timeo=14" in joined)
            self.assertFalse(":/home/metaclaw\n" in (joined + "\n"))
            self.assertTrue("100.64.0.20:/home/metaclaw/shared" in joined)
            self.assertTrue("100.64.0.20:/mnt/cluster/ext/ssd_a" in joined)

    def test_mountDrive_noChmod(self) -> None:
        """Mount ext4 drive without invoking recursive chmod 0777 or chown -R."""
        fake = _FakeRunner()
        with tempfile.TemporaryDirectory() as td:
            mgr = hardware.ClawDiskManager(
                agent_root=Path(td).resolve(),
                environ={},
                runner=fake,
                ismount_fn=lambda _p: False,
                stream=io.StringIO(),
            )
            ok = mgr.mountDrive(
                {"uuid": "ABCD-1234", "mountpoint": "/mnt/cluster/ext/ssd_a", "fstype": "ext4"},
                {"ABCD-1234": "/dev/sda1"},
            )
            self.assertTrue(ok)
            flat = [" ".join(c) for c in fake.commands]
            self.assertFalse(any("0777" in c for c in flat))
            self.assertFalse(any("chown -R" in c for c in flat))
            self.assertTrue(any("chmod 0755" in c for c in flat))

    def test_applyNfsExports(self) -> None:
        """Reload NFS exports idempotently via sudo exportfs -ra."""
        fake = _FakeRunner()
        with tempfile.TemporaryDirectory() as td:
            mgr = hardware.ClawDiskManager(
                agent_root=Path(td).resolve(),
                environ={},
                runner=fake,
                which_fn=lambda name: f"/usr/sbin/{name}",
                stream=io.StringIO(),
            )
            ok = mgr.applyNfsExports(["/mnt/cluster/ext/ssd_a 100.64.0.20/32(rw,fsid=1)"])
            self.assertTrue(ok)
            self.assertTrue(["sudo", "exportfs", "-ra"] in fake.commands)

    def test_flow_setupNode(self) -> None:
        """Run end-to-end node setup pre-creating shared dir without chmod 0777."""
        payload = json.dumps(
            {"blockdevices": [{"name": "sda1", "uuid": "ABCD-1234"}]}
        )
        fake = _FakeRunner(lsblk_payload=payload)
        with tempfile.TemporaryDirectory() as td:
            agent_root, _st, _hw = self._scaffold(Path(td).resolve())
            mgr = hardware.ClawDiskManager(
                agent_root=agent_root,
                environ={},
                runner=fake,
                which_fn=lambda name: f"/usr/sbin/{name}",
                os_name="Linux",
                ismount_fn=lambda _p: False,
                stream=io.StringIO(),
            )
            res = mgr.setupNode("control")
            self.assertTrue(res["ok"])
            self.assertTrue(any("/32(" in ln for ln in res["exports"]))
            self.assertTrue(
                any("hard,noatime,timeo=150,retrans=3" in ln for ln in res["autofs"])
            )
            flat = [" ".join(c) for c in fake.commands]
            self.assertTrue("sudo mkdir -p /home/metaclaw/shared" in flat)
            self.assertFalse(any("0777" in c for c in flat))
            self.assertFalse(any("chown -R" in c for c in flat))


if __name__ == "__main__":
    unittest.main()
