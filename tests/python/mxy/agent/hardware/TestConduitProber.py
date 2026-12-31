"""Unit tests for mxy.agent.hardware.ConduitProber sysfs and link probes."""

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

from mxy.agent import hardware  # ConduitProber  # noqa: E402


class _FakeProc:
    """Minimal Popen double returning exit code 0."""

    def __init__(self, code: int = 0) -> None:
        self._code = code

    def wait(self) -> int:
        return self._code


class _FakeResponse:
    """Context-managed HTTP body stream yielding fixed chunks."""

    def __init__(self, chunks: Sequence[bytes]) -> None:
        self._chunks = list(chunks)

    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, *_args: Any) -> bool:
        return False

    def read(self, _size: int = -1) -> bytes:
        return self._chunks.pop(0) if self._chunks else b""


class TestConduitProber(unittest.TestCase):
    """Verify accept-new SSH, sysfs USB/RoCE parsing, and link benchmarks."""

    def test_sshCmd_acceptNew(self) -> None:
        """Enforce StrictHostKeyChecking=accept-new and optional -i key."""
        seen: List[List[str]] = []

        def fake_run(cmd: Sequence[str], **_kw: Any) -> subprocess.CompletedProcess[str]:
            seen.append([str(c) for c in cmd])
            return subprocess.CompletedProcess(cmd, 0, "ok\n", "")

        prober = hardware.ConduitProber(runner=fake_run)
        res = prober.sshCmd("100.64.0.20", "wmh", "/tmp/k", "echo hi")
        self.assertEqual(res.returncode, 0)
        argv = seen[0]
        self.assertTrue("StrictHostKeyChecking=accept-new" in argv)
        self.assertFalse("StrictHostKeyChecking=no" in argv)
        self.assertTrue("-i" in argv)
        self.assertEqual(argv[-2:], ["wmh@100.64.0.20", "echo hi"])

    def test_inspectUsbAncestry_hub(self) -> None:
        """Resolve negotiated USB speed, hub speed, and host xHCI ceiling."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            root_hub = base / "pci0" / "usb2"
            hub_dir = root_hub / "2-1"
            leaf_dir = hub_dir / "2-1.2"
            blk_dev = leaf_dir / "target" / "host0"
            blk_dev.mkdir(parents=True)
            (root_hub / "speed").write_text("10000\n", encoding="utf-8")
            (hub_dir / "bDeviceClass").write_text("09\n", encoding="utf-8")
            (hub_dir / "speed").write_text("5000\n", encoding="utf-8")
            (leaf_dir / "speed").write_text("5000\n", encoding="utf-8")

            sys_blk = base / "block" / "sda"
            sys_blk.mkdir(parents=True)
            (sys_blk / "device").symlink_to(blk_dev)

            spd, via_hub, host_mbps, hub_mbps = hardware.ConduitProber.inspectUsbAncestry(
                sys_blk
            )
            self.assertEqual(spd, 5000)
            self.assertTrue(via_hub)
            self.assertEqual(host_mbps, 10000)
            self.assertEqual(hub_mbps, 5000)

    def test_probeLocalUsbHubs(self) -> None:
        """Collapse USB2 and USB3 companion hub entries by port suffix."""
        with tempfile.TemporaryDirectory() as td:
            u_root = Path(td).resolve() / "usb"
            for name, spd in (("1-2", "480"), ("2-2", "10000"), ("usb1", "480")):
                d = u_root / name
                d.mkdir(parents=True)
                (d / "bDeviceClass").write_text("09\n", encoding="utf-8")
                (d / "speed").write_text(f"{spd}\n", encoding="utf-8")
            prober = hardware.ConduitProber(usb_root=u_root)
            self.assertEqual(
                prober.probeLocalUsbHubs(), [{"port": "2", "speed_mbps": 10000}]
            )

    def test_resolveRoceEndpoint(self) -> None:
        """Match active InfiniBand HCA port to IPv4 RoCEv2 GID index."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            (base / "net" / "enP2p1s0" / "device" / "infiniband" / "roce0").mkdir(
                parents=True
            )
            ib_p = base / "ib" / "roce0" / "ports" / "1"
            (ib_p / "gids").mkdir(parents=True)
            (ib_p / "gid_attrs" / "types").mkdir(parents=True)
            (ib_p / "state").write_text("4: ACTIVE\n", encoding="utf-8")
            (ib_p / "gids" / "3").write_text(
                "0000:0000:0000:0000:0000:ffff:0a63:0001\n", encoding="utf-8"
            )
            (ib_p / "gid_attrs" / "types" / "3").write_text("RoCE v2\n", encoding="utf-8")

            prober = hardware.ConduitProber(net_root=base / "net", ib_root=base / "ib")
            self.assertEqual(
                prober.resolveRoceEndpoint("enP2p1s0", ["10.99.0.1"]),
                {"ib_dev": "roce0", "gid_idx": 3},
            )

    def test_measureBlockReadMbs(self) -> None:
        """Spawn N direct dd workers and return positive decimal MB/s."""
        launched: List[List[str]] = []

        def fake_popen(cmd: Sequence[str], **_kw: Any) -> _FakeProc:
            launched.append([str(c) for c in cmd])
            return _FakeProc(0)

        prober = hardware.ConduitProber(popen_fn=fake_popen)
        rate = prober.measureBlockReadMbs("/dev/nvme0n1", 64, workers=2)
        self.assertIsNotNone(rate)
        self.assertGreater(rate or 0.0, 0.0)
        self.assertEqual(len(launched), 2)
        self.assertTrue("if=/dev/nvme0n1" in launched[0])
        self.assertIsNone(prober.measureBlockReadMbs("/tmp/notdev", 64))

    def test_probeLocalNics(self) -> None:
        """Parse IPv4 NICs, sysfs speed/MTU, and default gateway IP."""
        with tempfile.TemporaryDirectory() as td:
            n_root = Path(td).resolve() / "net"
            (n_root / "eth0").mkdir(parents=True)
            (n_root / "eth0" / "speed").write_text("2500\n", encoding="utf-8")
            (n_root / "eth0" / "mtu").write_text("1500\n", encoding="utf-8")
            (n_root / "docker0").mkdir(parents=True)

            def fake_run(cmd: Sequence[str], **_kw: Any) -> subprocess.CompletedProcess[str]:
                if cmd[:2] == ["ip", "-o"]:
                    out = "2: eth0 inet 10.0.0.10/24 brd 10.0.0.255\n3: docker0 inet 172.17.0.1/16\n"
                    return subprocess.CompletedProcess(cmd, 0, out, "")
                return subprocess.CompletedProcess(
                    cmd, 0, "default via 10.0.0.1 dev eth0\n", ""
                )

            prober = hardware.ConduitProber(runner=fake_run, net_root=n_root)
            nics, gw = prober.probeLocalNics()
            self.assertEqual(len(nics), 1)
            self.assertEqual(nics[0]["speed_mbps"], 2500)
            self.assertEqual(gw, {"gw_ip": "10.0.0.1", "iface": "eth0"})

    def test_probeLocalStorage(self) -> None:
        """Parse lsblk JSON for root and /mnt/cluster/ext mounts without bench."""
        payload = json.dumps(
            {
                "blockdevices": [
                    {
                        "name": "/dev/nvme0n1",
                        "kname": "nvme0n1",
                        "tran": "nvme",
                        "children": [
                            {
                                "name": "/dev/nvme0n1p2",
                                "kname": "nvme0n1p2",
                                "pkname": "nvme0n1",
                                "uuid": "abcd-1",
                                "mountpoint": "/",
                            }
                        ],
                    }
                ]
            }
        )

        def fake_run(cmd: Sequence[str], **_kw: Any) -> subprocess.CompletedProcess[str]:
            return subprocess.CompletedProcess(cmd, 0, payload, "")

        with tempfile.TemporaryDirectory() as td:
            prober = hardware.ConduitProber(
                runner=fake_run, block_root=Path(td).resolve()
            )
            drives = prober.probeLocalStorage(64, skip_bench=True)
            self.assertEqual(len(drives), 1)
            self.assertEqual(drives[0]["uuid"], "ABCD-1")
            self.assertEqual(drives[0]["probe"], "-")

    def test_measureGatewayRttMs(self) -> None:
        """Extract average ping RTT in milliseconds from ping summary output."""
        def fake_run(cmd: Sequence[str], **_kw: Any) -> subprocess.CompletedProcess[str]:
            out = "rtt min/avg/max/mdev = 0.210/0.355/0.500/0.145 ms\n"
            return subprocess.CompletedProcess(cmd, 0, out, "")

        prober = hardware.ConduitProber(runner=fake_run)
        self.assertAlmostEqual(prober.measureGatewayRttMs("10.0.0.1") or 0.0, 0.355)

    def test_measureWanDownMbs(self) -> None:
        """Compute decimal downlink MB/s from streamed HTTP bytes."""
        chunk = b"x" * (1_200_000)
        prober = hardware.ConduitProber(
            url_opener=lambda _req, timeout=5: _FakeResponse([chunk])
        )
        mbs, tag = prober.measureWanDownMbs(sample_mb=8, details=False)
        self.assertIsNotNone(mbs)
        self.assertGreater(mbs or 0.0, 0.0)
        self.assertEqual(tag, "https")

    def test_measurePeerNetworkMbs_rdma(self) -> None:
        """Parse ib_write_bw MiB/s output into decimal MB/s for 10.99.x.x DAC."""
        def fake_run(cmd: Sequence[str], **_kw: Any) -> subprocess.CompletedProcess[str]:
            joined = " ".join(str(c) for c in cmd)
            if "command -v ib_write_bw" in joined:
                return subprocess.CompletedProcess(cmd, 0, "/usr/bin/ib_write_bw\n", "")
            if "ib_write_bw" in joined and "10.99.0.2" in joined:
                out = " #bytes #iterations BW peak BW average\n 65536 5000 12000.0 11000.0 0.0\n"
                return subprocess.CompletedProcess(cmd, 0, out, "")
            return subprocess.CompletedProcess(cmd, 0, "", "")

        prober = hardware.ConduitProber(runner=fake_run, sleep_fn=lambda _s: None)
        mbs, tag = prober.measurePeerNetworkMbs(
            None, "10.99.0.2", "100.64.0.20", "wmh", None,
            roce_src={"ib_dev": "roce0", "gid_idx": 3},
            roce_dst={"ib_dev": "roce0", "gid_idx": 3},
        )
        self.assertEqual(tag, "rdma")
        self.assertAlmostEqual(mbs or 0.0, 11000.0 * 1.048576, places=2)

    def test_measurePeerNetworkMbs_iperf(self) -> None:
        """Parse iperf3 JSON bits_per_second into decimal MB/s."""
        def fake_run(cmd: Sequence[str], **_kw: Any) -> subprocess.CompletedProcess[str]:
            joined = " ".join(str(c) for c in cmd)
            if "command -v iperf3" in joined:
                return subprocess.CompletedProcess(cmd, 0, "/usr/bin/iperf3\n", "")
            if "iperf3 -c" in joined:
                out = json.dumps({"end": {"sum_received": {"bits_per_second": 8_000_000_000.0}}})
                return subprocess.CompletedProcess(cmd, 0, out, "")
            return subprocess.CompletedProcess(cmd, 0, "", "")

        prober = hardware.ConduitProber(runner=fake_run, sleep_fn=lambda _s: None)
        mbs, tag = prober.measurePeerNetworkMbs(
            None, "10.0.0.20", "100.64.0.20", "wmh", None, streams=4, duration=1
        )
        self.assertEqual(tag, "iperf4")
        self.assertAlmostEqual(mbs or 0.0, 1000.0, places=2)

    def test_probeLocalPayload(self) -> None:
        """Return combined local snapshot dictionary with nics, gateway, hubs, storage."""
        def fake_run(cmd: Sequence[str], **_kw: Any) -> subprocess.CompletedProcess[str]:
            if cmd[:1] == ["lsblk"]:
                return subprocess.CompletedProcess(cmd, 0, '{"blockdevices": []}', "")
            return subprocess.CompletedProcess(cmd, 0, "", "")

        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            prober = hardware.ConduitProber(
                runner=fake_run, net_root=base, usb_root=base, block_root=base
            )
            payload = prober.probeLocalPayload(64, skip_disk=True)
            self.assertEqual(
                sorted(payload.keys()), ["gateway", "hubs", "nics", "storage"]
            )


if __name__ == "__main__":
    unittest.main()
