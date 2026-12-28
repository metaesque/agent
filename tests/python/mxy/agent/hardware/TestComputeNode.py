"""Unit tests for mxy.agent.hardware.ComputeNode live hardware probes."""

import json
from pathlib import Path
import subprocess
import sys
from typing import Sequence
import unittest

PROJECT_ROOT = Path(__file__).resolve().parents[5]
PROJECTS_ROOT = PROJECT_ROOT.parent
for _lib in (
    PROJECT_ROOT / "lib" / "python",
    PROJECTS_ROOT / "core" / "lib" / "python",
):
    if _lib.is_dir() and str(_lib) not in sys.path:
        sys.path.insert(0, str(_lib))

from mxy.agent import hardware  # ComputeNode  # noqa: E402


class TestComputeNode(unittest.TestCase):
    """Verifies ComputeNode specs, host guard, GPU UMA rules, and lsblk merges."""

    def test_hardwareSpecs(self) -> None:
        """Extract static processing, VRAM, bandwidth, and CPU count fields."""
        node = hardware.ComputeNode(
            "compute",
            {
                "name": "compute",
                "type": "node",
                "processing": {"cores": 16},
                "vram": {"size": 96},
                "bandwidth": 256.0,
            },
        )
        specs = node.hardwareSpecs()
        self.assertEqual(specs["processing"]["cores"], 16)
        self.assertEqual(specs["vram"]["size"], 96)
        self.assertEqual(specs["bandwidth_gbps"], 256.0)
        self.assertEqual(node.cpus, 16)

    def test_updateData_mismatch(self) -> None:
        """Reject live hardware probing when executed on a different host."""
        node = hardware.ComputeNode("spark1", {"name": "spark1", "type": "node"})
        with self.assertRaises(RuntimeError):
            node.updateData(hostname="control.tailnet.ts.net")

    def test_updateData_darwin(self) -> None:
        """Detect Apple Silicon GPU and unified memory on Darwin hosts."""
        sp_json = json.dumps(
            {"SPDisplaysDataType": [{"sppci_model": "Apple M4"}]}
        )

        def fake_run(cmd: Sequence[str]) -> subprocess.CompletedProcess[str]:
            argv = list(cmd)
            if argv[0] == "tailscale":
                return subprocess.CompletedProcess(argv, 0, "", "")
            if argv[0] == "system_profiler":
                return subprocess.CompletedProcess(argv, 0, sp_json, "")
            return subprocess.CompletedProcess(argv, 1, "", "")

        node = hardware.ComputeNode(
            "peridot",
            {"name": "peridot", "type": "node"},
            runner=fake_run,
            disk_usage_fn=lambda _p: (1024**4, 500 * 1024**3, 524 * 1024**3),
        )
        out = node.updateData(
            hostname="peridot.local",
            os_name="Darwin",
            arch="arm64",
            ram_bytes=24 * 1024**3,
        )
        self.assertEqual(out["gpu_detected"], "Apple M4")
        self.assertTrue(out["unified_memory"])
        self.assertTrue(out["tailscale_active"])
        self.assertEqual(out["ram_gb"], 24.0)

    def test_updateData_nvidia(self) -> None:
        """Parse discrete NVIDIA MiB VRAM output on Linux hosts."""

        def fake_run(cmd: Sequence[str]) -> subprocess.CompletedProcess[str]:
            argv = list(cmd)
            if argv[0] == "nvidia-smi":
                return subprocess.CompletedProcess(
                    argv, 0, "NVIDIA RTX 4090, 24564 MiB\n", ""
                )
            return subprocess.CompletedProcess(argv, 1, "", "")

        node = hardware.ComputeNode(
            "workstation",
            {"type": "node"},
            runner=fake_run,
            disk_usage_fn=lambda _p: (2 * 1024**4, 1024**4, 1024**4),
        )
        out = node.updateData(
            hostname="workstation", os_name="Linux", ram_bytes=64 * 1024**3
        )
        self.assertEqual(out["gpu_detected"], "NVIDIA RTX 4090")
        self.assertEqual(out["vram_gb"], 23.99)

    def test_updateData_blackwell(self) -> None:
        """Map NVIDIA GB10 [N/A] VRAM output to unified system RAM capacity."""

        def fake_run(cmd: Sequence[str]) -> subprocess.CompletedProcess[str]:
            argv = list(cmd)
            if argv[0] == "nvidia-smi":
                return subprocess.CompletedProcess(
                    argv, 0, "NVIDIA GB10 Grace Blackwell, [N/A]\n", ""
                )
            return subprocess.CompletedProcess(argv, 1, "", "")

        node = hardware.ComputeNode(
            "spark1",
            {"type": "node"},
            runner=fake_run,
            disk_usage_fn=lambda _p: (4 * 1024**4, 1024**4, 3 * 1024**4),
        )
        out = node.updateData(
            hostname="spark1", os_name="Linux", ram_bytes=128 * 1024**3
        )
        self.assertTrue(out["unified_memory"])
        self.assertEqual(out["vram_gb"], 128.0)

    def test_updateData_mounts(self) -> None:
        """Merge lsblk non-loop UUID partitions and active USB link speeds."""
        lsblk_payload = json.dumps(
            {
                "blockdevices": [
                    {
                        "name": "loop0",
                        "size": 1024,
                        "fstype": "squashfs",
                        "mountpoint": "/snap/core",
                        "uuid": "ignore-loop",
                    },
                    {
                        "name": "nvme0n1",
                        "size": 2 * 1024**4,
                        "children": [
                            {
                                "name": "nvme0n1p2",
                                "size": 2 * 1024**4,
                                "fstype": "ext4",
                                "mountpoint": "/",
                                "uuid": "root-uuid-1",
                                "phy-sec": 512,
                                "log-sec": 512,
                            }
                        ],
                    },
                ]
            }
        )
        lsusb_out = "/:  Bus 02.Port 1: Dev 1, Class=root_hub, Driver=xhci, 10000M\n"

        def fake_run(cmd: Sequence[str]) -> subprocess.CompletedProcess[str]:
            argv = list(cmd)
            if argv[0] == "lsblk":
                return subprocess.CompletedProcess(argv, 0, lsblk_payload, "")
            if argv[0] == "lsusb":
                return subprocess.CompletedProcess(argv, 0, lsusb_out, "")
            return subprocess.CompletedProcess(argv, 1, "", "")

        node = hardware.ComputeNode(
            "control",
            {"type": "node"},
            runner=fake_run,
            disk_usage_fn=lambda _p: (2 * 1024**4, 1024**4, 1024**4),
        )
        out = node.updateData(hostname="control", os_name="Linux")
        self.assertEqual(out["ssd"]["size"], 2048.0)
        self.assertEqual(len(out["mounts"]), 1)
        self.assertEqual(out["mounts"][0]["uuid"], "root-uuid-1")
        self.assertEqual(
            out["usb_ports_active"],
            [{"speed": "10000M", "connected_devices": 1}],
        )


if __name__ == "__main__":
    unittest.main()
