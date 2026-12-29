#!/usr/bin/env python3
"""
ClawDisk Setup
Configures local mounts, NFS exports, and AutoFS mesh maps for distributed storage.
Operates as a modular MetaClaw Feature to prevent God-Object bloat in lib.devices.
"""
import json
import os
from pathlib import Path
import platform
import shutil
import socket
import subprocess
import sys
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

_SCRIPT_DIR = Path(__file__).resolve().parent
_AGENT_ROOT = _SCRIPT_DIR.parents[2]
for _py_dir in (
    _AGENT_ROOT / "lib" / "python",
    _AGENT_ROOT.parent / "core" / "lib" / "python",
):
    if _py_dir.is_dir() and str(_py_dir) not in sys.path:
        sys.path.insert(0, str(_py_dir))

from mxy.agent import core, hardware  # Device, HardwareRegistry, HostPaths

def _prepare_linux_storage(uid: str) -> None:
    """Install missing NFS/AutoFS packages, release locks, and create /mnt/cluster."""
    if platform.system() == "Linux":
        missing_pkgs: List[str] = []
        if not shutil.which("exportfs"):
            missing_pkgs.append("nfs-kernel-server")
        if not shutil.which("automount"):
            missing_pkgs.extend(["autofs", "nfs-common"])
        if not shutil.which("mount.exfat-fuse"):
            missing_pkgs.append("exfat-fuse")

        if missing_pkgs:
            print(f"Installing missing storage dependencies: {' '.join(missing_pkgs)}...")
            try:
                env = {**os.environ, "DEBIAN_FRONTEND": "noninteractive"}
                subprocess.run(
                    ["sudo", "-E", "apt-get", "update"],
                    env=env,
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                subprocess.run(
                    ["sudo", "-E", "apt-get", "install", "-y", *missing_pkgs],
                    env=env,
                    check=True,
                )
            except Exception as exc:
                print(f"DIAGNOSTIC: Failed to install dependencies: {exc}")

        for svc_name in ("autofs", "nfs-kernel-server"):
            subprocess.run(
                ["sudo", "systemctl", "stop", svc_name],
                check=False,
                stderr=subprocess.DEVNULL,
            )

    legacy_symlink = f"/mnt/cluster/{uid}"
    if os.path.islink(legacy_symlink):
        subprocess.run(["sudo", "rm", "-f", legacy_symlink], check=False)
    subprocess.run(["sudo", "mkdir", "-p", "/mnt/cluster/ext"], check=False)


def _detect_dac_iface() -> Optional[str]:
    """Locate a Mellanox ConnectX or >=100Gbps point-to-point network interface."""
    skip_prefixes = ("docker", "veth", "tailscale", "br-")
    try:
        entries = sorted(os.listdir("/sys/class/net/"))
    except OSError as exc:
        print(f"DIAGNOSTIC: Error scanning /sys/class/net/: {exc}")
        return None

    for iface in entries:
        if iface == "lo" or iface.startswith(skip_prefixes):
            continue
        vendor_p = Path(f"/sys/class/net/{iface}/device/vendor")
        if vendor_p.is_file():
            try:
                if vendor_p.read_text(encoding="utf-8").strip() == "0x15b3":
                    return iface
            except OSError:
                pass
        speed_p = Path(f"/sys/class/net/{iface}/speed")
        if speed_p.is_file():
            try:
                raw_spd = speed_p.read_text(encoding="utf-8").strip()
                if raw_spd.isdigit() and int(raw_spd) >= 100000:
                    return iface
            except OSError:
                pass
    return None


def _configure_dac_interface(my_dac_ip: Optional[str]) -> None:
    """Assign persistent static /24 DAC IP via Netplan when high-speed NIC exists."""
    if not my_dac_ip or platform.system() != "Linux":
        return
    best_iface = _detect_dac_iface()
    if not best_iface:
        print(f"DIAGNOSTIC: No 100Gbps+ or Mellanox NIC found for DAC IP {my_dac_ip}.")
        return

    check_ip = subprocess.run(
        ["ip", "addr", "show", best_iface], capture_output=True, text=True, check=False
    )
    if my_dac_ip in check_ip.stdout:
        return

    print(f"Assigning persistent DAC IP {my_dac_ip}/24 to {best_iface} via Netplan...")
    if shutil.which("nmcli"):
        subprocess.run(
            ["sudo", "nmcli", "dev", "set", best_iface, "managed", "no"],
            check=False,
            stderr=subprocess.DEVNULL,
        )
    netplan_yaml = (
        "network:\n  version: 2\n  ethernets:\n"
        f"    {best_iface}:\n      addresses: [{my_dac_ip}/24]\n"
        "      dhcp4: false\n      dhcp6: false\n      optional: true\n"
    )
    tmp_yaml = Path(f"/tmp/99-dac-{best_iface}.yaml")
    etc_yaml = f"/etc/netplan/99-dac-{best_iface}.yaml"
    tmp_yaml.write_text(netplan_yaml, encoding="utf-8")
    try:
        subprocess.run(["sudo", "mv", str(tmp_yaml), etc_yaml], check=True)
        subprocess.run(["sudo", "chmod", "600", etc_yaml], check=True)
        subprocess.run(["sudo", "netplan", "apply"], check=True)
        print(f"Netplan applied successfully for {best_iface}.")
    except Exception as exc:
        print(f"DIAGNOSTIC: Failed to apply netplan configuration: {exc}")


def _scan_lsblk_uuids() -> Tuple[Set[str], Dict[str, str]]:
    """Return attached block-device UUID set and uppercase UUID->/dev mapping."""
    attached: Set[str] = set()
    uuid_to_dev: Dict[str, str] = {}
    try:
        res = subprocess.run(
            ["lsblk", "-J", "-o", "NAME,UUID"],
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode != 0 or not res.stdout.strip():
            return attached, uuid_to_dev
        lsblk_data = json.loads(res.stdout)
    except (OSError, ValueError):
        return attached, uuid_to_dev

    def walk(blocks: Sequence[Any]) -> None:
        for blk in blocks:
            if not isinstance(blk, Mapping):
                continue
            raw_u = blk.get("uuid")
            if raw_u:
                up_u = str(raw_u).upper()
                attached.update((up_u, up_u.lower()))
                uuid_to_dev[up_u] = f"/dev/{blk.get('name')}"
            children = blk.get("children")
            if isinstance(children, list):
                walk(children)

    walk(lsblk_data.get("blockdevices") or [])
    return attached, uuid_to_dev


def _mount_one_drive(
    mount_cfg: Mapping[str, Any], uuid_to_dev: Mapping[str, str]
) -> None:
    """Mount or FUSE-remount one local physical drive with UID 1000 ownership."""
    mp = str(mount_cfg.get("mountpoint") or "")
    uuid = str(mount_cfg.get("uuid") or "")
    fstype = str(mount_cfg.get("fstype") or "")
    if not mp or not uuid or mp == "/":
        return

    dos_types = ("exfat", "vfat", "ntfs", "fat32")
    is_mounted = os.path.ismount(mp)
    if is_mounted and fstype in dos_types:
        try:
            needs_remount = os.stat(mp).st_uid != 1000
        except OSError:
            needs_remount = True
        if fstype == "exfat" and not needs_remount:
            chk = subprocess.run(
                ["mount"], capture_output=True, text=True, check=False
            )
            needs_remount = any(
                f"on {mp} type" in ln and "fuseblk" not in ln
                for ln in chk.stdout.splitlines()
            )
        if needs_remount:
            print(f"DIAGNOSTIC: Remounting {mp} for FUSE/uid=1000 ownership...")
            subprocess.run(["sudo", "umount", mp], check=False)
            is_mounted = False

    if is_mounted:
        return

    subprocess.run(["sudo", "mkdir", "-p", mp], check=False)
    subprocess.run(["sudo", "chown", "1000:1000", mp], check=False)
    subprocess.run(["sudo", "chmod", "0777", mp], check=False)

    dev_path = uuid_to_dev.get(uuid.upper())
    if not dev_path:
        res_bl = subprocess.run(
            ["blkid", "-U", uuid], capture_output=True, text=True, check=False
        )
        dev_path = res_bl.stdout.strip() if res_bl.returncode == 0 else f"UUID={uuid}"

    fuse_opts = "rw,uid=1000,gid=1000,dmask=0000,fmask=0000"
    if fstype == "exfat":
        cmd = ["sudo", "mount.exfat-fuse", "-o", fuse_opts, dev_path, mp]
    else:
        cmd = ["sudo", "mount"]
        if fstype:
            cmd.extend(["-t", fstype])
        if fstype in dos_types:
            cmd.extend(["-o", fuse_opts])
        cmd.extend([f"UUID={uuid}", mp])

    try:
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        print(f"Mounted local physical drive: {uuid} to {mp}")
        if fstype not in dos_types:
            subprocess.run(["sudo", "chown", "-R", "1000:1000", mp], check=False)
            subprocess.run(["sudo", "chmod", "-R", "0777", mp], check=False)
    except subprocess.CalledProcessError as exc:
        print(f"DIAGNOSTIC: Failed to mount UUID {uuid} to {mp}: {exc.stderr.strip()}")


def _configure_nfs_exports(
    uid: str,
    my_dac_ip: Optional[str],
    local_mounts: Sequence[Mapping[str, Any]],
) -> None:
    """Write /etc/exports.d/metaclaw.exports and reload NFS kernel server."""
    print(f"Configuring NFS Exports for local drives on {uid}...")
    exports_lines: List[str] = []
    fsid = 1
    opts_tpl = "rw,sync,no_subtree_check,all_squash,anonuid=1000,anongid=1000,fsid="

    export_paths: List[str] = []
    if uid != "peridot":
        export_paths.append("/home/metaclaw")
    for mount_cfg in local_mounts:
        mp = str(mount_cfg.get("mountpoint") or "")
        if mp.startswith("/mnt/cluster/ext/"):
            export_paths.append(mp)

    for exp_path in export_paths:
        exports_lines.append(f"{exp_path} 100.64.0.0/10({opts_tpl}{fsid})")
        if my_dac_ip:
            exports_lines.append(f"{exp_path} 10.99.0.0/24({opts_tpl}{fsid})")
        fsid += 1

    tmp_exports = Path("/tmp/metaclaw.exports")
    tmp_exports.write_text("\n".join(exports_lines) + "\n", encoding="utf-8")
    try:
        subprocess.run(["sudo", "mkdir", "-p", "/etc/exports.d"], check=False)
        subprocess.run(
            ["sudo", "mv", str(tmp_exports), "/etc/exports.d/metaclaw.exports"],
            check=True,
        )
        if shutil.which("systemctl"):
            subprocess.run(
                ["sudo", "systemctl", "start", "nfs-kernel-server"],
                check=False,
                stderr=subprocess.DEVNULL,
            )
        if shutil.which("exportfs"):
            res = subprocess.run(
                ["sudo", "exportfs", "-ra"],
                capture_output=True,
                text=True,
                check=False,
            )
            if res.returncode == 0:
                print("NFS exports reloaded successfully.")
            else:
                print(f"DIAGNOSTIC: exportfs failed: {res.stderr.strip()}")
    except Exception as exc:
        print(f"DIAGNOSTIC: Failed to configure NFS exports: {exc}")


def _build_autofs_lines(
    my_device: hardware.Device,
    all_devices: Mapping[str, hardware.Device],
    attached_uuids: Set[str],
    profile_ips: Mapping[str, str],
) -> List[str]:
    """Build AutoFS direct-map entries for remote homes and external SSDs."""
    my_dac_ip = my_device.data.get("dac_ip")
    all_nodes = [
        d for d in all_devices.values() if d.device_type in ("node", "compute_node")
    ]
    nfs_opts = "-fstype=nfs4,rw,soft,timeo=14,retry=2"
    lines: List[str] = []

    for uid, dev in all_devices.items():
        if (
            dev.device_type in ("node", "compute_node")
            and uid != my_device.uid
            and uid != "peridot"
        ):
            target_ip = profile_ips.get(uid.lower())
            target_dac = dev.data.get("dac_ip")
            if my_dac_ip and target_dac:
                target_ip = str(target_dac)
            if target_ip:
                remote_mp = f"/mnt/cluster/{uid}/home/metaclaw"
                subprocess.run(["sudo", "mkdir", "-p", remote_mp], check=False)
                subprocess.run(["sudo", "chown", "1000:1000", remote_mp], check=False)
                lines.append(f"{remote_mp} {nfs_opts} {target_ip}:/home/metaclaw")
        elif dev.device_type == "ssd":
            dev_mounts = dev.mounts()
            if any(
                str(m.get("uuid") or "") in attached_uuids for m in dev_mounts
            ):
                continue
            for m_cfg in dev_mounts:
                mp = str(m_cfg.get("mountpoint") or "")
                if not mp.startswith("/mnt/cluster/ext/"):
                    continue
                subprocess.run(["sudo", "mkdir", "-p", mp], check=False)
                subprocess.run(["sudo", "chown", "1000:1000", mp], check=False)
                locs: List[str] = []
                for node in all_nodes:
                    if node.uid == my_device.uid:
                        continue
                    n_ip = profile_ips.get(node.uid.lower())
                    n_dac = node.data.get("dac_ip")
                    if my_dac_ip and n_dac:
                        n_ip = str(n_dac)
                    if n_ip:
                        locs.append(n_ip)
                if locs:
                    lines.append(f"{mp} {nfs_opts} {','.join(locs)}:{mp}")
    return lines


def _apply_autofs_maps(uid: str, autofs_lines: Sequence[str]) -> None:
    """Create local home symlink, install AutoFS maps, and restart autofs."""
    try:
        base_dir = f"/mnt/cluster/{uid}/home"
        subprocess.run(["sudo", "mkdir", "-p", base_dir], check=False)
        sym_target = f"{base_dir}/metaclaw"
        if not os.path.exists(sym_target) and not os.path.islink(sym_target):
            subprocess.run(
                ["sudo", "ln", "-s", "/home/metaclaw", sym_target], check=True
            )
    except Exception as exc:
        print(f"DIAGNOSTIC: Failed to create local cluster symlink: {exc}")

    tmp_direct = Path("/tmp/auto.metaclaw.direct")
    tmp_master = Path("/tmp/metaclaw.autofs")
    tmp_direct.write_text("\n".join(autofs_lines) + "\n", encoding="utf-8")
    tmp_master.write_text(
        "/- /etc/auto.metaclaw.direct --timeout=0\n", encoding="utf-8"
    )
    try:
        subprocess.run(
            ["sudo", "mv", str(tmp_direct), "/etc/auto.metaclaw.direct"], check=True
        )
        subprocess.run(["sudo", "mkdir", "-p", "/etc/auto.master.d"], check=False)
        subprocess.run(
            ["sudo", "mv", str(tmp_master), "/etc/auto.master.d/metaclaw.autofs"],
            check=True,
        )
        if shutil.which("systemctl"):
            res = subprocess.run(
                ["sudo", "systemctl", "restart", "autofs"],
                capture_output=True,
                text=True,
                check=False,
            )
            if res.returncode == 0:
                print("AutoFS client service restarted successfully.")
            else:
                print(f"DIAGNOSTIC: Failed to restart AutoFS: {res.stderr.strip()}")
    except Exception as exc:
        print(f"DIAGNOSTIC: Failed to configure AutoFS: {exc}")


def setup_clawdisk(my_uid: str) -> None:
    """Configure local mounts, NFS exports, and AutoFS cluster mesh maps."""
    agent_root = core.HostPaths.inferAgentRoot(__file__)
    registry = hardware.HardwareRegistry(agent_root=agent_root)
    all_devices = registry.loadDevices()
    my_device = next(
        (
            dev
            for uid, dev in all_devices.items()
            if my_uid.lower() in (uid.lower(), dev.name.lower())
        ),
        None,
    )
    if my_device is None or my_device.device_type not in ("node", "compute_node"):
        print(f"Device '{my_uid}' is not a registered compute node. Skipping.")
        return

    my_dac_ip = my_device.data.get("dac_ip")
    _prepare_linux_storage(my_device.uid)
    _configure_dac_interface(str(my_dac_ip) if my_dac_ip else None)

    attached_uuids, uuid_to_dev = _scan_lsblk_uuids()
    local_mounts: List[Dict[str, Any]] = list(my_device.mounts())
    for dev in all_devices.values():
        if dev.device_type == "ssd":
            for m_cfg in dev.mounts():
                if str(m_cfg.get("uuid") or "") in attached_uuids and m_cfg.get(
                    "mountpoint"
                ):
                    local_mounts.append(m_cfg)

    for m_cfg in local_mounts:
        _mount_one_drive(m_cfg, uuid_to_dev)

    _configure_nfs_exports(
        my_device.uid, str(my_dac_ip) if my_dac_ip else None, local_mounts
    )

    print(f"Configuring AutoFS Direct Maps for storage mesh on {my_device.uid}...")
    profile_ips: Dict[str, str] = {}
    profile_path = core.HostPaths.resolveProfilePath(agent_root)
    if profile_path.is_file():
        try:
            prof_data = json.loads(profile_path.read_text(encoding="utf-8"))
            for node in prof_data.get("nodes") or []:
                h_name = str(node.get("hostname") or "").lower()
                h_ip = (node.get("hardware") or {}).get("ip_address")
                if h_name and h_ip:
                    profile_ips[h_name] = str(h_ip)
        except (OSError, ValueError) as exc:
            print(f"DIAGNOSTIC: Failed to parse profile.json for IPs: {exc}")

    autofs_lines = _build_autofs_lines(
        my_device, all_devices, attached_uuids, profile_ips
    )
    _apply_autofs_maps(my_device.uid, autofs_lines)

if __name__ == "__main__":
    node_uid = sys.argv[1] if len(sys.argv) > 1 else socket.gethostname().lower()
    setup_clawdisk(node_uid)
