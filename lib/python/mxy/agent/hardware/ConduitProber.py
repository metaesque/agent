"""Zero-CWD hardware conduit prober for NICs, RoCEv2, USB, NVMe, and peer links."""

import concurrent.futures
import json
from pathlib import Path
import re
import shlex
import socket
import subprocess
import time
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple
import urllib.request

SubprocessRunner = Callable[..., subprocess.CompletedProcess[str]]
PopenFactory = Callable[..., Any]
UrlOpener = Callable[..., Any]
SleepFn = Callable[[float], None]


class ConduitProber:
    """Probes local NICs, USB trees, block reads, WAN, and accept-new SSH peers."""

    SKIP_NIC_PREFIXES: Tuple[str, ...] = ("lo", "docker", "br-", "veth", "tailscale")

    def __init__(
        self,
        runner: Optional[SubprocessRunner] = None,
        popen_fn: Optional[PopenFactory] = None,
        url_opener: Optional[UrlOpener] = None,
        sleep_fn: Optional[SleepFn] = None,
        net_root: str | Path = "/sys/class/net",
        ib_root: str | Path = "/sys/class/infiniband",
        usb_root: str | Path = "/sys/bus/usb/devices",
        block_root: str | Path = "/sys/class/block",
    ) -> None:
        """Bind subprocess, HTTP, sleep, and Linux sysfs root seams."""
        self._runner: SubprocessRunner = runner or subprocess.run
        self._popen: PopenFactory = popen_fn or subprocess.Popen
        self._url_opener: UrlOpener = url_opener or urllib.request.urlopen
        self._sleep: SleepFn = sleep_fn or time.sleep
        self._net_root: Path = Path(net_root)
        self._ib_root: Path = Path(ib_root)
        self._usb_root: Path = Path(usb_root)
        self._block_root: Path = Path(block_root)

    def sshCmd(
        self, ip: str, user: str, key: Optional[str], remote_sh: str
    ) -> subprocess.CompletedProcess[str]:
        """Run a non-TTY remote shell command via native accept-new OpenSSH."""
        cmd = [
            "ssh",
            "-o",
            "StrictHostKeyChecking=accept-new",
            "-o",
            "LogLevel=ERROR",
        ]
        if key:
            cmd.extend(["-i", key])
        cmd.extend([f"{user}@{ip}", remote_sh])
        return self._runner(cmd, capture_output=True, text=True, check=False)

    @staticmethod
    def _readIntFile(path: Path) -> Optional[int]:
        """Read a positive integer or float speed value from a sysfs text file."""
        if not path.is_file():
            return None
        try:
            val = int(float(path.read_text(encoding="utf-8").strip()))
            return val if val > 0 else None
        except (OSError, ValueError):
            return None

    @classmethod
    def _resolveUsbHostPortMbps(
        cls, root_hub: Optional[Path], top_dev_name: str
    ) -> Optional[int]:
        """Read host xHCI physical port ceiling via peer link or companion bus."""
        if root_hub is None or not root_hub.is_dir():
            return None
        root_spd = cls._readIntFile(root_hub / "speed") or 0
        if root_spd >= 5000:
            return root_spd
        m_top = re.match(r"^(\d+)-(\d+)$", top_dev_name)
        if m_top:
            b_num, p_num = m_top.group(1), m_top.group(2)
            peer = root_hub / f"{b_num}-0:1.0" / f"usb{b_num}-port{p_num}" / "peer"
            if peer.exists():
                for anc in (peer.resolve(), *peer.resolve().parents):
                    if re.match(r"^usb\d+$", anc.name):
                        peer_spd = cls._readIntFile(anc / "speed")
                        if peer_spd is not None:
                            return max(root_spd, peer_spd)
                        break
        maxchild = cls._readIntFile(root_hub / "maxchild") or 0
        if maxchild == 1 and root_hub.parent.is_dir():
            best = root_spd
            for sib in root_hub.parent.glob("usb*"):
                sib_spd = cls._readIntFile(sib / "speed")
                if sib_spd is not None:
                    best = max(best, sib_spd)
            return best or None
        return root_spd or None

    @classmethod
    def inspectUsbAncestry(
        cls, sys_block_dir: Path
    ) -> Tuple[Optional[int], bool, Optional[int], Optional[int]]:
        """Return (neg_mbps, via_hub, host_port_mbps, hub_mbps) from sysfs."""
        dev_link = sys_block_dir / "device"
        if not dev_link.exists():
            return None, False, None, None
        resolved = dev_link.resolve()
        usb_spd: Optional[int] = None
        leaf_usb: Optional[Path] = None
        via_hub = False
        hub_spd: Optional[int] = None
        root_hub: Optional[Path] = None
        top_dev = ""
        for cand in (resolved, *resolved.parents):
            if re.match(r"^usb\d+$", cand.name):
                root_hub = cand
                break
            if re.match(r"^\d+-\d+$", cand.name):
                top_dev = cand.name
            if usb_spd is None:
                val = cls._readIntFile(cand / "speed")
                if val is not None:
                    usb_spd, leaf_usb = val, cand
            elif leaf_usb is not None and (cand / "bDeviceClass").is_file():
                try:
                    if (cand / "bDeviceClass").read_text(encoding="utf-8").strip() == "09":
                        via_hub = True
                        hub_spd = cls._readIntFile(cand / "speed") or hub_spd
                except OSError:
                    pass
        host_mbps = cls._resolveUsbHostPortMbps(root_hub, top_dev) if usb_spd else None
        return usb_spd, via_hub, host_mbps, hub_spd

    def probeLocalUsbHubs(
        self, usb_root: Optional[Path] = None
    ) -> List[Dict[str, Any]]:
        """Discover external USB hubs, collapsing USB2/USB3 companion nodes."""
        root = usb_root if usb_root is not None else self._usb_root
        if not root.is_dir():
            return []
        by_port: Dict[str, int] = {}
        for entry in sorted(root.iterdir()):
            name = entry.name
            if name.startswith("usb") or ":" in name or "-" not in name:
                continue
            cls_f = entry / "bDeviceClass"
            if not cls_f.is_file():
                continue
            try:
                if cls_f.read_text(encoding="utf-8").strip() != "09":
                    continue
            except OSError:
                continue
            spd = self._readIntFile(entry / "speed")
            if spd is None:
                continue
            port_key = name.split("-", 1)[1]
            if spd > by_port.get(port_key, 0):
                by_port[port_key] = spd
        return [{"port": k, "speed_mbps": by_port[k]} for k in sorted(by_port)]

    def resolveRoceEndpoint(
        self,
        iface: str,
        ips: Sequence[str],
        net_root: Optional[Path] = None,
        ib_root: Optional[Path] = None,
    ) -> Optional[Dict[str, Any]]:
        """Map an IPv4 NIC to its active RoCEv2 InfiniBand HCA and GID index."""
        n_root = net_root if net_root is not None else self._net_root
        i_root = ib_root if ib_root is not None else self._ib_root
        ib_dir = n_root / iface / "device" / "infiniband"
        if not ib_dir.is_dir():
            return None
        suffixes = set()
        for ip_str in ips:
            try:
                hx = socket.inet_aton(ip_str).hex()
                suffixes.add(f"ffff:{hx[:4]}:{hx[4:]}".lower())
            except OSError:
                continue
        for entry in sorted(ib_dir.iterdir()):
            ib_dev = entry.name
            port_dir = i_root / ib_dev / "ports" / "1"
            st_file = port_dir / "state"
            try:
                if st_file.is_file() and "ACTIVE" not in st_file.read_text(encoding="utf-8"):
                    continue
            except OSError:
                continue
            best_gid = self._selectRoceGid(port_dir, suffixes)
            return {"ib_dev": ib_dev, "gid_idx": best_gid}
        return None

    @staticmethod
    def _selectRoceGid(port_dir: Path, suffixes: Sequence[str] | set[str]) -> int:
        """Select preferred RoCEv2 GID index matching interface IPv4 suffixes."""
        best_gid = 3
        gids_dir = port_dir / "gids"
        for gid_f in sorted(gids_dir.iterdir()) if gids_dir.is_dir() else []:
            if not gid_f.name.isdigit():
                continue
            try:
                g_txt = gid_f.read_text(encoding="utf-8").strip().lower()
                if suffixes and not any(g_txt.endswith(sfx) for sfx in suffixes):
                    continue
                t_file = port_dir / "gid_attrs" / "types" / gid_f.name
                t_txt = (
                    t_file.read_text(encoding="utf-8").strip().lower()
                    if t_file.is_file()
                    else "v2"
                )
                best_gid = int(gid_f.name)
                if "v2" in t_txt:
                    break
            except OSError:
                continue
        return best_gid

    def measureBlockReadMbs(
        self, dev_path: str, sample_mb: int, workers: int = 1
    ) -> Optional[float]:
        """Measure uncached sequential read MB/s via 1..N direct dd workers."""
        if sample_mb <= 0 or not dev_path.startswith("/dev/"):
            return None
        n_workers = max(1, int(workers))
        blocks_each = max(1, (sample_mb // 16) // n_workers)
        procs: List[Any] = []
        t0 = time.monotonic()
        for idx in range(n_workers):
            cmd = [
                "sudo",
                "-n",
                "dd",
                f"if={dev_path}",
                "of=/dev/null",
                "bs=16M",
                f"count={blocks_each}",
                f"skip={idx * blocks_each}",
                "iflag=direct",
                "status=none",
            ]
            procs.append(
                self._popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            )
        codes = [p.wait() for p in procs]
        dt = time.monotonic() - t0
        if any(c != 0 for c in codes) or dt <= 0.0:
            return None
        return ((n_workers * blocks_each * 16 * 1024 * 1024) / 1_000_000.0) / dt

    def probeLocalNics(self) -> Tuple[List[Dict[str, Any]], Optional[Dict[str, str]]]:
        """Inspect IPv4-addressed Linux NICs, RoCEv2 GIDs, and default gateway."""
        ip_map: Dict[str, List[str]] = {}
        ip_res = self._runner(
            ["ip", "-o", "-4", "addr", "show"],
            capture_output=True, text=True, check=False,
        )
        for line in (ip_res.stdout or "").splitlines() if ip_res.returncode == 0 else []:
            parts = line.split()
            if len(parts) >= 4:
                ip_map.setdefault(parts[1], []).append(parts[3].split("/")[0])

        gw_info: Optional[Dict[str, str]] = None
        rt_res = self._runner(
            ["ip", "route", "show", "default"],
            capture_output=True, text=True, check=False,
        )
        if rt_res.returncode == 0 and (rt_res.stdout or "").strip():
            toks = rt_res.stdout.splitlines()[0].split()
            if "via" in toks and "dev" in toks:
                gw_info = {
                    "gw_ip": toks[toks.index("via") + 1],
                    "iface": toks[toks.index("dev") + 1],
                }

        nics: List[Dict[str, Any]] = []
        if not self._net_root.is_dir():
            return nics, gw_info
        for entry in sorted(self._net_root.iterdir()):
            name = entry.name
            ips = ip_map.get(name, [])
            if not ips or name == "lo" or name.startswith(self.SKIP_NIC_PREFIXES):
                continue
            nics.append(
                {
                    "iface": name,
                    "speed_mbps": self._readIntFile(entry / "speed"),
                    "mtu": self._readIntFile(entry / "mtu"),
                    "ips": ips,
                    "roce": self.resolveRoceEndpoint(name, ips),
                }
            )
        return nics, gw_info

    def probeLocalStorage(
        self, sample_mb: int, skip_bench: bool = False, details: bool = False
    ) -> List[Dict[str, Any]]:
        """Inspect local NVMe/LVM and USB mounts, port ceilings, and direct MB/s."""
        res = self._runner(
            ["lsblk", "-p", "-J", "-o", "NAME,KNAME,UUID,MOUNTPOINT,TRAN,PKNAME"],
            capture_output=True, text=True, check=False,
        )
        if res.returncode != 0 or not (res.stdout or "").strip():
            return []
        drives: List[Dict[str, Any]] = []

        def walk(items: Sequence[Any], root_kname: str = "", p_tran: str = "") -> None:
            for blk in items:
                if not isinstance(blk, Mapping):
                    continue
                bname = str(blk.get("name") or "")
                kname = Path(str(blk.get("kname") or bname)).name
                tran = str(blk.get("tran") or p_tran or "").lower()
                cur_root = root_kname or Path(str(blk.get("pkname") or kname)).name
                mp = str(blk.get("mountpoint") or "")
                uuid = str(blk.get("uuid") or "")
                if mp == "/" or mp.startswith("/mnt/cluster/ext/") or (uuid and tran == "usb"):
                    dev_p = bname if bname.startswith("/dev/") else f"/dev/{bname}"
                    usb_spd, via_hub, host_mbps, hub_mbps = self.inspectUsbAncestry(
                        self._block_root / cur_root
                    )
                    workers = (2 if usb_spd else 4) if details else 1
                    mbs = (
                        None
                        if skip_bench
                        else self.measureBlockReadMbs(dev_p, sample_mb, workers=workers)
                    )
                    drives.append(
                        {
                            "dev": dev_p,
                            "uuid": uuid.upper(),
                            "mountpoint": mp,
                            "usb_mbps": usb_spd,
                            "host_port_mbps": host_mbps,
                            "hub_mbps": hub_mbps,
                            "via_hub": via_hub,
                            "actual_mbs": mbs,
                            "probe": "-" if mbs is None else (f"ddx{workers}" if workers > 1 else "dd"),
                        }
                    )
                if isinstance(blk.get("children"), list):
                    walk(blk["children"], cur_root, tran)

        walk(json.loads(res.stdout).get("blockdevices") or [])
        return drives

    def measureGatewayRttMs(self, gw_ip: str) -> Optional[float]:
        """Measure default gateway ICMP round-trip time in milliseconds."""
        res = self._runner(
            ["ping", "-c", "2", "-W", "1", gw_ip],
            capture_output=True, text=True, check=False,
        )
        match = re.search(r"=\s*[\d.]+/([\d.]+)/", res.stdout or "")
        return float(match.group(1)) if match else None

    def measureWanDownMbs(
        self, sample_mb: int = 32, details: bool = False
    ) -> Tuple[Optional[float], str]:
        """Measure Router-to-Internet downlink MB/s (multi-stream under details)."""
        streams = 4 if details else 1
        dur_cap = 8.0 if details else 4.0
        warmup = 1.0 if details else 0.0
        per_bytes = max(8, min(sample_mb, 64 if details else 32)) * 1_000_000
        url = f"https://speed.cloudflare.com/__down?bytes={per_bytes}"
        t0 = time.monotonic()

        def pull_one() -> Tuple[int, int]:
            req = urllib.request.Request(
                url, headers={"User-Agent": "metaclaw-conduit-auditor/1.0"}
            )
            all_b, steady_b = 0, 0
            try:
                with self._url_opener(req, timeout=int(dur_cap) + 3) as resp:
                    while time.monotonic() - t0 < dur_cap:
                        buf = resp.read(512 * 1024)
                        if not buf:
                            break
                        all_b += len(buf)
                        if time.monotonic() - t0 >= warmup:
                            steady_b += len(buf)
            except OSError:
                pass
            return all_b, steady_b

        with concurrent.futures.ThreadPoolExecutor(max_workers=streams) as pool:
            results = list(pool.map(lambda _i: pull_one(), range(streams)))
        dt = time.monotonic() - t0
        tot_all = sum(r[0] for r in results)
        tot_steady = sum(r[1] for r in results)
        tag = f"https{streams}" if streams > 1 else "https"
        if details and dt > warmup + 1.0 and tot_steady >= 2_000_000:
            return (tot_steady / 1_000_000.0) / (dt - warmup), tag
        if tot_all >= 1_000_000 and dt > 0.0:
            return (tot_all / 1_000_000.0) / dt, tag
        return None, "-"

    def _runSrc(
        self, src_ip: Optional[str], user: str, key: Optional[str], sh_cmd: str
    ) -> subprocess.CompletedProcess[str]:
        """Run sh_cmd locally via bash or on src_ip via accept-new OpenSSH."""
        if src_ip is None:
            return self._runner(
                ["bash", "-lc", sh_cmd], capture_output=True, text=True, check=False
            )
        return self.sshCmd(src_ip, user, key, sh_cmd)

    def _measureRdmaBw(
        self,
        src_ip: Optional[str],
        dst_bind_ip: str,
        dst_ssh_ip: str,
        user: str,
        key: Optional[str],
        duration: int,
        roce_src: Optional[Mapping[str, Any]],
        roce_dst: Optional[Mapping[str, Any]],
    ) -> Optional[Tuple[float, str]]:
        """Benchmark RoCEv2 DAC throughput via ib_write_bw when installed."""
        if (
            self.sshCmd(dst_ssh_ip, user, key, "command -v ib_write_bw").returncode != 0
            or self._runSrc(src_ip, user, key, "command -v ib_write_bw").returncode != 0
        ):
            return None
        s_fl = (
            f"-d {shlex.quote(str(roce_dst['ib_dev']))} -x {int(roce_dst.get('gid_idx', 3))}"
            if (roce_dst and roce_dst.get("ib_dev"))
            else ""
        )
        c_fl = (
            f"-d {shlex.quote(str(roce_src['ib_dev']))} -x {int(roce_src.get('gid_idx', 3))}"
            if (roce_src and roce_src.get("ib_dev"))
            else ""
        )
        self.sshCmd(
            dst_ssh_ip,
            user,
            key,
            f"pkill -x ib_write_bw >/dev/null 2>&1 || true; "
            f"nohup ib_write_bw {s_fl} -F -D {duration} -q 8 >/dev/null 2>&1 </dev/null &",
        )
        self._sleep(0.45)
        ib_out = self._runSrc(
            src_ip,
            user,
            key,
            f"ib_write_bw {c_fl} -F -D {duration} -q 8 {shlex.quote(dst_bind_ip)}",
        )
        for ln in reversed((ib_out.stdout or "").splitlines()):
            cols = ln.split()
            if len(cols) >= 4 and cols[0].isdigit():
                try:
                    return float(cols[3]) * 1.048576, "rdma"
                except ValueError:
                    pass
        return None

    def _measureIperfBw(
        self,
        src_ip: Optional[str],
        dst_bind_ip: str,
        dst_ssh_ip: str,
        user: str,
        key: Optional[str],
        streams: int,
        duration: int,
    ) -> Optional[Tuple[float, str]]:
        """Benchmark peer TCP throughput via iperf3 JSON mode when installed."""
        if (
            self.sshCmd(dst_ssh_ip, user, key, "command -v iperf3").returncode != 0
            or self._runSrc(src_ip, user, key, "command -v iperf3").returncode != 0
        ):
            return None
        self.sshCmd(
            dst_ssh_ip,
            user,
            key,
            f"iperf3 -s -1 -B {shlex.quote(dst_bind_ip)} -p 5209 -D >/dev/null 2>&1",
        )
        self._sleep(0.3)
        ip_out = self._runSrc(
            src_ip,
            user,
            key,
            f"iperf3 -c {shlex.quote(dst_bind_ip)} -p 5209 -P {streams} -t {duration} -J",
        )
        try:
            bps = float(json.loads(ip_out.stdout)["end"]["sum_received"]["bits_per_second"])
            return bps / 8_000_000.0, f"iperf{streams}"
        except (KeyError, ValueError, TypeError):
            return None

    def _measurePyTcpBw(
        self,
        src_ip: Optional[str],
        dst_bind_ip: str,
        dst_ssh_ip: str,
        user: str,
        key: Optional[str],
        duration: int,
    ) -> Tuple[Optional[float], str]:
        """Fallback TCP throughput benchmark using stdlib Python sockets."""
        sink = (
            "import socket; s=socket.socket(); "
            "s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1); "
            f"s.bind(({dst_bind_ip!r},5209)); s.listen(1); s.settimeout(12); "
            "c,_=s.accept();\nwhile c.recv(1048576): pass\nc.close(); s.close()"
        )
        self.sshCmd(
            dst_ssh_ip,
            user,
            key,
            f"nohup python3 -c {shlex.quote(sink)} >/dev/null 2>&1 </dev/null &",
        )
        self._sleep(0.35)
        send = (
            "import socket,time; c=socket.create_connection(("
            f"{dst_bind_ip!r},5209),timeout=5); b=b'x'*4194304; t0=time.monotonic(); n=0\n"
            f"while time.monotonic()-t0<{duration}: c.sendall(b); n+=len(b)\n"
            "c.close(); dt=time.monotonic()-t0; print(f'{(n/1e6)/dt:.1f}')"
        )
        py_out = self._runSrc(src_ip, user, key, f"python3 -c {shlex.quote(send)}")
        try:
            return float((py_out.stdout or "").strip().splitlines()[-1]), "py-tcp"
        except (IndexError, ValueError):
            return None, "err"

    def measurePeerNetworkMbs(
        self,
        src_ip: Optional[str],
        dst_bind_ip: str,
        dst_ssh_ip: str,
        user: str,
        key: Optional[str],
        streams: int = 4,
        duration: int = 2,
        roce_src: Optional[Mapping[str, Any]] = None,
        roce_dst: Optional[Mapping[str, Any]] = None,
    ) -> Tuple[Optional[float], str]:
        """Benchmark peer link via RoCEv2 ib_write_bw, iperf3, or Python TCP."""
        if dst_bind_ip.startswith("10.99."):
            rdma = self._measureRdmaBw(
                src_ip, dst_bind_ip, dst_ssh_ip, user, key, duration, roce_src, roce_dst
            )
            if rdma is not None:
                return rdma
        iperf = self._measureIperfBw(
            src_ip, dst_bind_ip, dst_ssh_ip, user, key, streams, duration
        )
        if iperf is not None:
            return iperf
        return self._measurePyTcpBw(src_ip, dst_bind_ip, dst_ssh_ip, user, key, duration)

    def probeLocalPayload(
        self, sample_mb: int, skip_disk: bool = False, details: bool = False
    ) -> Dict[str, Any]:
        """Collect complete local NIC, gateway, USB hub, and storage telemetry."""
        nics, gw = self.probeLocalNics()
        return {
            "nics": nics,
            "gateway": gw,
            "hubs": self.probeLocalUsbHubs(),
            "storage": self.probeLocalStorage(
                sample_mb, skip_bench=skip_disk, details=details
            ),
        }
