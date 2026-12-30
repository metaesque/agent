#!/usr/bin/env python3
"""Zero-CWD cable, NIC, DAC, NVMe, and USB SSD transfer speed auditor."""

import argparse
import getpass
import json
import os
from pathlib import Path
import shlex
import socket
import subprocess
import sys
import time
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

_SCRIPT_DIR = Path(__file__).resolve().parent
_AGENT_ROOT = _SCRIPT_DIR.parent
for _py_dir in (
    _AGENT_ROOT / "lib" / "python",
    _AGENT_ROOT.parent / "core" / "lib" / "python",
):
    if _py_dir.is_dir() and str(_py_dir) not in sys.path:
        sys.path.insert(0, str(_py_dir))

from mxy.agent import core, hardware  # HardwareRegistry, HostPaths  # noqa: E402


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


def findUsbSpeedMbps(sys_block_dir: Path) -> Optional[int]:
    """Walk Linux sysfs block device ancestors to read negotiated USB Mb/s."""
    dev_link = sys_block_dir / "device"
    if not dev_link.exists():
        return None
    cur = dev_link.resolve()
    for cand in (cur, *cur.parents):
        spd_file = cand / "speed"
        if spd_file.is_file():
            try:
                raw = spd_file.read_text(encoding="utf-8").strip()
                val = int(float(raw))
                if val > 0:
                    return val
            except (OSError, ValueError):
                continue
    return None


def measureBlockReadMbs(dev_path: str, sample_mb: int) -> Optional[float]:
    """Measure read-only uncached sequential MB/s via sudo dd iflag=direct."""
    if sample_mb <= 0 or not dev_path.startswith("/dev/"):
        return None
    blocks = max(1, sample_mb // 16)
    bytes_read = blocks * 16 * 1024 * 1024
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
    return (bytes_read / 1_000_000.0) / dt


def probeLocalNics() -> List[Dict[str, Any]]:
    """Inspect active Linux network interfaces, speeds, MTUs, and IPv4s."""
    skip = ("lo", "docker", "br-", "veth")
    ip_map: Dict[str, List[str]] = {}
    ip_res = subprocess.run(
        ["ip", "-o", "-4", "addr", "show"],
        capture_output=True,
        text=True,
        check=False,
    )
    if ip_res.returncode == 0:
        for line in ip_res.stdout.splitlines():
            parts = line.split()
            if len(parts) >= 4:
                ip_map.setdefault(parts[1], []).append(parts[3].split("/")[0])

    nics: List[Dict[str, Any]] = []
    net_root = Path("/sys/class/net")
    if not net_root.is_dir():
        return nics
    for entry in sorted(net_root.iterdir()):
        name = entry.name
        if name == "lo" or name.startswith(skip):
            continue
        ips = ip_map.get(name, [])
        try:
            state = (entry / "operstate").read_text(encoding="utf-8").strip()
        except OSError:
            state = "unknown"
        if state != "up" and not ips:
            continue
        speed: Optional[int] = None
        mtu: Optional[int] = None
        for attr in ("speed", "mtu"):
            try:
                val = int((entry / attr).read_text(encoding="utf-8").strip())
                if val > 0:
                    if attr == "speed":
                        speed = val
                    else:
                        mtu = val
            except (OSError, ValueError):
                pass
        nics.append({"iface": name, "speed_mbps": speed, "mtu": mtu, "ips": ips})
    return nics


def probeLocalStorage(
    sample_mb: int, skip_bench: bool = False
) -> List[Dict[str, Any]]:
    """Inspect local NVMe and USB block mounts, negotiated USB rates, and MB/s."""
    res = subprocess.run(
        ["lsblk", "-J", "-o", "NAME,UUID,MOUNTPOINT,TRAN,PKNAME"],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0 or not res.stdout.strip():
        return []
    data = json.loads(res.stdout)
    drives: List[Dict[str, Any]] = []

    def walk(items: Sequence[Any], parent_name: str = "", parent_tran: str = "") -> None:
        for blk in items:
            if not isinstance(blk, Mapping):
                continue
            bname = str(blk.get("name") or "")
            tran = str(blk.get("tran") or parent_tran or "").lower()
            root_disk = parent_name or bname
            mp = str(blk.get("mountpoint") or "")
            uuid = str(blk.get("uuid") or "")
            if mp == "/" or mp.startswith("/mnt/cluster/ext/") or (uuid and tran == "usb"):
                dev_path = f"/dev/{bname}"
                usb_spd = findUsbSpeedMbps(Path("/sys/class/block") / root_disk)
                mbs = None if skip_bench else measureBlockReadMbs(dev_path, sample_mb)
                drives.append(
                    {
                        "dev": dev_path,
                        "disk": root_disk,
                        "uuid": uuid.upper(),
                        "mountpoint": mp,
                        "tran": "usb" if usb_spd else (tran or "nvme"),
                        "usb_mbps": usb_spd,
                        "actual_mbs": mbs,
                    }
                )
            children = blk.get("children")
            if isinstance(children, list):
                walk(children, root_disk, tran)

    walk(data.get("blockdevices") or [])
    return drives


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
        has_ib = (
            _sshCmd(dst_ssh_ip, user, key, "command -v ib_write_bw").returncode == 0
            and run_src("command -v ib_write_bw").returncode == 0
        )
        if has_ib:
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
                    try:
                        return float(cols[3]) * 1.048576, "rdma"
                    except ValueError:
                        pass

    has_iperf = (
        _sshCmd(dst_ssh_ip, user, key, "command -v iperf3").returncode == 0
        and run_src("command -v iperf3").returncode == 0
    )
    if has_iperf:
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
            parsed = json.loads(ip_out.stdout)
            bps = float(parsed["end"]["sum_received"]["bits_per_second"])
            return bps / 8_000_000.0, f"iperf{streams}"
        except (KeyError, ValueError, TypeError):
            pass

    sink_py = (
        "import socket; s=socket.socket(); s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1); "
        f"s.bind(({dst_bind_ip!r},5209)); s.listen(1); s.settimeout(8); "
        "c,_=s.accept();\nwhile c.recv(1048576): pass\nc.close(); s.close()"
    )
    _sshCmd(
        dst_ssh_ip,
        user,
        key,
        f"nohup python3 -c {shlex.quote(sink_py)} >/dev/null 2>&1 </dev/null &",
    )
    time.sleep(0.35)
    send_py = (
        "import socket,time; c=socket.create_connection(("
        f"{dst_bind_ip!r},5209),timeout=5); b=b'x'*4194304; t0=time.monotonic(); n=0\n"
        f"while time.monotonic()-t0<{duration}: c.sendall(b); n+=len(b)\n"
        "c.close(); dt=time.monotonic()-t0; print(f'{(n/1e6)/dt:.1f}')"
    )
    py_out = run_src(f"python3 -c {shlex.quote(send_py)}")
    try:
        return float(py_out.stdout.strip().splitlines()[-1]), "py-tcp"
    except (IndexError, ValueError):
        return None, "err"


def collectClusterRows(
    agent_root: Path,
    sample_mb: int,
    skip_disk: bool,
    skip_net: bool,
    local_only: bool,
) -> List[Dict[str, Any]]:
    """Gather theoretical, negotiated, and measured conduit rows across hosts."""
    reg = hardware.HardwareRegistry(agent_root=agent_root)
    raw_hw = reg.loadRaw()
    uuid_to_ssd = {
        str(m.get("uuid") or "").upper(): (uid, rec)
        for uid, rec in raw_hw.items()
        if str(rec.get("type") or "") == "ssd"
        for m in (rec.get("mounts") or [])
        if isinstance(m, Mapping) and m.get("uuid")
    }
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
            probes[host] = {
                "nics": probeLocalNics(),
                "storage": probeLocalStorage(sample_mb, skip_bench=skip_disk),
                "ip": ip,
                "user": user,
            }
        elif ip:
            r_cmd = (
                "cd ~/workspace/src/projects/agent && "
                f"python3 ./bin/audit_conduits.py --json-local --sample-mb {int(sample_mb)}"
                + (" --skip-disk" if skip_disk else "")
            )
            out = _sshCmd(ip, user, ssh_key, r_cmd)
            if out.returncode == 0 and out.stdout.strip():
                loaded = json.loads(out.stdout)
                loaded.update({"ip": ip, "user": user})
                probes[host] = loaded

    rows: List[Dict[str, Any]] = []
    dac_peers: List[Tuple[str, str, Dict[str, Any]]] = []
    for host, pdata in probes.items():
        node_hw = raw_hw.get(host) or {}
        for nic in pdata.get("nics") or []:
            ips = nic.get("ips") or []
            spd = nic.get("speed_mbps")
            mtu = nic.get("mtu")
            if any(a.startswith("10.99.") for a in ips):
                dac_ip = next(a for a in ips if a.startswith("10.99."))
                dac_peers.append((host, dac_ip, nic))
                continue
            if nic["iface"].startswith("tailscale"):
                continue
            ports = [
                p for p in (node_hw.get("ports") or []) if p.get("type") == "RJ45"
            ]
            theo = (
                float(ports[0]["speed_gbps"]) * 125.0
                if ports
                else ((spd / 8.0) if spd else 312.5)
            )
            act, tag = (None, "")
            if not skip_net and host != local_host and pdata.get("ip"):
                act, tag = measurePeerNetworkMbs(
                    None, pdata["ip"], pdata["ip"], pdata["user"], ssh_key
                )
            neg_str = f"{spd // 1000}GbE" if (spd and spd >= 1000) else f"{spd or '?'}M"
            rows.append(
                {
                    "conduit": f"lan_{host} ({nic['iface'][:7]})",
                    "path": f"ctrl->{host[:6]}" if act else host[:12],
                    "theo_mbs": theo,
                    "negotiated": neg_str,
                    "actual_mbs": act,
                    "method": tag,
                    "status": classifyConduit(act, theo, spd, mtu),
                }
            )

        for drv in pdata.get("storage") or []:
            uuid = drv.get("uuid") or ""
            usb_spd = drv.get("usb_mbps")
            act = drv.get("actual_mbs")
            if uuid in uuid_to_ssd:
                s_uid, s_rec = uuid_to_ssd[uuid]
                theo = resolveTheoreticalMbs("ssd", s_rec)
                neg = f"USB {usb_spd}M" if usb_spd else "USB"
                label = s_uid[:20]
            elif drv.get("mountpoint") == "/":
                theo = resolveTheoreticalMbs("ssd", node_hw) or 7000.0
                neg = "PCIe4 NVMe"
                label = f"nvme_{host}"[:20]
            else:
                continue
            rows.append(
                {
                    "conduit": label,
                    "path": host[:12],
                    "theo_mbs": theo,
                    "negotiated": neg,
                    "actual_mbs": act,
                    "method": "dd" if act is not None else "",
                    "status": classifyConduit(act, theo, usb_spd),
                }
            )

    if len(dac_peers) >= 2:
        (h0, ip0, nic0), (h1, ip1, _nic1) = sorted(dac_peers, key=lambda x: x[1])[:2]
        spd = nic0.get("speed_mbps") or 200000
        mtu = nic0.get("mtu") or 1500
        act, tag = (None, "")
        if not skip_net:
            src_ssh = None if h0 == local_host else probes[h0].get("ip")
            act, tag = measurePeerNetworkMbs(
                src_ssh, ip1, probes[h1]["ip"], probes[h1]["user"], ssh_key, streams=8
            )
        rows.insert(
            0,
            {
                "conduit": "cable_dac (QSFP56)",
                "path": f"{h0[:5]}->{h1[:5]}",
                "theo_mbs": 25000.0,
                "negotiated": f"{spd // 1000}G/m{mtu}",
                "actual_mbs": act,
                "method": tag,
                "status": classifyConduit(act, 25000.0, spd, mtu),
            },
        )
    return rows


def renderConduitTable(rows: Sequence[Mapping[str, Any]]) -> str:
    """Format an 80-column TERM=dumb-safe ASCII comparison table (MB/s = 1e6 B/s)."""
    hdr = (
        f"{'CONDUIT / ASSET':<20} {'HOST/PATH':<11} {'THEO MB/s':>9} "
        f"{'NEGOTIATED':<11} {'ACTUAL MB/s':>12} {'STATUS':<12}"
    )
    sep = "-" * 80
    lines = [hdr, sep]
    for row in rows:
        act = row.get("actual_mbs")
        m_tag = str(row.get("method") or "")
        act_str = f"{act:6.0f} {m_tag:<5}".rstrip() if act is not None else "n/a"
        lines.append(
            f"{str(row['conduit'])[:20]:<20} "
            f"{str(row['path'])[:11]:<11} "
            f"{float(row['theo_mbs']):>9.0f} "
            f"{str(row['negotiated'])[:11]:<11} "
            f"{act_str:>12} "
            f"{str(row['status'])[:12]:<12}"
        )
    return "\n".join(lines)


def buildParser() -> argparse.ArgumentParser:
    """Build zero-CWD CLI parser for farm cable and SSD transfer speed audits."""
    parser = argparse.ArgumentParser(
        description="Compare theoretical, negotiated, and actual MB/s across farm conduits."
    )
    parser.add_argument("--sample-mb", type=int, default=256)
    parser.add_argument("--skip-disk", action="store_true")
    parser.add_argument("--skip-net", action="store_true")
    parser.add_argument("--local-only", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--json-local", action="store_true")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Execute local or cluster-wide conduit audit and print table or JSON."""
    args = buildParser().parse_args(argv)
    if args.json_local:
        payload = {
            "nics": probeLocalNics(),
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
        local_only=args.local_only,
    )
    if args.json:
        print(json.dumps(rows, indent=2), flush=True)
    else:
        print(renderConduitTable(rows), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
