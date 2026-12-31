"""Zero-CWD Kasa HS300 power strip and host metadata exporter for Telegraf."""

import asyncio
import json
import os
from pathlib import Path
import socket
import sys
from typing import Any, Dict, List, Mapping, Optional, Sequence, TextIO, Tuple

from mxy.agent import core  # HostPaths

from .HardwareRegistry import HardwareRegistry


class _FallbackDeviceType:
    """Fallback Kasa DeviceType enum stub when python-kasa is uninstalled."""

    Strip = "strip"


class _FallbackModule:
    """Fallback Kasa Module enum stub when python-kasa is uninstalled."""

    Energy = "energy"


class _FallbackDiscover:
    """Fallback Kasa Discover stub allowing offline unit-test mocking."""

    @staticmethod
    async def discover(*_args: Any, **_kwargs: Any) -> Dict[str, Any]:
        """Raise RuntimeError if live broadcast discovery runs without kasa."""
        raise RuntimeError("python-kasa is required for live Kasa discovery.")

    @staticmethod
    async def discover_single(*_args: Any, **_kwargs: Any) -> Any:
        """Raise RuntimeError if live single-host discovery runs without kasa."""
        raise RuntimeError("python-kasa is required for live Kasa discovery.")


try:
    from kasa import DeviceType as _KasaDeviceType
    from kasa import Discover as _KasaDiscover
    from kasa import Module as _KasaModule
except ImportError:
    _KasaDeviceType = _FallbackDeviceType  # type: ignore[misc,assignment]
    _KasaModule = _FallbackModule  # type: ignore[misc,assignment]
    _KasaDiscover = _FallbackDiscover  # type: ignore[misc,assignment]


class KasaTelemetry:
    """Polls Kasa HS300 strips on the control plane and emits Influx lines."""

    DEFAULT_ARP_PATHS: Tuple[str, ...] = ("/hostfs/proc/net/arp", "/proc/net/arp")

    def __init__(
        self,
        agent_root: Optional[str | Path] = None,
        environ: Optional[Mapping[str, str]] = None,
        registry: Optional[HardwareRegistry] = None,
        hostname: Optional[str] = None,
        hostfs_root: str | Path = "/hostfs",
        arp_paths: Optional[Sequence[str | Path]] = None,
        discover_cls: Optional[Any] = None,
        device_type_cls: Optional[Any] = None,
        module_cls: Optional[Any] = None,
        stream: Optional[TextIO] = None,
        err_stream: Optional[TextIO] = None,
    ) -> None:
        """Bind agent root, hardware registry, Kasa SDK, and host seams."""
        self.environ: Mapping[str, str] = (
            environ if environ is not None else os.environ
        )
        self.agent_root: Path = (
            Path(agent_root).expanduser().resolve()
            if agent_root is not None
            else core.HostPaths.inferAgentRoot(environ=self.environ)
        )
        self._hostfs_root: Path = Path(hostfs_root)
        self._registry: Optional[HardwareRegistry] = registry
        self.hostname: str = hostname or socket.gethostname()
        self._arp_paths: Tuple[Path, ...] = tuple(
            Path(p) for p in (arp_paths if arp_paths is not None else self.DEFAULT_ARP_PATHS)
        )
        self._discover: Any = discover_cls or _KasaDiscover
        self._device_type: Any = device_type_cls or _KasaDeviceType
        self._module: Any = module_cls or _KasaModule
        self._stream: TextIO = stream if stream is not None else sys.stdout
        self._err_stream: TextIO = err_stream if err_stream is not None else sys.stderr

    def buildRegistry(self) -> HardwareRegistry:
        """Resolve HardwareRegistry across native host and /hostfs paths."""
        if self._registry is not None:
            return self._registry
        cfg_dir = core.HostPaths.resolveConfigDir(
            self.agent_root, environ=self.environ
        )
        hostfs_cfg = self._hostfs_root / str(cfg_dir).lstrip("/")
        if not cfg_dir.is_dir() and hostfs_cfg.is_dir():
            cfg_dir = hostfs_cfg
        self._registry = HardwareRegistry(
            agent_root=self.agent_root, config_dir=cfg_dir, environ=self.environ
        )
        return self._registry

    def loadRawDevices(self) -> Dict[str, Dict[str, Any]]:
        """Load raw hardware JSON records from METACLAW_CONFIG or /hostfs."""
        return self.buildRegistry().loadRaw()

    def saveDevice(self, uid: str, data: Mapping[str, Any]) -> Optional[Path]:
        """Persist an updated device record back to HardwareRegistry."""
        return self.buildRegistry().saveDevice(uid, data)

    def emitHardwareMetadata(self, devices: Mapping[str, Any]) -> List[str]:
        """Emit host_metadata active=1i lines for purchased compute nodes."""
        lines: List[str] = []
        for dev_uid, dev_info in devices.items():
            if not isinstance(dev_info, Mapping):
                continue
            if dev_info.get("type") not in ("node", "compute_node"):
                continue
            price = dev_info.get("price") or {}
            purchased = price.get("purchased") if isinstance(price, Mapping) else {}
            date_val = purchased.get("date") if isinstance(purchased, Mapping) else None
            if date_val is not None:
                line = f"host_metadata,host={dev_uid} active=1i"
                lines.append(line)
                self._stream.write(f"{line}\n")
        return lines

    def isControlPlane(self, profile_path: Optional[str | Path] = None) -> bool:
        """Return True only when profile.json assigns control plane to this host."""
        prof = core.HostPaths.resolveProfilePath(
            self.agent_root, profile_path=profile_path, environ=self.environ
        )
        hostfs_prof = self._hostfs_root / str(prof).lstrip("/")
        if not prof.is_file() and hostfs_prof.is_file():
            prof = hostfs_prof
        if not prof.is_file():
            return False

        try:
            profile = json.loads(prof.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            self._err_stream.write(f"Error parsing profile.json: {exc}\n")
            return False

        identities = {self.hostname.lower()}
        host_id = self.environ.get("HOST_IDENTIFIER")
        if host_id:
            identities.add(host_id.lower())
        hostfs_etc = self._hostfs_root / "etc" / "hostname"
        if hostfs_etc.is_file():
            try:
                identities.add(hostfs_etc.read_text(encoding="utf-8").strip().lower())
            except OSError:
                pass

        for node in profile.get("nodes") or []:
            if not isinstance(node, Mapping):
                continue
            n_host = str(node.get("hostname") or "").lower()
            n_ip = str((node.get("hardware") or {}).get("ip_address") or "").lower()
            if n_host in identities or (n_ip and n_ip in identities):
                if "control" in (node.get("planes") or []):
                    return True
        return False

    def findIpInArpTable(self, target_mac: str) -> Optional[str]:
        """Look up an IPv4 address in Linux ARP tables by normalized MAC."""
        if not target_mac or target_mac == "UNKNOWN":
            return None
        norm_mac = target_mac.upper().replace("-", ":")
        for arp_path in self._arp_paths:
            if not arp_path.is_file():
                continue
            try:
                lines = arp_path.read_text(encoding="utf-8").splitlines()
            except OSError:
                continue
            for line in lines[1:]:
                parts = line.split()
                if len(parts) >= 4 and parts[3].upper().replace("-", ":") == norm_mac:
                    return parts[0]
        return None

    async def sweepSubnet(self, subnet_prefix: str = "10.0.0.") -> Dict[str, Any]:
        """Run bounded concurrent /24 unicast discovery for Kasa power strips."""
        sem = asyncio.Semaphore(64)
        discovered: Dict[str, Any] = {}

        async def probe(host_ip: str) -> None:
            async with sem:
                try:
                    dev = await self._discover.discover_single(host_ip, timeout=1)
                    if dev and dev.device_type == self._device_type.Strip:
                        discovered[host_ip] = dev
                except Exception:
                    pass

        await asyncio.gather(*(probe(f"{subnet_prefix}{idx}") for idx in range(1, 255)))
        return discovered

    async def discoverStrips(self, devices: Mapping[str, Any]) -> Dict[str, Any]:
        """Resolve Kasa strips via ARP cache, static IP, broadcast, and sweep."""
        found: Dict[str, Any] = {}
        unresolved: List[Tuple[str, Mapping[str, Any]]] = []

        for dev_uid, dev_info in devices.items():
            if not (
                isinstance(dev_info, Mapping)
                and dev_info.get("type") in ("power", "power_strip")
                and "plugs" in dev_info
            ):
                continue
            mac = str(dev_info.get("mac_address") or "").upper().replace("-", ":")
            cands: List[str] = []
            arp_ip = self.findIpInArpTable(mac)
            if arp_ip:
                cands.append(arp_ip)
            cfg_ip = str(dev_info.get("ip_address") or "").strip()
            if cfg_ip and cfg_ip not in cands:
                cands.append(cfg_ip)

            matched = False
            for cand_ip in cands:
                try:
                    dev = await self._discover.discover_single(cand_ip, timeout=2)
                    if dev and dev.device_type == self._device_type.Strip:
                        found[cand_ip] = dev
                        matched = True
                        break
                except Exception:
                    pass
            if not matched:
                unresolved.append((dev_uid, dev_info))

        if unresolved:
            try:
                bcast = await self._discover.discover(timeout=2)
                for b_ip, b_dev in bcast.items():
                    if b_dev.device_type == self._device_type.Strip:
                        found[b_ip] = b_dev
            except Exception:
                pass
            if len(found) < len(unresolved):
                sample = str(unresolved[0][1].get("ip_address") or "10.0.0.1")
                octets = sample.split(".")
                prefix = ".".join(octets[:3]) + "." if len(octets) >= 3 else "10.0.0."
                found.update(await self.sweepSubnet(prefix))
        return found

    @staticmethod
    def _matchStripPlugs(
        devices: Mapping[str, Any], mac: str
    ) -> Mapping[str, Any]:
        """Find plug-index mapping in hardware registry matching strip MAC."""
        for dev_info in devices.values():
            if (
                isinstance(dev_info, Mapping)
                and dev_info.get("type") in ("power", "power_strip")
                and "plugs" in dev_info
            ):
                hw_mac = str(dev_info.get("mac_address") or "").upper().replace("-", ":")
                if hw_mac == mac:
                    return dev_info.get("plugs") or {}
        return {}

    async def exportMetrics(self) -> List[str]:
        """Poll Kasa HS300 strips on control plane and emit Influx power lines."""
        if not self.isControlPlane():
            return []
        devices = self.loadRawDevices()
        emitted = self.emitHardwareMetadata(devices)
        found_devices = await self.discoverStrips(devices)

        for ip_addr, kasa_dev in list(found_devices.items()):
            try:
                await kasa_dev.update()
            except Exception as exc:
                self._err_stream.write(
                    f"Error updating Kasa device at {ip_addr}: {exc}\n"
                )
                continue

            mac = str(kasa_dev.mac).upper().replace("-", ":")
            strip_plugs = self._matchStripPlugs(devices, mac)
            for plug_idx, plug in enumerate(kasa_dev.children):
                energy = plug.modules[self._module.Energy]
                power = float(
                    getattr(energy, "current_consumption", getattr(energy, "power", 0.0))
                )
                volts = float(energy.voltage)
                amps = float(energy.current)
                dev_uid = strip_plugs.get(str(plug_idx), "empty")
                line = (
                    f"kasa_power,device={dev_uid} "
                    f"watts={power:.3f},volts={volts:.3f},amps={amps:.3f}"
                )
                emitted.append(line)
                self._stream.write(f"{line}\n")
        return emitted
