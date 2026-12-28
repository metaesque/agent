"""Compute host asset model with injectable OS, GPU, storage, and USB probes."""

import json
import os
import platform
import shutil
import socket
import subprocess
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from .Device import Device

ProbeRunner = Callable[[Sequence[str]], subprocess.CompletedProcess[str]]
DiskUsageFn = Callable[[str], Tuple[int, int, int]]


class ComputeNode(Device):
    """Host machine providing CPU, GPU, unified memory, and local storage."""

    USB_SPEEDS: tuple[str, ...] = ("480M", "5000M", "10000M", "20000M", "40000M")

    def __init__(
        self,
        uid: str,
        data: Optional[Mapping[str, Any]] = None,
        runner: Optional[ProbeRunner] = None,
        disk_usage_fn: Optional[DiskUsageFn] = None,
    ) -> None:
        """Bind compute node record and optional subprocess/filesystem seams."""
        super().__init__(uid, data)
        self._runner: ProbeRunner = runner or self._defaultRun
        self._disk_usage_fn: DiskUsageFn = disk_usage_fn or self._defaultDiskUsage

    @staticmethod
    def _defaultRun(cmd: Sequence[str]) -> subprocess.CompletedProcess[str]:
        """Execute probe command without shell and capture UTF-8 output safely."""
        try:
            return subprocess.run(
                list(cmd),
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            return subprocess.CompletedProcess(list(cmd), 127, "", str(exc))

    @staticmethod
    def _defaultDiskUsage(target_path: str) -> Tuple[int, int, int]:
        """Return (total, used, free) byte tuple for target_path."""
        usage = shutil.disk_usage(target_path)
        return int(usage.total), int(usage.used), int(usage.free)

    @property
    def cpus(self) -> Optional[int]:
        """Return logical CPU count from live telemetry or static processing map."""
        direct = self.data.get("cpu_cores")
        if isinstance(direct, int) and direct > 0:
            return direct
        proc = self.data.get("processing")
        if isinstance(proc, Mapping):
            for key in ("cores", "threads", "cpu"):
                val = proc.get(key)
                if isinstance(val, int) and val > 0:
                    return val
        return None

    def hardwareSpecs(self) -> Dict[str, Any]:
        """Return processing, VRAM, and memory bandwidth specifications."""
        return {
            "processing": dict(self.data.get("processing") or {}),
            "vram": dict(self.data.get("vram") or {}),
            "bandwidth_gbps": float(self.data.get("bandwidth") or 0.0),
        }

    def updateData(
        self,
        hostname: Optional[str] = None,
        os_name: Optional[str] = None,
        arch: Optional[str] = None,
        ram_bytes: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Refresh live OS, memory, storage, Tailscale, GPU, mount, and USB data."""
        cur_host = (hostname or socket.gethostname()).strip().lower()
        short_host = cur_host.split(".", 1)[0]
        uid_low = self.uid.lower()
        name_low = self.name.lower()
        if (
            cur_host not in (uid_low, name_low)
            and short_host not in uid_low
            and short_host not in name_low
        ):
            raise RuntimeError(
                f"Execution context mismatch for '{self.uid}' on '{cur_host}'."
            )

        self.data["os"] = os_name or platform.system()
        self.data["architecture"] = arch or platform.machine()
        self.data["cpu_cores"] = os.cpu_count() or 1
        self._probeSystem(ram_bytes=ram_bytes)
        self._probeTailscale()
        self._probeGpu()
        self._probeMounts()
        self._probeUsb()
        return self.data

    def _probeSystem(self, ram_bytes: Optional[int] = None) -> None:
        """Populate physical RAM, root storage capacity, and uname metadata."""
        resolved_ram = ram_bytes
        if resolved_ram is None:
            try:
                resolved_ram = int(
                    os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
                )
            except (AttributeError, OSError, ValueError):
                resolved_ram = None
        if resolved_ram is not None and resolved_ram > 0:
            self.data["ram_bytes"] = resolved_ram
            self.data["ram_gb"] = round(resolved_ram / (1024**3), 2)

        try:
            total_st, _used_st, free_st = self._disk_usage_fn("/")
            self.data["storage_total_gb"] = round(total_st / (1024**3), 2)
            self.data["storage_free_gb"] = round(free_st / (1024**3), 2)
        except OSError:
            pass

        ukeys = ("system", "node", "release", "version", "machine", "processor")
        self.data["uname"] = dict(zip(ukeys, list(platform.uname())))

    def _probeTailscale(self) -> None:
        """Check whether the local Tailscale daemon responds cleanly."""
        res = self._runner(["tailscale", "status"])
        self.data["tailscale_active"] = res.returncode == 0

    def _probeGpu(self) -> None:
        """Dispatch OS-specific GPU and unified-memory detection probes."""
        sys_os = self.data.get("os")
        if sys_os == "Darwin":
            self._probeDarwinGpu()
        elif sys_os == "Linux":
            self._probeLinuxGpu()

    def _probeDarwinGpu(self) -> None:
        """Extract Apple Silicon GPU model from system_profiler JSON."""
        res = self._runner(["system_profiler", "SPDisplaysDataType", "-json"])
        if res.returncode != 0 or not res.stdout.strip():
            return
        try:
            cards = json.loads(res.stdout).get("SPDisplaysDataType") or []
        except ValueError:
            return
        if cards and isinstance(cards[0], Mapping):
            self.data["gpu_detected"] = str(
                cards[0].get("sppci_model") or "Apple Silicon"
            )
            self.data["unified_memory"] = True

    def _probeLinuxGpu(self) -> None:
        """Extract NVIDIA discrete or GB10 unified-memory GPU telemetry."""
        res = self._runner(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total",
                "--format=csv,noheader",
            ]
        )
        if res.returncode != 0 or not res.stdout.strip():
            return
        first = res.stdout.strip().splitlines()[0]
        parts = [p.strip() for p in first.split(",")]
        gpu_name = parts[0]
        self.data["gpu_detected"] = gpu_name
        raw_mem = parts[1].replace("MiB", "").strip() if len(parts) > 1 else "0"
        if "[N/A]" in raw_mem and ("GB10" in gpu_name or "Blackwell" in gpu_name):
            self.data["unified_memory"] = True
            if "ram_gb" in self.data:
                self.data["vram_gb"] = self.data["ram_gb"]
            return
        if raw_mem.isdigit() and int(raw_mem) > 0:
            self.data["vram_gb"] = round(int(raw_mem) / 1024, 2)

    def _probeMounts(self) -> None:
        """Inspect block devices via lsblk JSON and merge persistent UUID mounts."""
        res = self._runner(
            [
                "lsblk",
                "-J",
                "-b",
                "-o",
                "NAME,SIZE,FSTYPE,MOUNTPOINT,UUID,PHY-SEC,LOG-SEC",
            ]
        )
        if res.returncode != 0 or not res.stdout.strip():
            return
        try:
            lsblk_data = json.loads(res.stdout)
        except ValueError:
            return
        if not isinstance(lsblk_data, dict):
            return
        self.data["_live_lsblk"] = lsblk_data
        mounts = self.data.setdefault("mounts", [])
        if isinstance(mounts, list):
            self._mergeBlocks(lsblk_data.get("blockdevices") or [], mounts)

    def _mergeBlocks(
        self, blocks: Sequence[Any], mounts: List[Dict[str, Any]]
    ) -> None:
        """Recursively merge non-loop lsblk block entries into mounts list."""
        for blk in blocks:
            if not isinstance(blk, Mapping):
                continue
            name = str(blk.get("name") or "")
            uuid = blk.get("uuid")
            mp = blk.get("mountpoint")
            fstype = blk.get("fstype")
            size = blk.get("size", 0)
            if mp == "/" and isinstance(size, int) and size > 0:
                ssd = self.data.setdefault("ssd", {})
                if isinstance(ssd, dict):
                    ssd["size"] = round(size / (1024**3), 2)
            if uuid and fstype and not name.startswith("loop"):
                existing = next(
                    (m for m in mounts if m.get("uuid") == uuid),
                    None,
                )
                entry = existing if existing is not None else {"uuid": uuid}
                entry["device"] = f"/dev/{name}"
                entry["fstype"] = fstype
                if mp or "mountpoint" not in entry:
                    entry["mountpoint"] = mp
                if blk.get("phy-sec") or "physical_sector_size" not in entry:
                    entry["physical_sector_size"] = blk.get("phy-sec")
                if blk.get("log-sec") or "logical_sector_size" not in entry:
                    entry["logical_sector_size"] = blk.get("log-sec")
                if existing is None:
                    mounts.append(entry)
            children = blk.get("children")
            if isinstance(children, list):
                self._mergeBlocks(children, mounts)

    def _probeUsb(self) -> None:
        """Count active USB bus attachments by negotiated link speed."""
        res = self._runner(["lsusb", "-t"])
        if res.returncode != 0 or not res.stdout:
            return
        counts = {spd: 0 for spd in self.USB_SPEEDS}
        for line in res.stdout.splitlines():
            for spd in self.USB_SPEEDS:
                if spd in line:
                    counts[spd] += 1
        self.data["usb_ports_active"] = [
            {"speed": spd, "connected_devices": cnt}
            for spd, cnt in counts.items()
            if cnt > 0
        ]
