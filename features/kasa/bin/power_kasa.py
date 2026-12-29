#!/usr/bin/env python3
"""Zero-CWD Kasa HS300 power strip and host metadata exporter for Telegraf."""

import asyncio
import json
import os
from pathlib import Path
import socket
import sys
from typing import Any, Dict, List, Mapping, Optional, Tuple

_SCRIPT_DIR = Path(__file__).resolve().parent
_AGENT_ROOT = _SCRIPT_DIR.parents[2]
for _py_dir in (
    _AGENT_ROOT / "lib" / "python",
    _AGENT_ROOT.parent / "core" / "lib" / "python",
):
    if _py_dir.is_dir() and str(_py_dir) not in sys.path:
        sys.path.insert(0, str(_py_dir))

from mxy.agent import core, hardware  # HardwareRegistry, HostPaths  # noqa: E402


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
    from kasa import DeviceType, Discover, Module
except ImportError:
    DeviceType = _FallbackDeviceType  # type: ignore[misc,assignment]
    Module = _FallbackModule  # type: ignore[misc,assignment]
    Discover = _FallbackDiscover  # type: ignore[misc,assignment]


def _buildRegistry() -> hardware.HardwareRegistry:
    """Resolve HardwareRegistry across native host and /hostfs container paths."""
    agent_root = core.HostPaths.inferAgentRoot(__file__)
    cfg_dir = core.HostPaths.resolveConfigDir(agent_root)
    hostfs_cfg = Path(f"/hostfs{cfg_dir}")
    if not cfg_dir.is_dir() and hostfs_cfg.is_dir():
        cfg_dir = hostfs_cfg
    return hardware.HardwareRegistry(agent_root=agent_root, config_dir=cfg_dir)


def get_hardware_registry() -> Dict[str, Dict[str, Any]]:
    """Load raw hardware JSON records from METACLAW_CONFIG or /hostfs."""
    return _buildRegistry().loadRaw()


def save_device_registry(uid: str, data: Mapping[str, Any]) -> None:
    """Persist an updated device record back to HardwareRegistry."""
    _buildRegistry().saveDevice(uid, data)


def emit_hardware_metadata(devices: Mapping[str, Any]) -> None:
    """Emit host_metadata active=1i Influx lines for purchased compute nodes."""
    for dev_uid, dev_info in devices.items():
        if not isinstance(dev_info, Mapping):
            continue
        if dev_info.get("type") not in ("node", "compute_node"):
            continue
        price = dev_info.get("price") or {}
        purchased = price.get("purchased") if isinstance(price, Mapping) else {}
        date_val = purchased.get("date") if isinstance(purchased, Mapping) else None
        if date_val is not None:
            print(f"host_metadata,host={dev_uid} active=1i")


def is_control_plane() -> bool:
    """Return True when the current machine hosts the cluster control plane."""
    agent_root = core.HostPaths.inferAgentRoot(__file__)
    profile_path = core.HostPaths.resolveProfilePath(agent_root)
    hostfs_prof = Path(f"/hostfs{profile_path}")
    if not profile_path.is_file() and hostfs_prof.is_file():
        profile_path = hostfs_prof
    if not profile_path.is_file():
        return True

    try:
        profile = json.loads(profile_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        sys.stderr.write(f"Error parsing profile.json: {exc}\n")
        return False

    identities = {socket.gethostname().lower()}
    if os.environ.get("HOST_IDENTIFIER"):
        identities.add(os.environ["HOST_IDENTIFIER"].lower())
    hostfs_etc = Path("/hostfs/etc/hostname")
    if hostfs_etc.is_file():
        try:
            identities.add(hostfs_etc.read_text(encoding="utf-8").strip().lower())
        except OSError:
            pass

    for node in profile.get("nodes") or []:
        n_host = str(node.get("hostname") or "").lower()
        n_ip = str((node.get("hardware") or {}).get("ip_address") or "").lower()
        if n_host in identities or (n_ip and n_ip in identities):
            if "control" in (node.get("planes") or []):
                return True
    return False


def find_ip_in_arp_table(target_mac: str) -> Optional[str]:
    """Look up an IPv4 address in Linux ARP tables by normalized MAC address."""
    if not target_mac or target_mac == "UNKNOWN":
        return None
    norm_mac = target_mac.upper().replace("-", ":")
    for arp_str in ("/hostfs/proc/net/arp", "/proc/net/arp"):
        arp_path = Path(arp_str)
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


async def sweep_subnet_for_kasa(subnet_prefix: str = "10.0.0.") -> Dict[str, Any]:
    """Run bounded concurrent /24 unicast discovery for Kasa power strips."""
    sem = asyncio.Semaphore(64)
    discovered: Dict[str, Any] = {}

    async def probe(host_ip: str) -> None:
        async with sem:
            try:
                dev = await Discover.discover_single(host_ip, timeout=1)
                if dev and dev.device_type == DeviceType.Strip:
                    discovered[host_ip] = dev
            except Exception:
                pass

    await asyncio.gather(*(probe(f"{subnet_prefix}{idx}") for idx in range(1, 255)))
    return discovered


async def _discover_strips(devices: Mapping[str, Any]) -> Dict[str, Any]:
    """Resolve Kasa strips via ARP cache, static IP, broadcast, and /24 sweep."""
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
        arp_ip = find_ip_in_arp_table(mac)
        if arp_ip:
            cands.append(arp_ip)
        cfg_ip = str(dev_info.get("ip_address") or "").strip()
        if cfg_ip and cfg_ip not in cands:
            cands.append(cfg_ip)

        matched = False
        for cand_ip in cands:
            try:
                dev = await Discover.discover_single(cand_ip, timeout=2)
                if dev and dev.device_type == DeviceType.Strip:
                    found[cand_ip] = dev
                    matched = True
                    break
            except Exception:
                pass
        if not matched:
            unresolved.append((dev_uid, dev_info))

    if unresolved:
        try:
            bcast = await Discover.discover(timeout=2)
            for b_ip, b_dev in bcast.items():
                if b_dev.device_type == DeviceType.Strip:
                    found[b_ip] = b_dev
        except Exception:
            pass
        if len(found) < len(unresolved):
            sample = str(unresolved[0][1].get("ip_address") or "10.0.0.1")
            octets = sample.split(".")
            prefix = ".".join(octets[:3]) + "." if len(octets) >= 3 else "10.0.0."
            found.update(await sweep_subnet_for_kasa(prefix))
    return found


async def run_telegraf_export() -> None:
    """Poll Kasa HS300 strips on control plane and print Influx power lines."""
    if not is_control_plane():
        return
    devices = get_hardware_registry()
    emit_hardware_metadata(devices)
    found_devices = await _discover_strips(devices)

    for ip_addr, kasa_dev in list(found_devices.items()):
        try:
            await kasa_dev.update()
        except Exception as exc:
            sys.stderr.write(f"Error updating Kasa device at {ip_addr}: {exc}\n")
            continue

        mac = kasa_dev.mac.upper().replace("-", ":")
        strip_plugs: Mapping[str, Any] = {}
        for dev_info in devices.values():
            if (
                isinstance(dev_info, Mapping)
                and dev_info.get("type") in ("power", "power_strip")
                and "plugs" in dev_info
            ):
                hw_mac = str(dev_info.get("mac_address") or "").upper().replace("-", ":")
                if hw_mac == mac:
                    strip_plugs = dev_info.get("plugs") or {}
                    break

        for plug_idx, plug in enumerate(kasa_dev.children):
            energy = plug.modules[Module.Energy]
            power = float(
                getattr(
                    energy,
                    "current_consumption",
                    getattr(energy, "power", 0.0),
                )
            )
            volts = float(energy.voltage)
            amps = float(energy.current)
            dev_uid = strip_plugs.get(str(plug_idx), "empty")
            print(
                f"kasa_power,device={dev_uid} "
                f"watts={power:.3f},volts={volts:.3f},amps={amps:.3f}"
            )


if __name__ == "__main__":
    asyncio.run(run_telegraf_export())
