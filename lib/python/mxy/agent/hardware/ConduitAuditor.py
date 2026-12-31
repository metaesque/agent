"""Zero-CWD 3-segment farm conduit classifier, cluster orchestrator, and renderer."""

import getpass
import json
import os
from pathlib import Path
import socket
import time
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from mxy.agent import core  # HostPaths
from mxy.core import log  # ProgressColumn, TextTable

from .ConduitProber import ConduitProber
from .HardwareRegistry import HardwareRegistry


class ConduitAuditor:
    """Assembles 3-segment conduit telemetry rows and renders TextTable audits."""

    def __init__(
        self,
        agent_root: Optional[str | Path] = None,
        environ: Optional[Mapping[str, str]] = None,
        prober: Optional[ConduitProber] = None,
        registry: Optional[HardwareRegistry] = None,
        hostname: Optional[str] = None,
        home_dir: Optional[str | Path] = None,
    ) -> None:
        """Bind agent root, prober, hardware registry, and host identity seams."""
        self.environ: Mapping[str, str] = (
            environ if environ is not None else os.environ
        )
        self.agent_root: Path = (
            Path(agent_root).expanduser().resolve()
            if agent_root is not None
            else core.HostPaths.inferAgentRoot(environ=self.environ)
        )
        self.prober: ConduitProber = prober or ConduitProber()
        self.registry: HardwareRegistry = registry or HardwareRegistry(
            agent_root=self.agent_root, environ=self.environ
        )
        self.hostname: str = hostname or socket.gethostname()
        self.home_dir: Path = (
            Path(home_dir).expanduser().resolve()
            if home_dir is not None
            else Path.home()
        )

    @staticmethod
    def emitProgress(stream: Optional[Any], label: str, elapsed_s: float) -> None:
        """Write one TERM=dumb-safe progress line with elapsed seconds."""
        if stream is not None:
            stream.write(f"  [conduits] {label} ({elapsed_s:.2f}s)\n")
            stream.flush()

    @staticmethod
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

    @staticmethod
    def formatUsbTier(speed_mbps: Optional[int]) -> str:
        """Format a USB bus/device Mb/s capability as a compact tier tag."""
        if not speed_mbps:
            return "USB"
        if speed_mbps >= 1000:
            return f"USB{speed_mbps // 1000}G"
        return f"USB{speed_mbps}M"

    @staticmethod
    def resolveTheoreticalMbs(kind: str, spec: Mapping[str, Any]) -> float:
        """Compute theoretical decimal MB/s (1e6 B/s) from hardware specs."""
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

    @staticmethod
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

    @staticmethod
    def makeRow(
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

    def _fetchClusterProbes(
        self,
        sample_mb: int,
        skip_disk: bool,
        local_only: bool,
        details: bool = False,
        pstream: Optional[Any] = None,
    ) -> Tuple[Dict[str, Dict[str, Any]], Optional[str]]:
        """Collect local and remote JSON hardware probes via accept-new SSH."""
        prof_path = core.HostPaths.resolveProfilePath(
            self.agent_root, environ=self.environ
        )
        nodes = (
            (json.loads(prof_path.read_text(encoding="utf-8")).get("nodes") or [])
            if prof_path.is_file() and not local_only
            else [{"hostname": self.hostname, "hardware": {}}]
        )
        def_user = self.environ.get("USER") or getpass.getuser()
        key_p = self.home_dir / ".ssh" / "id_ed25519_metaesque"
        ssh_key = str(key_p) if key_p.is_file() else None
        probes: Dict[str, Dict[str, Any]] = {}
        for node in nodes:
            host = str(node.get("hostname") or "")
            ip = str((node.get("hardware") or {}).get("ip_address") or "")
            user = str(node.get("ssh_user") or def_user)
            t0 = time.monotonic()
            if host == self.hostname or local_only:
                loaded = self.prober.probeLocalPayload(
                    sample_mb, skip_disk=skip_disk, details=details
                )
                loaded.update({"ip": ip, "user": user})
                probes[host] = loaded
            elif ip:
                rcmd = (
                    "cd ~/workspace/src/projects/agent && "
                    f"python3 ./bin/audit_conduits.py --json-local --sample-mb {int(sample_mb)}"
                    + (" --skip-disk" if skip_disk else "")
                    + (" --details" if details else "")
                )
                out = self.prober.sshCmd(ip, user, ssh_key, rcmd)
                if out.returncode == 0 and (out.stdout or "").strip():
                    loaded = json.loads(out.stdout)
                    loaded.update({"ip": ip, "user": user})
                    probes[host] = loaded
            if host in probes:
                n_nic = len(probes[host].get("nics") or [])
                n_drv = len(probes[host].get("storage") or [])
                self.emitProgress(
                    pstream,
                    f"host scan {host}: {n_nic} NIC(s), {n_drv} drive(s)",
                    time.monotonic() - t0,
                )
        return probes, ssh_key

    def _appendUsbHubRows(
        self, rows: List[Dict[str, Any]], host: str, hubs: Sequence[Mapping[str, Any]]
    ) -> None:
        """Append discovered external USB hub rows for one host."""
        for hub in hubs:
            h_spd = hub.get("speed_mbps") or 0
            st = (
                "USB2-CABLE!"
                if h_spd <= 480
                else ("USB3-5G" if h_spd == 5000 else "USB3-10G")
            )
            rows.append(
                self.makeRow(
                    f"usb_hub (p{hub['port']})",
                    f"{host[:7]}/usb",
                    f"{host[:6]}:USB-10G",
                    1250.0,
                    "USB-C-lead",
                    1250.0,
                    "USB-Hub",
                    1250.0,
                    self.formatNegotiated(h_spd, "usb"),
                    (h_spd / 8.0) if h_spd else None,
                    None,
                    "sysfs",
                    st,
                )
            )

    def _appendStorageRows(
        self,
        rows: List[Dict[str, Any]],
        host: str,
        drives: Sequence[Mapping[str, Any]],
        node_hw: Mapping[str, Any],
        uuid_ssd: Mapping[str, Tuple[str, Mapping[str, Any]]],
    ) -> None:
        """Append 3-segment external SSD and internal NVMe rows for one host."""
        for drv in drives:
            uuid = str(drv.get("uuid") or "")
            usb_spd = drv.get("usb_mbps")
            act = drv.get("actual_mbs")
            prb = str(drv.get("probe") or ("dd" if act is not None else "-"))
            if uuid in uuid_ssd:
                s_uid, s_rec = uuid_ssd[uuid]
                dev_theo = self.resolveTheoreticalMbs("ssd", s_rec)
                h_mbps = drv.get("host_port_mbps") or (20000 if "spark" in host else 10000)
                end_a_mbs = h_mbps / 8.0
                if drv.get("via_hub"):
                    hub_m = drv.get("hub_mbps") or 5000
                    cab_mbs, cab_lbl = hub_m / 8.0, f"Hub-{self.formatUsbTier(hub_m)}"
                else:
                    cab_gbps = float(s_rec.get("cable_gbps") or 40.0)
                    cab_mbs, cab_lbl = cab_gbps * 125.0, f"USB4-{int(cab_gbps)}G"
                dev_tier = "USB20G" if dev_theo >= 1800 else "USB10G"
                chain = min(end_a_mbs, cab_mbs, dev_theo)
                rows.append(
                    self.makeRow(
                        s_uid,
                        f"{host[:7]}/{'hub' if drv.get('via_hub') else 'dir'}",
                        f"{host[:6]}:{self.formatUsbTier(h_mbps)}",
                        end_a_mbs,
                        cab_lbl,
                        cab_mbs,
                        f"{s_uid[:7]}:{dev_tier}",
                        dev_theo,
                        self.formatNegotiated(usb_spd, "usb"),
                        (usb_spd / 8.0) if usb_spd else None,
                        act,
                        prb,
                        self.classifyConduit(act, chain, usb_spd, None, end_a_mbs, dev_theo),
                    )
                )
            elif drv.get("mountpoint") == "/":
                theo = self.resolveTheoreticalMbs("ssd", node_hw) or 7000.0
                rows.append(
                    self.makeRow(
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
                        self.classifyConduit(act, theo),
                    )
                )

    def _prependGatewayWanRows(
        self,
        rows: List[Dict[str, Any]],
        gw: Optional[Mapping[str, Any]],
        local_lan_spd: int,
        local_lan_theo: float,
        sample_mb: int,
        wan_mbps: int,
        skip_net: bool,
        skip_wan: bool,
        details: bool,
        pstream: Optional[Any],
    ) -> None:
        """Prepend default gateway RTT and Router-to-WAN downlink rows."""
        if not gw or not gw.get("gw_ip"):
            return
        t0 = time.monotonic()
        rtt = None if skip_net else self.prober.measureGatewayRttMs(str(gw["gw_ip"]))
        if not skip_net:
            self.emitProgress(
                pstream, f"lan_gateway ({gw['gw_ip']}) -> {rtt or -1:.1f}ms",
                time.monotonic() - t0,
            )
        neg_lbl = self.formatNegotiated(local_lan_spd, "net")
        rows.insert(
            0,
            self.makeRow(
                "lan_gateway", "sw->router", f"sw:{neg_lbl}", local_lan_theo,
                "Cat6-Patch", 1250.0, f"router:{neg_lbl}", local_lan_theo,
                neg_lbl, local_lan_theo, None,
                "ping" if rtt is not None else "-",
                f"OK ({rtt:.1f}ms)" if rtt is not None else "LINK-ONLY",
            ),
        )
        if not skip_net and not skip_wan:
            t0 = time.monotonic()
            wan_act, wan_tag = self.prober.measureWanDownMbs(sample_mb, details=details)
            self.emitProgress(
                pstream, f"wan_internet -> {wan_act or 0:.0f} MB/s [{wan_tag}]",
                time.monotonic() - t0,
            )
            wan_theo = max(12.5, float(wan_mbps) / 8.0)
            rows.insert(
                1,
                self.makeRow(
                    "wan_internet", "router->wan", "router:WAN-2.5G", 312.5,
                    "Coax-DOCSIS3.1", wan_theo, "isp:CDN-Edge", wan_theo,
                    "DOCSIS/WAN", wan_theo, wan_act, wan_tag,
                    self.classifyConduit(wan_act, wan_theo) if wan_act else "WAN-SKIP",
                ),
            )

    def _prependFabricRows(
        self,
        rows: List[Dict[str, Any]],
        probes: Mapping[str, Dict[str, Any]],
        raw_hw: Mapping[str, Dict[str, Any]],
        dac_peers: Sequence[Tuple[str, str, Dict[str, Any]]],
        ten_g_peers: Sequence[Tuple[str, str, Dict[str, Any]]],
        ssh_key: Optional[str],
        net_dur: int,
        skip_net: bool,
        details: bool,
        pstream: Optional[Any],
    ) -> None:
        """Prepend 10GbE switch and 200GbE QSFP56 DAC peer rows."""
        if len(ten_g_peers) >= 2:
            (h0, _ip0, _n0), (h1, ip1, _n1) = ten_g_peers[:2]
            src_ssh = None if h0 == self.hostname else probes[h0].get("ip")
            t0 = time.monotonic()
            act, tag = (
                (None, "-")
                if skip_net
                else self.prober.measurePeerNetworkMbs(
                    src_ssh, ip1, probes[h1]["ip"], probes[h1]["user"], ssh_key,
                    streams=(8 if details else 4), duration=net_dur,
                )
            )
            if not skip_net:
                self.emitProgress(
                    pstream, f"lan_10g_switch ({h0}->{h1}) -> {act or 0:.0f} MB/s [{tag}]",
                    time.monotonic() - t0,
                )
            rows.insert(
                0,
                self.makeRow(
                    "lan_10g_switch", f"{h0[:5]}->{h1[:5]}",
                    f"{h0[:6]}:RJ45-10G", 1250.0, "Cat6a/10G-SW", 1250.0,
                    f"{h1[:6]}:RJ45-10G", 1250.0, "10GbE", 1250.0, act, tag,
                    self.classifyConduit(act, 1250.0, 10000),
                ),
            )
        if len(dac_peers) >= 2:
            (h0, _ip0, nic0), (h1, ip1, nic1) = sorted(dac_peers, key=lambda x: x[1])[:2]
            spd, mtu = nic0.get("speed_mbps") or 200000, nic0.get("mtu") or 1500
            dac_mbs = float((raw_hw.get("cable_dac") or {}).get("speed_gbps") or 200.0) * 125.0
            src_ssh = None if h0 == self.hostname else probes[h0].get("ip")
            t0 = time.monotonic()
            act, tag = (
                (None, "-")
                if skip_net
                else self.prober.measurePeerNetworkMbs(
                    src_ssh, ip1, probes[h1]["ip"], probes[h1]["user"], ssh_key,
                    streams=(16 if details else 8), duration=net_dur,
                    roce_src=nic0.get("roce"), roce_dst=nic1.get("roce"),
                )
            )
            if not skip_net:
                self.emitProgress(
                    pstream, f"cable_dac ({h0}->{h1}) -> {act or 0:.0f} MB/s [{tag}]",
                    time.monotonic() - t0,
                )
            rows.insert(
                0,
                self.makeRow(
                    "cable_dac (QSFP56)", f"{h0[:5]}->{h1[:5]}",
                    f"{h0[:6]}:CX7-200G", 25000.0, "QSFP56-DAC", dac_mbs,
                    f"{h1[:6]}:CX7-200G", 25000.0,
                    self.formatNegotiated(spd, "dac", mtu), spd / 8.0, act, tag,
                    self.classifyConduit(act, min(25000.0, dac_mbs), spd, mtu),
                ),
            )

    def _collectHostLanRows(
        self,
        rows: List[Dict[str, Any]],
        host: str,
        pdata: Mapping[str, Any],
        node_hw: Mapping[str, Any],
        local_lan_spd: int,
        local_lan_theo: float,
        ssh_key: Optional[str],
        net_dur: int,
        skip_net: bool,
        details: bool,
        pstream: Optional[Any],
        dac_peers: List[Tuple[str, str, Dict[str, Any]]],
        ten_g_peers: List[Tuple[str, str, Dict[str, Any]]],
    ) -> None:
        """Append per-NIC LAN rows and register DAC or 10GbE fabric peers."""
        for nic in pdata.get("nics") or []:
            ips = nic.get("ips") or []
            spd, mtu = nic.get("speed_mbps"), nic.get("mtu")
            if any(a.startswith("10.99.") for a in ips):
                dac_peers.append((host, next(a for a in ips if a.startswith("10.99.")), nic))
                continue
            if spd and spd >= 10000 and any(a.startswith("10.") for a in ips):
                ten_g_peers.append((host, next(a for a in ips if a.startswith("10.")), nic))
            ports = [p for p in (node_hw.get("ports") or []) if p.get("type") == "RJ45"]
            port_theo = (
                float(ports[0]["speed_gbps"]) * 125.0
                if ports
                else ((spd / 8.0) if spd else 312.5)
            )
            neg_lbl = self.formatNegotiated(spd, "net")
            act, tag = (None, "-")
            if not skip_net and host != self.hostname and pdata.get("ip"):
                t0 = time.monotonic()
                act, tag = self.prober.measurePeerNetworkMbs(
                    None, pdata["ip"], pdata["ip"], pdata["user"], ssh_key,
                    streams=(8 if details else 4), duration=net_dur,
                )
                self.emitProgress(
                    pstream, f"lan_{host} -> {act or 0:.0f} MB/s [{tag}]",
                    time.monotonic() - t0,
                )
                end_a_lbl = f"{self.hostname[:5]}:{self.formatNegotiated(local_lan_spd, 'net')}"
                end_a_mbs, path_lbl = local_lan_theo, f"ctrl->{host[:6]}"
            else:
                end_a_lbl, end_a_mbs, path_lbl = f"{host[:5]}:{neg_lbl}", port_theo, f"{host[:7]}->sw"
            chain = min(end_a_mbs, 1250.0, port_theo)
            rows.append(
                self.makeRow(
                    f"lan_{host}({nic['iface'][:6]})", path_lbl, end_a_lbl, end_a_mbs,
                    "Cat6/LAN-SW", 1250.0, f"{host[:5]}:{neg_lbl}" if act else "sw:RJ45",
                    port_theo, neg_lbl, (spd / 8.0) if spd else None, act, tag,
                    self.classifyConduit(act, chain, spd if host == self.hostname else None, mtu),
                )
            )

    def collectClusterRows(
        self,
        sample_mb: int = 256,
        skip_disk: bool = False,
        skip_net: bool = False,
        skip_wan: bool = False,
        local_only: bool = False,
        wan_mbps: int = 1000,
        details: bool = False,
        pstream: Optional[Any] = None,
    ) -> List[Dict[str, Any]]:
        """Assemble 3-segment DAC, switch, router, WAN, USB hub, and SSD rows."""
        raw_hw = self.registry.loadRaw()
        uuid_ssd = {
            str(m.get("uuid") or "").upper(): (uid, rec)
            for uid, rec in raw_hw.items()
            if str(rec.get("type") or "") == "ssd"
            for m in (rec.get("mounts") or [])
            if isinstance(m, Mapping) and m.get("uuid")
        }
        probes, ssh_key = self._fetchClusterProbes(
            sample_mb, skip_disk, local_only, details=details, pstream=pstream
        )
        local_nics = (probes.get(self.hostname) or {}).get("nics") or []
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
            self._collectHostLanRows(
                rows, host, pdata, node_hw, local_lan_spd, local_lan_theo,
                ssh_key, net_dur, skip_net, details, pstream, dac_peers, ten_g_peers,
            )
            self._appendUsbHubRows(rows, host, pdata.get("hubs") or [])
            self._appendStorageRows(rows, host, pdata.get("storage") or [], node_hw, uuid_ssd)

        self._prependGatewayWanRows(
            rows, (probes.get(self.hostname) or {}).get("gateway"),
            local_lan_spd, local_lan_theo, sample_mb, wan_mbps,
            skip_net, skip_wan, details, pstream,
        )
        self._prependFabricRows(
            rows, probes, raw_hw, dac_peers, ten_g_peers,
            ssh_key, net_dur, skip_net, details, pstream,
        )
        return rows

    @staticmethod
    def _formatTableRows(rows: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
        """Normalize conduit row values for TextTable rendering."""
        formatted: List[Dict[str, Any]] = []
        for r in rows:
            theo_v = float(r.get("theo_mbs") or 0.0)
            formatted.append(
                {
                    "conduit": str(r.get("conduit") or "-"),
                    "path": str(r.get("path") or "-"),
                    "end_a_desc": str(r.get("end_a_desc") or "-"),
                    "cable_desc": str(r.get("cable_desc") or "-"),
                    "end_b_desc": str(r.get("end_b_desc") or "-"),
                    "end_a_int": int(round(float(r.get("end_a_mbs") or theo_v))),
                    "cable_int": int(round(float(r.get("cable_mbs") or theo_v))),
                    "end_b_int": int(round(float(r.get("end_b_mbs") or theo_v))),
                    "theo_int": int(round(theo_v)),
                    "neg_txt": f"{float(r['neg_mbs']):.0f}" if r.get("neg_mbs") is not None else "-",
                    "actual_txt": f"{float(r['actual_mbs']):.0f}" if r.get("actual_mbs") is not None else "-",
                    "negotiated": str(r.get("negotiated") or "-"),
                    "method": str(r.get("method") or "-"),
                    "status": str(r.get("status") or "-"),
                }
            )
        return formatted

    @classmethod
    def renderConduitTable(
        cls, rows: Sequence[Mapping[str, Any]], details: bool = False
    ) -> str:
        """Render 80-col compact or 160-col 3-segment TextTable audit."""
        formatted = cls._formatTableRows(rows)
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
                groups=[("THEO MB/s", "end_a_int", "theo_int"), ("LIVE MB/s", "neg_txt", "actual_txt")],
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
