#!/usr/bin/env python3
"""Zero-CWD cable, switch, router, WAN, USB hub, and SSD speed auditor."""

import argparse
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
) -> str:
    """Classify conduit health across PHY/USB negotiation, MTU, and efficiency."""
    neg_mbs = (neg_mbps / 8.0) if (neg_mbps and neg_mbps > 0) else None
    if neg_mbs is not None and theo_mbs > 0 and neg_mbs < theo_mbs * 0.85:
        if neg_mbps == 480:
            return "USB2-CABLE!"
        if neg_mbps == 5000 and theo_mbs >= 1000:
            return "5G-HUB-CAP"
        if neg_mbps == 10000 and theo_mbs >= 1800:
            return "10G-HOSTCAP"
        return "DOWNGRADE"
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


def inspectUsbAncestry(sys_block_dir: Path) -> Tuple[Optional[int], bool]:
    """Return negotiated USB Mb/s and True when attached via an external hub."""
    dev_link = sys_block_dir / "device"
    if not dev_link.exists():
        return None, False
    chain = (dev_link.resolve(), *dev_link.resolve().parents)
    usb_spd: Optional[int] = None
    leaf_usb: Optional[Path] = None
    via_hub = False
    for cand in chain:
        if usb_spd is None and (cand / "speed").is_file():
            try:
                val = int(float((cand / "speed").read_text("utf-8").strip()))
                if val > 0:
                    usb_spd, leaf_usb = val, cand
            except (OSError, ValueError):
                pass
        elif (
            leaf_usb is not None
            and not cand.name.startswith("usb")
            and (cand / "bDeviceClass").is_file()
        ):
            try:
                if (cand / "bDeviceClass").read_text("utf-8").strip() == "09":
                    via_hub = True
            except OSError:
                pass
    return usb_spd, via_hub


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
        cls_f = entry / "bDeviceClass"
        spd_f = entry / "speed"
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


def measureBlockReadMbs(dev_path: str, sample_mb: int) -> Optional[float]:
    """Measure read-only uncached sequential MB/s via sudo dd iflag=direct."""
    if sample_mb <= 0 or not dev_path.startswith("/dev/"):
        return None
    blocks = max(1, sample_mb // 16)
    cmd = [
        "sudo",
        "-n",
        "dd",
        f"if={dev_path}",
        "of=/dev/null",
        "bs=16M",
        f"count={blocks}",
        "iflag=direct",
        "status=none",
    ]
    t0 = time.monotonic()
    res = subprocess.run(cmd, capture_output=True, check=False)
    dt = time.monotonic() - t0
    if res.returncode != 0 or dt <= 0.005:
        return None
    return ((blocks * 16 * 1024 * 1024) / 1_000_000.0) / dt


def probeLocalNics() -> Tuple[List[Dict[str, Any]], Optional[Dict[str, str]]]:
    """Inspect IPv4-addressed Linux NICs and default router gateway route."""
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
            {"iface": name, "speed_mbps": vals["speed"], "mtu": vals["mtu"], "ips": ips}
        )
    return nics, gw_info


def probeLocalStorage(
    sample_mb: int, skip_bench: bool = False
) -> List[Dict[str, Any]]:
    """Inspect local NVMe/LVM and USB mounts, hub ancestry, and direct MB/s."""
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
                usb_spd, via_hub = inspectUsbAncestry(
                    Path("/sys/class/block") / cur_root
                )
                drives.append(
                    {
                        "dev": dev_p,
                        "uuid": uuid.upper(),
                        "mountpoint": mp,
                        "usb_mbps": usb_spd,
                        "via_hub": via_hub,
                        "actual_mbs": (
                            None if skip_bench else measureBlockReadMbs(dev_p, sample_mb)
                        ),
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


def measureWanDownMbs(sample_mb: int = 32) -> Optional[float]:
    """Measure Router-to-Internet downlink MB/s via bounded HTTPS CDN stream."""
    target_bytes = max(8, min(sample_mb, 64)) * 1_000_000
    req = urllib.request.Request(
        f"https://speed.cloudflare.com/__down?bytes={target_bytes}",
        headers={"User-Agent": "metaclaw-conduit-auditor/1.0"},
    )
    t0 = time.monotonic()
    total = 0
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            while time.monotonic() - t0 < 4.0:
                buf = resp.read(1024 * 1024)
                if not buf:
                    break
                total += len(buf)
    except OSError:
        pass
    dt = time.monotonic() - t0
    return ((total / 1_000_000.0) / dt) if (total >= 1_000_000 and dt > 0.05) else None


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
) -> Tuple[Optional[float], str]:
    """Benchmark peer link via ib_write_bw RDMA, iperf3, or Python TCP sockets."""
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
            _sshCmd(
                dst_ssh_ip,
                user,
                key,
                "nohup ib_write_bw -D 2 -q 4 >/dev/null 2>&1 </dev/null &",
            )
            time.sleep(0.4)
            ib_out = run_src(f"ib_write_bw {shlex.quote(dst_bind_ip)} -D 2 -q 4")
            for ln in reversed(ib_out.stdout.splitlines()):
                cols = ln.split()
                if len(cols) >= 4 and cols[0].isdigit():
                    return float(cols[3]) * 1.048576, "rdma"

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
        f"s.bind(({dst_bind_ip!r},5209)); s.listen(1); s.settimeout(8); "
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
    agent_root: Path, sample_mb: int, skip_disk: bool, local_only: bool
) -> Tuple[Dict[str, Dict[str, Any]], str, Optional[str]]:
    """Collect local and remote JSON hardware probes across profile.json nodes."""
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
        if host == local_host or local_only:
            nics, gw = probeLocalNics()
            probes[host] = {
                "nics": nics,
                "gateway": gw,
                "hubs": probeLocalUsbHubs(),
                "storage": probeLocalStorage(sample_mb, skip_bench=skip_disk),
                "ip": ip,
                "user": user,
            }
        elif ip:
            rcmd = (
                "cd ~/workspace/src/projects/agent && "
                f"python3 ./bin/audit_conduits.py --json-local --sample-mb {int(sample_mb)}"
                + (" --skip-disk" if skip_disk else "")
            )
            out = _sshCmd(ip, user, ssh_key, rcmd)
            if out.returncode == 0 and out.stdout.strip():
                loaded = json.loads(out.stdout)
                loaded.update({"ip": ip, "user": user})
                probes[host] = loaded
    return probes, local_host, ssh_key


def collectClusterRows(
    agent_root: Path,
    sample_mb: int,
    skip_disk: bool,
    skip_net: bool,
    skip_wan: bool,
    local_only: bool,
    wan_mbps: int = 1000,
) -> List[Dict[str, Any]]:
    """Assemble DAC, 10G/2.5G switch, router, WAN, USB hub, and SSD rows."""
    raw_hw = hardware.HardwareRegistry(agent_root=agent_root).loadRaw()
    uuid_ssd = {
        str(m.get("uuid") or "").upper(): (uid, rec)
        for uid, rec in raw_hw.items()
        if str(rec.get("type") or "") == "ssd"
        for m in (rec.get("mounts") or [])
        if isinstance(m, Mapping) and m.get("uuid")
    }
    probes, local_host, ssh_key = _fetchClusterProbes(
        agent_root, sample_mb, skip_disk, local_only
    )
    local_nics = (probes.get(local_host) or {}).get("nics") or []
    local_lan_spd = next(
        (n.get("speed_mbps") for n in local_nics if not any(a.startswith("10.99.") for a in n.get("ips", []))),
        2500,
    )
    local_lan_theo = (local_lan_spd / 8.0) if local_lan_spd else 312.5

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
            act, tag = (None, "-")
            eff_theo = port_theo
            if not skip_net and host != local_host and pdata.get("ip"):
                eff_theo = min(local_lan_theo, port_theo)
                act, tag = measurePeerNetworkMbs(None, pdata["ip"], pdata["ip"], pdata["user"], ssh_key)
            rows.append(
                {
                    "conduit": f"lan_{host}({nic['iface'][:6]})",
                    "path": f"ctrl->{host[:6]}" if act else f"{host[:7]}->sw",
                    "theo_mbs": eff_theo,
                    "negotiated": formatNegotiated(spd, "net"),
                    "actual_mbs": act,
                    "method": tag,
                    "status": classifyConduit(act, eff_theo, spd if host == local_host else None, mtu),
                }
            )
        for hub in pdata.get("hubs") or []:
            h_spd = hub.get("speed_mbps") or 0
            rows.append(
                {
                    "conduit": f"usb_hub (p{hub['port']})",
                    "path": f"{host[:7]}/usb",
                    "theo_mbs": 1250.0,
                    "negotiated": formatNegotiated(h_spd, "usb"),
                    "actual_mbs": None,
                    "method": "sysfs",
                    "status": "USB2-CABLE!" if h_spd <= 480 else ("USB3-5G" if h_spd == 5000 else "USB3-10G"),
                }
            )
        for drv in pdata.get("storage") or []:
            uuid, usb_spd, act = drv.get("uuid") or "", drv.get("usb_mbps"), drv.get("actual_mbs")
            topo = f"{host[:7]}/{'hub' if drv.get('via_hub') else 'dir'}"
            if uuid in uuid_ssd:
                s_uid, s_rec = uuid_ssd[uuid]
                theo, neg, lbl = resolveTheoreticalMbs("ssd", s_rec), formatNegotiated(usb_spd, "usb"), s_uid
            elif drv.get("mountpoint") == "/":
                theo, neg, lbl, topo = resolveTheoreticalMbs("ssd", node_hw) or 7000.0, "PCIe4 NVMe", f"nvme_{host}", host
            else:
                continue
            rows.append(
                {
                    "conduit": lbl,
                    "path": topo,
                    "theo_mbs": theo,
                    "negotiated": neg,
                    "actual_mbs": act,
                    "method": "dd" if act is not None else "-",
                    "status": classifyConduit(act, theo, usb_spd),
                }
            )

    gw = (probes.get(local_host) or {}).get("gateway")
    if gw and gw.get("gw_ip"):
        rtt = None if skip_net else measureGatewayRttMs(gw["gw_ip"])
        rows.insert(
            0,
            {
                "conduit": "lan_gateway",
                "path": "sw->router",
                "theo_mbs": local_lan_theo,
                "negotiated": formatNegotiated(local_lan_spd, "net"),
                "actual_mbs": None,
                "method": "ping" if rtt is not None else "-",
                "status": f"OK ({rtt:.1f}ms)" if rtt is not None else "LINK-ONLY",
            },
        )
        if not skip_net and not skip_wan:
            wan_act = measureWanDownMbs(min(sample_mb, 32))
            wan_theo = max(12.5, float(wan_mbps) / 8.0)
            rows.insert(
                1,
                {
                    "conduit": "wan_internet",
                    "path": "router->wan",
                    "theo_mbs": wan_theo,
                    "negotiated": "DOCSIS/WAN",
                    "actual_mbs": wan_act,
                    "method": "https" if wan_act is not None else "-",
                    "status": classifyConduit(wan_act, wan_theo) if wan_act else "WAN-SKIP",
                },
            )

    if len(ten_g_peers) >= 2:
        (h0, _ip0, _n0), (h1, ip1, _n1) = ten_g_peers[:2]
        src_ssh = None if h0 == local_host else probes[h0].get("ip")
        act, tag = (
            (None, "-")
            if skip_net
            else measurePeerNetworkMbs(src_ssh, ip1, probes[h1]["ip"], probes[h1]["user"], ssh_key)
        )
        rows.insert(
            0,
            {
                "conduit": "lan_10g_switch",
                "path": f"{h0[:5]}->{h1[:5]}",
                "theo_mbs": 1250.0,
                "negotiated": "10GbE",
                "actual_mbs": act,
                "method": tag,
                "status": classifyConduit(act, 1250.0, 10000),
            },
        )

    if len(dac_peers) >= 2:
        (h0, _ip0, nic0), (h1, ip1, _n1) = sorted(dac_peers, key=lambda x: x[1])[:2]
        spd, mtu = nic0.get("speed_mbps") or 200000, nic0.get("mtu") or 1500
        src_ssh = None if h0 == local_host else probes[h0].get("ip")
        act, tag = (
            (None, "-")
            if skip_net
            else measurePeerNetworkMbs(src_ssh, ip1, probes[h1]["ip"], probes[h1]["user"], ssh_key, streams=8)
        )
        rows.insert(
            0,
            {
                "conduit": "cable_dac (QSFP56)",
                "path": f"{h0[:5]}->{h1[:5]}",
                "theo_mbs": 25000.0,
                "negotiated": formatNegotiated(spd, "dac", mtu),
                "actual_mbs": act,
                "method": tag,
                "status": classifyConduit(act, 25000.0, spd, mtu),
            },
        )
    return rows


def renderConduitTable(rows: Sequence[Mapping[str, Any]]) -> str:
    """Render 80-column TextTable with a spanning MB/s header over THEO & ACT."""
    cols = [
        log.ProgressColumn("conduit", label="CONDUIT / ASSET", width=18, align="left"),
        log.ProgressColumn("path", label="HOST / PATH", width=12, align="left"),
        log.ProgressColumn("theo_int", label="THEO", width=5, align="right", fmt="d"),
        log.ProgressColumn("actual_txt", label="ACT", width=5, align="right"),
        log.ProgressColumn("negotiated", label="NEGOTIATED", width=10, align="left"),
        log.ProgressColumn("method", label="PROBE", width=6, align="left"),
        log.ProgressColumn("status", label="STATUS", width=12, align="left"),
    ]
    formatted = [
        {
            "conduit": str(r.get("conduit") or "-"),
            "path": str(r.get("path") or "-"),
            "theo_int": int(round(float(r.get("theo_mbs") or 0))),
            "actual_txt": (
                f"{float(r['actual_mbs']):.0f}"
                if r.get("actual_mbs") is not None
                else "-"
            ),
            "negotiated": str(r.get("negotiated") or "-"),
            "method": str(r.get("method") or "-"),
            "status": str(r.get("status") or "-"),
        }
        for r in rows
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
    parser.add_argument("--sample-mb", type=int, default=256)
    parser.add_argument("--wan-mbps", type=int, default=1000)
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
    if args.json_local:
        nics, gw = probeLocalNics()
        payload = {
            "nics": nics,
            "gateway": gw,
            "hubs": probeLocalUsbHubs(),
            "storage": probeLocalStorage(args.sample_mb, skip_bench=args.skip_disk),
        }
        print(json.dumps(payload), flush=True)
        return 0
    agent_root = core.HostPaths.inferAgentRoot(__file__)
    rows = collectClusterRows(
        agent_root,
        sample_mb=args.sample_mb,
        skip_disk=args.skip_disk,
        skip_net=args.skip_net,
        skip_wan=args.skip_wan,
        local_only=args.local_only,
        wan_mbps=args.wan_mbps,
    )
    if args.json:
        print(json.dumps(rows, indent=2), flush=True)
    else:
        print(renderConduitTable(rows), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
