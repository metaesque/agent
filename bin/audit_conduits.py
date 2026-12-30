#!/usr/bin/env python3
"""Zero-CWD 3-segment cable, switch, router, WAN, USB hub, and SSD auditor."""

import argparse
import concurrent.futures
import getpass
import json
import os
from pathlib import Path
import re
import shlex
import socket
import subprocess
import sys
import time
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple
import urllib.request

_SCRIPT_DIR = Path(__file__).resolve().parent
_AGENT_ROOT = _SCRIPT_DIR.parent
for _py_dir in (
    _AGENT_ROOT / "lib" / "python",
    _AGENT_ROOT.parent / "core" / "lib" / "python",
):
    if _py_dir.is_dir() and str(_py_dir) not in sys.path:
        sys.path.insert(0, str(_py_dir))

from mxy.agent import core, hardware  # HardwareRegistry, HostPaths  # noqa: E402
from mxy.core import log  # ProgressColumn, TextTable  # noqa: E402


def emitProgress(stream: Optional[Any], label: str, elapsed_s: float) -> None:
    """Write one TERM=dumb-safe progress line with elapsed seconds."""
    if stream is not None:
        stream.write(f"  [conduits] {label} ({elapsed_s:.2f}s)\n")
        stream.flush()


def formatNegotiated(
    speed_mbps: Optional[int], kind: str = "net", mtu: Optional[int] = None
) -> str:
    """Format physical-layer negotiated link speed for 10-char table cells."""
    if kind == "usb":
        return f"USB {speed_mbps}M" if speed_mbps else "USB"
    if kind == "dac":
        return f"{(speed_mbps or 200000) // 1000}G/m{mtu or 1500}"
    if speed_mbps and speed_mbps >= 1000:
        gbps = speed_mbps / 1000.0
        lbl = str(int(gbps)) if gbps.is_integer() else f"{gbps:.1f}"
        return f"{lbl}GbE"
    return f"{speed_mbps or '?'}M"


def formatUsbTier(speed_mbps: Optional[int]) -> str:
    """Format a USB bus/device Mb/s capability as a compact tier tag."""
    if not speed_mbps:
        return "USB"
    if speed_mbps >= 20000:
        return f"USB{speed_mbps // 1000}G"
    if speed_mbps >= 1000:
        return f"USB{speed_mbps // 1000}G"
    return f"USB{speed_mbps}M"


def resolveTheoreticalMbs(kind: str, spec: Mapping[str, Any]) -> float:
    """Compute theoretical decimal MB/s (1e6 B/s) from HardwareRegistry specs."""
    if kind == "dac":
        return float(spec.get("speed_gbps") or 200.0) * 125.0
    if kind == "net":
        return float(spec.get("speed_gbps") or 2.5) * 125.0
    ssd = spec.get("ssd") if isinstance(spec.get("ssd"), Mapping) else spec
    raw_rate = float(ssd.get("read_speed_gbps") or 0.0)
    arch = str(ssd.get("arch") or "").lower()
    if ("nvme" in arch or "pcie" in arch) and 0.0 < raw_rate <= 20.0:
        return raw_rate * 1000.0
    return raw_rate * 125.0


def classifyConduit(
    actual_mbs: Optional[float],
    theo_mbs: float,
    neg_mbps: Optional[int] = None,
    mtu: Optional[int] = None,
    end_a_mbs: Optional[float] = None,
    end_b_mbs: Optional[float] = None,
) -> str:
    """Classify conduit health across 3-segment caps, PHY/USB speed, and MTU."""
    neg_mbs = (neg_mbps / 8.0) if (neg_mbps and neg_mbps > 0) else None
    if neg_mbps == 480 and (theo_mbs > 100 or (end_b_mbs and end_b_mbs > 100)):
        if end_a_mbs is not None and end_a_mbs <= 65.0:
            return "USB2-PORT!"
        return "USB2-CABLE!"
    if neg_mbs is not None and theo_mbs > 0 and neg_mbs < theo_mbs * 0.85:
        if neg_mbps == 5000 and theo_mbs >= 1000:
            return "5G-HUB-CAP"
        if neg_mbps == 10000 and theo_mbs >= 1800:
            return "10G-HOSTCAP"
        return "DOWNGRADE"
    if (
        neg_mbps == 10000
        and end_a_mbs is not None
        and end_b_mbs is not None
        and end_b_mbs >= 1800
        and end_a_mbs < end_b_mbs * 0.85
    ):
        if actual_mbs is not None and theo_mbs > 0:
            pct = int(round((actual_mbs / theo_mbs) * 100.0))
            return f"10G-CAP({pct}%)"
        return "10G-HOSTCAP"
    if actual_mbs is None or theo_mbs <= 0:
        if mtu is not None and neg_mbps and neg_mbps >= 100000 and mtu < 4200:
            return "MTU-1500"
        return "LINK-ONLY"
    pct = int(round((actual_mbs / theo_mbs) * 100.0))
    if mtu is not None and neg_mbps and neg_mbps >= 100000 and mtu < 4200 and pct < 70:
        return f"MTU1500({pct}%)"
    if pct >= 65:
        return f"OK ({pct}%)"
    if pct >= 35:
        return f"MOD ({pct}%)"
    return f"SLOW ({pct}%)"


def _resolveUsbHostPortMbps(
    root_hub: Optional[Path], top_dev_name: str
) -> Optional[int]:
    """Read host xHCI physical port ceiling via port/peer or companion bus."""
    if root_hub is None or not root_hub.is_dir():
        return None
    try:
        root_spd = int(float((root_hub / "speed").read_text("utf-8").strip()))
    except (OSError, ValueError):
        root_spd = 0
    if root_spd >= 5000:
        return root_spd
    m_top = re.match(r"^(\d+)-(\d+)$", top_dev_name)
    if m_top:
        b_num, p_num = m_top.group(1), m_top.group(2)
        peer = root_hub / f"{b_num}-0:1.0" / f"usb{b_num}-port{p_num}" / "peer"
        if peer.exists():
            for anc in (peer.resolve(), *peer.resolve().parents):
                if re.match(r"^usb\d+$", anc.name) and (anc / "speed").is_file():
                    try:
                        return max(
                            root_spd,
                            int(float((anc / "speed").read_text("utf-8").strip())),
                        )
                    except (OSError, ValueError):
                        break
    try:
        maxchild = int((root_hub / "maxchild").read_text("utf-8").strip())
    except (OSError, ValueError):
        maxchild = 0
    if maxchild == 1 and root_hub.parent.is_dir():
        best = root_spd
        for sib in root_hub.parent.glob("usb*"):
            try:
                best = max(best, int(float((sib / "speed").read_text("utf-8").strip())))
            except (OSError, ValueError):
                continue
        return best or None
    return root_spd or None


def inspectUsbAncestry(
    sys_block_dir: Path,
) -> Tuple[Optional[int], bool, Optional[int], Optional[int]]:
    """Return (neg_mbps, via_hub, host_port_mbps, hub_mbps) from Linux sysfs."""
    dev_link = sys_block_dir / "device"
    if not dev_link.exists():
        return None, False, None, None
    resolved = dev_link.resolve()
    chain = (resolved, *resolved.parents)
    usb_spd: Optional[int] = None
    leaf_usb: Optional[Path] = None
    via_hub = False
    hub_spd: Optional[int] = None
    root_hub: Optional[Path] = None
    top_dev = ""
    for cand in chain:
        if re.match(r"^usb\d+$", cand.name):
            root_hub = cand
            break
        if re.match(r"^\d+-\d+$", cand.name):
            top_dev = cand.name
        if usb_spd is None and (cand / "speed").is_file():
            try:
                val = int(float((cand / "speed").read_text("utf-8").strip()))
                if val > 0:
                    usb_spd, leaf_usb = val, cand
            except (OSError, ValueError):
                pass
        elif leaf_usb is not None and (cand / "bDeviceClass").is_file():
            try:
                if (cand / "bDeviceClass").read_text("utf-8").strip() == "09":
                    via_hub = True
                    if (cand / "speed").is_file():
                        hub_spd = int(float((cand / "speed").read_text("utf-8").strip()))
            except (OSError, ValueError):
                pass
    host_mbps = _resolveUsbHostPortMbps(root_hub, top_dev) if usb_spd else None
    return usb_spd, via_hub, host_mbps, hub_spd


def probeLocalUsbHubs(
    usb_root: Path = Path("/sys/bus/usb/devices"),
) -> List[Dict[str, Any]]:
    """Discover external USB hubs, collapsing USB2/USB3 companion hub nodes."""
    if not usb_root.is_dir():
        return []
    by_port: Dict[str, int] = {}
    for entry in sorted(usb_root.iterdir()):
        name = entry.name
        if name.startswith("usb") or ":" in name or "-" not in name:
            continue
        cls_f, spd_f = entry / "bDeviceClass", entry / "speed"
        if not cls_f.is_file() or not spd_f.is_file():
            continue
        try:
            if cls_f.read_text("utf-8").strip() != "09":
                continue
            spd = int(float(spd_f.read_text("utf-8").strip()))
        except (OSError, ValueError):
            continue
        port_key = name.split("-", 1)[1]
        if spd > by_port.get(port_key, 0):
            by_port[port_key] = spd
    return [{"port": k, "speed_mbps": by_port[k]} for k in sorted(by_port)]


def resolveRoceEndpoint(
    iface: str,
    ips: Sequence[str],
    net_root: Path = Path("/sys/class/net"),
    ib_root: Path = Path("/sys/class/infiniband"),
) -> Optional[Dict[str, Any]]:
    """Map an IPv4 NIC to its active RoCEv2 InfiniBand HCA and GID index."""
    ib_dir = net_root / iface / "device" / "infiniband"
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
        port_dir = ib_root / ib_dev / "ports" / "1"
        st_file = port_dir / "state"
        try:
            if st_file.is_file() and "ACTIVE" not in st_file.read_text("utf-8"):
                continue
        except OSError:
            continue
        best_gid = 3
        gids_dir = port_dir / "gids"
        for gid_f in sorted(gids_dir.iterdir()) if gids_dir.is_dir() else []:
            if not gid_f.name.isdigit():
                continue
            try:
                g_txt = gid_f.read_text("utf-8").strip().lower()
                if suffixes and not any(g_txt.endswith(sfx) for sfx in suffixes):
                    continue
                t_file = port_dir / "gid_attrs" / "types" / gid_f.name
                t_txt = t_file.read_text("utf-8").strip().lower() if t_file.is_file() else "v2"
                best_gid = int(gid_f.name)
                if "v2" in t_txt:
                    break
            except OSError:
                continue
        return {"ib_dev": ib_dev, "gid_idx": best_gid}
    return None


def measureBlockReadMbs(
    dev_path: str, sample_mb: int, workers: int = 1
) -> Optional[float]:
    """Measure read-only uncached sequential MB/s via 1..N direct dd workers."""
    if sample_mb <= 0 or not dev_path.startswith("/dev/"):
        return None
    n_workers = max(1, int(workers))
    blocks_each = max(1, (sample_mb // 16) // n_workers)
    procs: List[subprocess.Popen[bytes]] = []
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
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        )
    codes = [p.wait() for p in procs]
    dt = time.monotonic() - t0
    if any(c != 0 for c in codes) or dt <= 0.005:
        return None
    return ((n_workers * blocks_each * 16 * 1024 * 1024) / 1_000_000.0) / dt


def probeLocalNics() -> Tuple[List[Dict[str, Any]], Optional[Dict[str, str]]]:
    """Inspect IPv4-addressed Linux NICs, RoCEv2 GIDs, and default gateway."""
    skip = ("lo", "docker", "br-", "veth", "tailscale")
    ip_map: Dict[str, List[str]] = {}
    ip_res = subprocess.run(
        ["ip", "-o", "-4", "addr", "show"],
        capture_output=True,
        text=True,
        check=False,
    )
    for line in ip_res.stdout.splitlines() if ip_res.returncode == 0 else []:
        parts = line.split()
        if len(parts) >= 4:
            ip_map.setdefault(parts[1], []).append(parts[3].split("/")[0])

    gw_info: Optional[Dict[str, str]] = None
    rt_res = subprocess.run(
        ["ip", "route", "show", "default"],
        capture_output=True,
        text=True,
        check=False,
    )
    if rt_res.returncode == 0 and rt_res.stdout.strip():
        toks = rt_res.stdout.splitlines()[0].split()
        if "via" in toks and "dev" in toks:
            gw_info = {
                "gw_ip": toks[toks.index("via") + 1],
                "iface": toks[toks.index("dev") + 1],
            }

    nics: List[Dict[str, Any]] = []
    net_root = Path("/sys/class/net")
    for entry in sorted(net_root.iterdir()) if net_root.is_dir() else []:
        name = entry.name
        ips = ip_map.get(name, [])
        if not ips or name == "lo" or name.startswith(skip):
            continue
        vals: Dict[str, Optional[int]] = {"speed": None, "mtu": None}
        for attr in ("speed", "mtu"):
            try:
                v = int((entry / attr).read_text("utf-8").strip())
                if v > 0:
                    vals[attr] = v
            except (OSError, ValueError):
                pass
        nics.append(
            {
                "iface": name,
                "speed_mbps": vals["speed"],
                "mtu": vals["mtu"],
                "ips": ips,
                "roce": resolveRoceEndpoint(name, ips),
            }
        )
    return nics, gw_info


def probeLocalStorage(
    sample_mb: int, skip_bench: bool = False, details: bool = False
) -> List[Dict[str, Any]]:
    """Inspect local NVMe/LVM and USB mounts, port ceilings, and direct MB/s."""
    res = subprocess.run(
        ["lsblk", "-p", "-J", "-o", "NAME,KNAME,UUID,MOUNTPOINT,TRAN,PKNAME"],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0 or not res.stdout.strip():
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
                usb_spd, via_hub, host_mbps, hub_mbps = inspectUsbAncestry(
                    Path("/sys/class/block") / cur_root
                )
                workers = (2 if usb_spd else 4) if details else 1
                mbs = (
                    None
                    if skip_bench
                    else measureBlockReadMbs(dev_p, sample_mb, workers=workers)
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


def measureGatewayRttMs(gw_ip: str) -> Optional[float]:
    """Measure Switch-to-Router default gateway ICMP round-trip time in ms."""
    res = subprocess.run(
        ["ping", "-c", "2", "-W", "1", gw_ip],
        capture_output=True,
        text=True,
        check=False,
    )
    match = re.search(r"=\s*[\d.]+/([\d.]+)/", res.stdout or "")
    return float(match.group(1)) if match else None


def measureWanDownMbs(
    sample_mb: int = 32, details: bool = False
) -> Tuple[Optional[float], str]:
    """Measure Router-to-Internet downlink MB/s (multi-stream under --details)."""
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
            with urllib.request.urlopen(req, timeout=int(dur_cap) + 3) as resp:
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
    if tot_all >= 1_000_000 and dt > 0.05:
        return (tot_all / 1_000_000.0) / dt, tag
    return None, "-"


def _sshCmd(
    ip: str, user: str, key: Optional[str], remote_sh: str
) -> subprocess.CompletedProcess[str]:
    """Run a non-TTY remote shell command via native OpenSSH."""
    cmd = ["ssh", "-o", "StrictHostKeyChecking=no", "-o", "LogLevel=ERROR"]
    if key:
        cmd.extend(["-i", key])
    cmd.extend([f"{user}@{ip}", remote_sh])
    return subprocess.run(cmd, capture_output=True, text=True, check=False)


def measurePeerNetworkMbs(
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
    def run_src(sh_cmd: str) -> subprocess.CompletedProcess[str]:
        if src_ip is None:
            return subprocess.run(
                ["bash", "-lc", sh_cmd], capture_output=True, text=True, check=False
            )
        return _sshCmd(src_ip, user, key, sh_cmd)

    if dst_bind_ip.startswith("10.99."):
        if (
            _sshCmd(dst_ssh_ip, user, key, "command -v ib_write_bw").returncode == 0
            and run_src("command -v ib_write_bw").returncode == 0
        ):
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
            _sshCmd(
                dst_ssh_ip,
                user,
                key,
                f"pkill -x ib_write_bw >/dev/null 2>&1 || true; "
                f"nohup ib_write_bw {s_fl} -F -D {duration} -q 8 >/dev/null 2>&1 </dev/null &",
            )
            time.sleep(0.45)
            ib_out = run_src(
                f"ib_write_bw {c_fl} -F -D {duration} -q 8 {shlex.quote(dst_bind_ip)}"
            )
            for ln in reversed(ib_out.stdout.splitlines()):
                cols = ln.split()
                if len(cols) >= 4 and cols[0].isdigit():
                    try:
                        return float(cols[3]) * 1.048576, "rdma"
                    except ValueError:
                        pass

    if (
        _sshCmd(dst_ssh_ip, user, key, "command -v iperf3").returncode == 0
        and run_src("command -v iperf3").returncode == 0
    ):
        _sshCmd(
            dst_ssh_ip,
            user,
            key,
            f"iperf3 -s -1 -B {shlex.quote(dst_bind_ip)} -p 5209 -D >/dev/null 2>&1",
        )
        time.sleep(0.3)
        ip_out = run_src(
            f"iperf3 -c {shlex.quote(dst_bind_ip)} -p 5209 -P {streams} -t {duration} -J"
        )
        try:
            bps = float(json.loads(ip_out.stdout)["end"]["sum_received"]["bits_per_second"])
            return bps / 8_000_000.0, f"iperf{streams}"
        except (KeyError, ValueError, TypeError):
            pass

    sink = (
        "import socket; s=socket.socket(); s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1); "
        f"s.bind(({dst_bind_ip!r},5209)); s.listen(1); s.settimeout(12); "
        "c,_=s.accept();\nwhile c.recv(1048576): pass\nc.close(); s.close()"
    )
    _sshCmd(dst_ssh_ip, user, key, f"nohup python3 -c {shlex.quote(sink)} >/dev/null 2>&1 </dev/null &")
    time.sleep(0.35)
    send = (
        "import socket,time; c=socket.create_connection(("
        f"{dst_bind_ip!r},5209),timeout=5); b=b'x'*4194304; t0=time.monotonic(); n=0\n"
        f"while time.monotonic()-t0<{duration}: c.sendall(b); n+=len(b)\n"
        "c.close(); dt=time.monotonic()-t0; print(f'{(n/1e6)/dt:.1f}')"
    )
    py_out = run_src(f"python3 -c {shlex.quote(send)}")
    try:
        return float(py_out.stdout.strip().splitlines()[-1]), "py-tcp"
    except (IndexError, ValueError):
        return None, "err"


def _fetchClusterProbes(
    agent_root: Path,
    sample_mb: int,
    skip_disk: bool,
    local_only: bool,
    details: bool = False,
    pstream: Optional[Any] = None,
) -> Tuple[Dict[str, Dict[str, Any]], str, Optional[str]]:
    """Collect local and remote JSON hardware probes with per-node timing."""
    prof_path = core.HostPaths.resolveProfilePath(agent_root)
    nodes = (
        (json.loads(prof_path.read_text("utf-8")).get("nodes") or [])
        if prof_path.is_file() and not local_only
        else [{"hostname": socket.gethostname(), "hardware": {}}]
    )
    local_host = socket.gethostname()
    def_user = os.environ.get("USER") or getpass.getuser()
    key_p = Path.home() / ".ssh" / "id_ed25519_metaesque"
    ssh_key = str(key_p) if key_p.is_file() else None
    probes: Dict[str, Dict[str, Any]] = {}
    for node in nodes:
        host = str(node.get("hostname") or "")
        ip = str((node.get("hardware") or {}).get("ip_address") or "")
        user = str(node.get("ssh_user") or def_user)
        t0 = time.monotonic()
        if host == local_host or local_only:
            nics, gw = probeLocalNics()
            probes[host] = {
                "nics": nics,
                "gateway": gw,
                "hubs": probeLocalUsbHubs(),
                "storage": probeLocalStorage(sample_mb, skip_bench=skip_disk, details=details),
                "ip": ip,
                "user": user,
            }
        elif ip:
            rcmd = (
                "cd ~/workspace/src/projects/agent && "
                f"python3 ./bin/audit_conduits.py --json-local --sample-mb {int(sample_mb)}"
                + (" --skip-disk" if skip_disk else "")
                + (" --details" if details else "")
            )
            out = _sshCmd(ip, user, ssh_key, rcmd)
            if out.returncode == 0 and out.stdout.strip():
                loaded = json.loads(out.stdout)
                loaded.update({"ip": ip, "user": user})
                probes[host] = loaded
        if host in probes:
            n_drv = len(probes[host].get("storage") or [])
            emitProgress(
                pstream,
                f"host scan {host}: {len(probes[host].get('nics') or [])} NIC(s), {n_drv} drive(s)",
                time.monotonic() - t0,
            )
    return probes, local_host, ssh_key


def _makeRow(
    conduit: str,
    path: str,
    end_a_desc: str,
    end_a_mbs: float,
    cable_desc: str,
    cable_mbs: float,
    end_b_desc: str,
    end_b_mbs: float,
    negotiated: str,
    neg_mbs: Optional[float],
    actual_mbs: Optional[float],
    method: str,
    status: str,
) -> Dict[str, Any]:
    """Construct a normalized 3-segment conduit row dictionary."""
    return {
        "conduit": conduit,
        "path": path,
        "end_a_desc": end_a_desc,
        "end_a_mbs": end_a_mbs,
        "cable_desc": cable_desc,
        "cable_mbs": cable_mbs,
        "end_b_desc": end_b_desc,
        "end_b_mbs": end_b_mbs,
        "theo_mbs": min(end_a_mbs, cable_mbs, end_b_mbs),
        "neg_mbs": neg_mbs,
        "negotiated": negotiated,
        "actual_mbs": actual_mbs,
        "method": method,
        "status": status,
    }


def _appendHostStorageAndHubRows(
    rows: List[Dict[str, Any]],
    host: str,
    pdata: Mapping[str, Any],
    node_hw: Mapping[str, Any],
    uuid_ssd: Mapping[str, Tuple[str, Mapping[str, Any]]],
) -> None:
    """Append 3-segment USB hub, external SSD, and internal NVMe rows."""
    for hub in pdata.get("hubs") or []:
        h_spd = hub.get("speed_mbps") or 0
        st = "USB2-CABLE!" if h_spd <= 480 else ("USB3-5G" if h_spd == 5000 else "USB3-10G")
        rows.append(
            _makeRow(
                f"usb_hub (p{hub['port']})",
                f"{host[:7]}/usb",
                f"{host[:6]}:USB-10G",
                1250.0,
                "USB-C-lead",
                1250.0,
                "USB-Hub",
                1250.0,
                formatNegotiated(h_spd, "usb"),
                (h_spd / 8.0) if h_spd else None,
                None,
                "sysfs",
                st,
            )
        )
    for drv in pdata.get("storage") or []:
        uuid = drv.get("uuid") or ""
        usb_spd = drv.get("usb_mbps")
        act = drv.get("actual_mbs")
        prb = str(drv.get("probe") or ("dd" if act is not None else "-"))
        if uuid in uuid_ssd:
            s_uid, s_rec = uuid_ssd[uuid]
            dev_theo = resolveTheoreticalMbs("ssd", s_rec)
            h_mbps = drv.get("host_port_mbps") or (20000 if "spark" in host else 10000)
            end_a_mbs = h_mbps / 8.0
            end_a_lbl = f"{host[:6]}:{formatUsbTier(h_mbps)}"
            if drv.get("via_hub"):
                hub_m = drv.get("hub_mbps") or 5000
                cab_mbs, cab_lbl = hub_m / 8.0, f"Hub-{formatUsbTier(hub_m)}"
            else:
                cab_gbps = float(s_rec.get("cable_gbps") or 40.0)
                cab_mbs, cab_lbl = cab_gbps * 125.0, f"USB4-{int(cab_gbps)}G"
            dev_tier = "USB20G" if dev_theo >= 1800 else "USB10G"
            chain = min(end_a_mbs, cab_mbs, dev_theo)
            rows.append(
                _makeRow(
                    s_uid,
                    f"{host[:7]}/{'hub' if drv.get('via_hub') else 'dir'}",
                    end_a_lbl,
                    end_a_mbs,
                    cab_lbl,
                    cab_mbs,
                    f"{s_uid[:7]}:{dev_tier}",
                    dev_theo,
                    formatNegotiated(usb_spd, "usb"),
                    (usb_spd / 8.0) if usb_spd else None,
                    act,
                    prb,
                    classifyConduit(act, chain, usb_spd, None, end_a_mbs, dev_theo),
                )
            )
        elif drv.get("mountpoint") == "/":
            theo = resolveTheoreticalMbs("ssd", node_hw) or 7000.0
            rows.append(
                _makeRow(
                    f"nvme_{host}",
                    host,
                    f"{host[:6]}:PCIe4x4",
                    theo,
                    "M.2-PCIe4",
                    theo,
                    "NVMe-Gen4",
                    theo,
                    "PCIe4 NVMe",
                    theo,
                    act,
                    prb,
                    classifyConduit(act, theo),
                )
            )


def _prependFabricAndWanRows(
    rows: List[Dict[str, Any]],
    probes: Mapping[str, Dict[str, Any]],
    raw_hw: Mapping[str, Dict[str, Any]],
    local_host: str,
    local_lan_spd: int,
    local_lan_theo: float,
    dac_peers: Sequence[Tuple[str, str, Dict[str, Any]]],
    ten_g_peers: Sequence[Tuple[str, str, Dict[str, Any]]],
    ssh_key: Optional[str],
    sample_mb: int,
    wan_mbps: int,
    net_dur: int,
    skip_net: bool,
    skip_wan: bool,
    details: bool,
    pstream: Optional[Any],
) -> None:
    """Prepend gateway, WAN, 10GbE switch, and 200GbE DAC 3-segment rows."""
    gw = (probes.get(local_host) or {}).get("gateway")
    if gw and gw.get("gw_ip"):
        t0 = time.monotonic()
        rtt = None if skip_net else measureGatewayRttMs(gw["gw_ip"])
        if not skip_net:
            emitProgress(pstream, f"lan_gateway ({gw['gw_ip']}) -> {rtt or -1:.1f}ms", time.monotonic() - t0)
        neg_lbl = formatNegotiated(local_lan_spd, "net")
        rows.insert(
            0,
            _makeRow(
                "lan_gateway",
                "sw->router",
                f"sw:{neg_lbl}",
                local_lan_theo,
                "Cat6-Patch",
                1250.0,
                f"router:{neg_lbl}",
                local_lan_theo,
                neg_lbl,
                local_lan_theo,
                None,
                "ping" if rtt is not None else "-",
                f"OK ({rtt:.1f}ms)" if rtt is not None else "LINK-ONLY",
            ),
        )
        if not skip_net and not skip_wan:
            t0 = time.monotonic()
            wan_act, wan_tag = measureWanDownMbs(sample_mb, details=details)
            emitProgress(pstream, f"wan_internet -> {wan_act or 0:.0f} MB/s [{wan_tag}]", time.monotonic() - t0)
            wan_theo = max(12.5, float(wan_mbps) / 8.0)
            rows.insert(
                1,
                _makeRow(
                    "wan_internet",
                    "router->wan",
                    "router:WAN-2.5G",
                    312.5,
                    "Coax-DOCSIS3.1",
                    wan_theo,
                    "isp:CDN-Edge",
                    wan_theo,
                    "DOCSIS/WAN",
                    wan_theo,
                    wan_act,
                    wan_tag,
                    classifyConduit(wan_act, wan_theo) if wan_act else "WAN-SKIP",
                ),
            )

    if len(ten_g_peers) >= 2:
        (h0, _ip0, _n0), (h1, ip1, _n1) = ten_g_peers[:2]
        src_ssh = None if h0 == local_host else probes[h0].get("ip")
        t0 = time.monotonic()
        act, tag = (
            (None, "-")
            if skip_net
            else measurePeerNetworkMbs(
                src_ssh, ip1, probes[h1]["ip"], probes[h1]["user"], ssh_key,
                streams=(8 if details else 4), duration=net_dur,
            )
        )
        if not skip_net:
            emitProgress(pstream, f"lan_10g_switch ({h0}->{h1}) -> {act or 0:.0f} MB/s [{tag}]", time.monotonic() - t0)
        rows.insert(
            0,
            _makeRow(
                "lan_10g_switch",
                f"{h0[:5]}->{h1[:5]}",
                f"{h0[:6]}:RJ45-10G",
                1250.0,
                "Cat6a/10G-SW",
                1250.0,
                f"{h1[:6]}:RJ45-10G",
                1250.0,
                "10GbE",
                1250.0,
                act,
                tag,
                classifyConduit(act, 1250.0, 10000),
            ),
        )

    if len(dac_peers) >= 2:
        (h0, _ip0, nic0), (h1, ip1, nic1) = sorted(dac_peers, key=lambda x: x[1])[:2]
        spd, mtu = nic0.get("speed_mbps") or 200000, nic0.get("mtu") or 1500
        dac_mbs = float((raw_hw.get("cable_dac") or {}).get("speed_gbps") or 200.0) * 125.0
        src_ssh = None if h0 == local_host else probes[h0].get("ip")
        t0 = time.monotonic()
        act, tag = (
            (None, "-")
            if skip_net
            else measurePeerNetworkMbs(
                src_ssh, ip1, probes[h1]["ip"], probes[h1]["user"], ssh_key,
                streams=(16 if details else 8), duration=net_dur,
                roce_src=nic0.get("roce"), roce_dst=nic1.get("roce"),
            )
        )
        if not skip_net:
            emitProgress(pstream, f"cable_dac ({h0}->{h1}) -> {act or 0:.0f} MB/s [{tag}]", time.monotonic() - t0)
        rows.insert(
            0,
            _makeRow(
                "cable_dac (QSFP56)",
                f"{h0[:5]}->{h1[:5]}",
                f"{h0[:6]}:CX7-200G",
                25000.0,
                "QSFP56-DAC",
                dac_mbs,
                f"{h1[:6]}:CX7-200G",
                25000.0,
                formatNegotiated(spd, "dac", mtu),
                spd / 8.0,
                act,
                tag,
                classifyConduit(act, min(25000.0, dac_mbs), spd, mtu),
            ),
        )


def collectClusterRows(
    agent_root: Path,
    sample_mb: int,
    skip_disk: bool,
    skip_net: bool,
    skip_wan: bool,
    local_only: bool,
    wan_mbps: int = 1000,
    details: bool = False,
    pstream: Optional[Any] = None,
) -> List[Dict[str, Any]]:
    """Assemble 3-segment DAC, switch, router, WAN, USB hub, and SSD rows."""
    raw_hw = hardware.HardwareRegistry(agent_root=agent_root).loadRaw()
    uuid_ssd = {
        str(m.get("uuid") or "").upper(): (uid, rec)
        for uid, rec in raw_hw.items()
        if str(rec.get("type") or "") == "ssd"
        for m in (rec.get("mounts") or [])
        if isinstance(m, Mapping) and m.get("uuid")
    }
    probes, local_host, ssh_key = _fetchClusterProbes(
        agent_root, sample_mb, skip_disk, local_only, details=details, pstream=pstream
    )
    local_nics = (probes.get(local_host) or {}).get("nics") or []
    local_lan_spd = next(
        (n.get("speed_mbps") for n in local_nics if not any(a.startswith("10.99.") for a in n.get("ips", []))),
        2500,
    ) or 2500
    local_lan_theo = local_lan_spd / 8.0
    net_dur = 5 if details else 2

    rows: List[Dict[str, Any]] = []
    dac_peers: List[Tuple[str, str, Dict[str, Any]]] = []
    ten_g_peers: List[Tuple[str, str, Dict[str, Any]]] = []

    for host, pdata in probes.items():
        node_hw = raw_hw.get(host) or {}
        for nic in pdata.get("nics") or []:
            ips = nic.get("ips") or []
            spd, mtu = nic.get("speed_mbps"), nic.get("mtu")
            if any(a.startswith("10.99.") for a in ips):
                dac_peers.append((host, next(a for a in ips if a.startswith("10.99.")), nic))
                continue
            if spd and spd >= 10000 and any(a.startswith("10.") for a in ips):
                ten_g_peers.append((host, next(a for a in ips if a.startswith("10.")), nic))
            ports = [p for p in (node_hw.get("ports") or []) if p.get("type") == "RJ45"]
            port_theo = float(ports[0]["speed_gbps"]) * 125.0 if ports else ((spd / 8.0) if spd else 312.5)
            neg_lbl = formatNegotiated(spd, "net")
            act, tag = (None, "-")
            if not skip_net and host != local_host and pdata.get("ip"):
                t0 = time.monotonic()
                act, tag = measurePeerNetworkMbs(
                    None, pdata["ip"], pdata["ip"], pdata["user"], ssh_key,
                    streams=(8 if details else 4), duration=net_dur,
                )
                emitProgress(pstream, f"lan_{host} -> {act or 0:.0f} MB/s [{tag}]", time.monotonic() - t0)
                end_a_lbl = f"{local_host[:5]}:{formatNegotiated(local_lan_spd, 'net')}"
                end_a_mbs = local_lan_theo
                path_lbl = f"ctrl->{host[:6]}"
            else:
                end_a_lbl, end_a_mbs, path_lbl = f"{host[:5]}:{neg_lbl}", port_theo, f"{host[:7]}->sw"
            chain = min(end_a_mbs, 1250.0, port_theo)
            rows.append(
                _makeRow(
                    f"lan_{host}({nic['iface'][:6]})",
                    path_lbl,
                    end_a_lbl,
                    end_a_mbs,
                    "Cat6/LAN-SW",
                    1250.0,
                    f"{host[:5]}:{neg_lbl}" if act else "sw:RJ45",
                    port_theo,
                    neg_lbl,
                    (spd / 8.0) if spd else None,
                    act,
                    tag,
                    classifyConduit(act, chain, spd if host == local_host else None, mtu),
                )
            )
        _appendHostStorageAndHubRows(rows, host, pdata, node_hw, uuid_ssd)

    _prependFabricAndWanRows(
        rows, probes, raw_hw, local_host, local_lan_spd, local_lan_theo,
        dac_peers, ten_g_peers, ssh_key, sample_mb, wan_mbps, net_dur,
        skip_net, skip_wan, details, pstream,
    )
    return rows


def renderConduitTable(
    rows: Sequence[Mapping[str, Any]], details: bool = False
) -> str:
    """Render 80-col compact or 160-col 3-segment (END-A/CABLE/END-B) TextTable."""
    formatted: List[Dict[str, Any]] = []
    for r in rows:
        theo_v = float(r.get("theo_mbs") or 0.0)
        end_a_v = float(r.get("end_a_mbs") or theo_v)
        cab_v = float(r.get("cable_mbs") or theo_v)
        end_b_v = float(r.get("end_b_mbs") or theo_v)
        formatted.append(
            {
                "conduit": str(r.get("conduit") or "-"),
                "path": str(r.get("path") or "-"),
                "end_a_desc": str(r.get("end_a_desc") or "-"),
                "cable_desc": str(r.get("cable_desc") or "-"),
                "end_b_desc": str(r.get("end_b_desc") or "-"),
                "end_a_int": int(round(end_a_v)),
                "cable_int": int(round(cab_v)),
                "end_b_int": int(round(end_b_v)),
                "theo_int": int(round(theo_v)),
                "neg_txt": (
                    f"{float(r['neg_mbs']):.0f}"
                    if r.get("neg_mbs") is not None
                    else "-"
                ),
                "actual_txt": (
                    f"{float(r['actual_mbs']):.0f}"
                    if r.get("actual_mbs") is not None
                    else "-"
                ),
                "negotiated": str(r.get("negotiated") or "-"),
                "method": str(r.get("method") or "-"),
                "status": str(r.get("status") or "-"),
            }
        )
    if details:
        cols = [
            log.ProgressColumn("conduit", label="CONDUIT / ASSET", width=18, align="left"),
            log.ProgressColumn("end_a_desc", label="ENDPOINT A", width=14, align="left"),
            log.ProgressColumn("cable_desc", label="CABLE / BUS", width=14, align="left"),
            log.ProgressColumn("end_b_desc", label="ENDPOINT B", width=15, align="left"),
            log.ProgressColumn("end_a_int", label="END-A", width=5, align="right", fmt="d"),
            log.ProgressColumn("cable_int", label="CABLE", width=5, align="right", fmt="d"),
            log.ProgressColumn("end_b_int", label="END-B", width=5, align="right", fmt="d"),
            log.ProgressColumn("theo_int", label="CHAIN", width=5, align="right", fmt="d"),
            log.ProgressColumn("neg_txt", label="NEG", width=6, align="right"),
            log.ProgressColumn("actual_txt", label="ACT", width=6, align="right"),
            log.ProgressColumn("negotiated", label="LINK MODE", width=10, align="left"),
            log.ProgressColumn("method", label="PROBE", width=6, align="left"),
            log.ProgressColumn("status", label="STATUS / LIMITER", width=16, align="left"),
        ]
        tbl = log.TextTable(
            cols,
            title="Meta(Agent) Farm 3-Segment Conduit & Cable Audit (--details)",
            sep="  ",
            max_width=160,
            groups=[
                ("THEO MB/s", "end_a_int", "theo_int"),
                ("LIVE MB/s", "neg_txt", "actual_txt"),
            ],
        )
        return tbl.render(formatted)

    cols = [
        log.ProgressColumn("conduit", label="CONDUIT / ASSET", width=18, align="left"),
        log.ProgressColumn("path", label="HOST / PATH", width=12, align="left"),
        log.ProgressColumn("theo_int", label="THEO", width=5, align="right", fmt="d"),
        log.ProgressColumn("actual_txt", label="ACT", width=5, align="right"),
        log.ProgressColumn("negotiated", label="NEGOTIATED", width=10, align="left"),
        log.ProgressColumn("method", label="PROBE", width=6, align="left"),
        log.ProgressColumn("status", label="STATUS", width=12, align="left"),
    ]
    tbl = log.TextTable(
        cols,
        title="Meta(Agent) Farm Conduit & Cable Audit",
        sep="  ",
        max_width=80,
        groups=[("MB/s", "theo_int", "actual_txt")],
    )
    return tbl.render(formatted)


def buildParser() -> argparse.ArgumentParser:
    """Build zero-CWD CLI parser for farm cable, switch, WAN, and SSD audits."""
    parser = argparse.ArgumentParser(
        description="Compare theoretical, negotiated, and actual MB/s across farm conduits."
    )
    parser.add_argument("--sample-mb", type=int, default=None)
    parser.add_argument("--wan-mbps", type=int, default=1000)
    parser.add_argument(
        "--details",
        action="store_true",
        help="Show 160-col 3-segment (END-A/CABLE/END-B) ratings and multi-queue benchmarks.",
    )
    parser.add_argument("--no-progress", action="store_true")
    parser.add_argument("--skip-disk", action="store_true")
    parser.add_argument("--skip-net", action="store_true")
    parser.add_argument("--skip-wan", action="store_true")
    parser.add_argument("--local-only", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--json-local", action="store_true")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Execute local or cluster-wide conduit audit and print TextTable or JSON."""
    args = buildParser().parse_args(argv)
    sample_mb = (
        args.sample_mb
        if args.sample_mb is not None
        else (1024 if args.details else 256)
    )
    if args.json_local:
        nics, gw = probeLocalNics()
        payload = {
            "nics": nics,
            "gateway": gw,
            "hubs": probeLocalUsbHubs(),
            "storage": probeLocalStorage(
                sample_mb, skip_bench=args.skip_disk, details=args.details
            ),
        }
        print(json.dumps(payload), flush=True)
        return 0
    pstream = None if args.no_progress else (sys.stderr if args.json else sys.stdout)
    t_all = time.monotonic()
    agent_root = core.HostPaths.inferAgentRoot(__file__)
    rows = collectClusterRows(
        agent_root,
        sample_mb=sample_mb,
        skip_disk=args.skip_disk,
        skip_net=args.skip_net,
        skip_wan=args.skip_wan,
        local_only=args.local_only,
        wan_mbps=args.wan_mbps,
        details=args.details,
        pstream=pstream,
    )
    emitProgress(pstream, "audit complete", time.monotonic() - t_all)
    if args.json:
        print(json.dumps(rows, indent=2), flush=True)
    else:
        if pstream is sys.stdout:
            print("", flush=True)
        print(renderConduitTable(rows, details=args.details), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
