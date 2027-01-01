"""Zero-CWD ClawDisk local mount, /32 NFS export, and AutoFS mesh manager."""

import ipaddress
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Set, TextIO, Tuple

from mxy.agent import core  # HostPaths

from .Device import Device
from .HardwareRegistry import HardwareRegistry

SubprocessRunner = Callable[..., Any]
WhichFn = Callable[[str], Optional[str]]
IsMountFn = Callable[[str], bool]
StatUidFn = Callable[[str], Optional[int]]


class ClawDiskManager:
    """Configures local mounts, /32-scoped NFS exports, and hard AutoFS maps."""

    NFS_MOUNT_OPTS: str = "-fstype=nfs4,rw,hard,noatime,timeo=150,retrans=3"
    EXPORT_OPTS_TPL: str = (
        "rw,sync,no_subtree_check,all_squash,anonuid=1000,anongid=1000,fsid="
    )
    DEFAULT_SHARED_SUBDIRS: Tuple[str, ...] = ("/home/metaclaw/shared",)
    FORBIDDEN_EXPORT_PATHS: frozenset[str] = frozenset({"/home/metaclaw", "/"})
    DOS_FSTYPES: Tuple[str, ...] = ("exfat", "vfat", "ntfs", "fat32")
    FUSE_OPTS: str = "rw,uid=1000,gid=1000,dmask=0022,fmask=0133"

    def __init__(
        self,
        agent_root: Optional[str | Path] = None,
        environ: Optional[Mapping[str, str]] = None,
        registry: Optional[HardwareRegistry] = None,
        runner: Optional[SubprocessRunner] = None,
        which_fn: Optional[WhichFn] = None,
        os_name: Optional[str] = None,
        stream: Optional[TextIO] = None,
        net_root: str | Path = "/sys/class/net",
        ismount_fn: Optional[IsMountFn] = None,
        stat_uid_fn: Optional[StatUidFn] = None,
    ) -> None:
        """Bind agent root, hardware registry, and injectable host seams."""
        self.environ: Mapping[str, str] = (
            environ if environ is not None else os.environ
        )
        self.agent_root: Path = (
            Path(agent_root).expanduser().resolve()
            if agent_root is not None
            else core.HostPaths.inferAgentRoot(environ=self.environ)
        )
        self.registry: HardwareRegistry = registry or HardwareRegistry(
            agent_root=self.agent_root, environ=self.environ
        )
        self._runner: SubprocessRunner = runner or subprocess.run
        self._which: WhichFn = which_fn or shutil.which
        self._os_name: str = os_name or platform.system()
        self._stream: TextIO = stream if stream is not None else sys.stdout
        self._net_root: Path = Path(net_root)
        self._ismount: IsMountFn = ismount_fn or os.path.ismount
        self._stat_uid: StatUidFn = stat_uid_fn or self._defaultStatUid

    @staticmethod
    def _defaultStatUid(path_str: str) -> Optional[int]:
        """Return numeric owner UID for path_str or None on OSError."""
        try:
            return os.stat(path_str).st_uid
        except OSError:
            return None

    def _log(self, msg: str) -> None:
        """Write one diagnostic status line to the bound output stream."""
        self._stream.write(f"{msg}\n")

    @staticmethod
    def _normalizeIpv4(raw_ip: Any) -> Optional[str]:
        """Return canonical IPv4 string when raw_ip is valid, else None."""
        text = str(raw_ip or "").strip()
        if not text:
            return None
        try:
            addr = ipaddress.ip_address(text)
        except ValueError:
            return None
        return str(addr) if addr.version == 4 else None

    def loadProfileIps(
        self, profile_path: Optional[str | Path] = None
    ) -> Dict[str, str]:
        """Load lowercase hostname-to-IPv4 mapping from cluster profile.json."""
        prof = core.HostPaths.resolveProfilePath(
            self.agent_root, profile_path=profile_path, environ=self.environ
        )
        if not prof.is_file():
            return {}
        try:
            data = json.loads(prof.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            self._log(f"DIAGNOSTIC: Failed to parse profile.json for IPs: {exc}")
            return {}
        ips: Dict[str, str] = {}
        for node in data.get("nodes") or []:
            if not isinstance(node, Mapping):
                continue
            host = str(node.get("hostname") or "").strip().lower()
            ip_val = self._normalizeIpv4((node.get("hardware") or {}).get("ip_address"))
            if host and ip_val:
                ips[host] = ip_val
        return ips

    def detectDacIface(self) -> Optional[str]:
        """Locate a Mellanox ConnectX or >=100Gbps point-to-point NIC."""
        skip_prefixes = ("docker", "veth", "tailscale", "br-")
        if not self._net_root.is_dir():
            return None
        for entry in sorted(self._net_root.iterdir()):
            iface = entry.name
            if iface == "lo" or iface.startswith(skip_prefixes):
                continue
            vendor_p = entry / "device" / "vendor"
            if vendor_p.is_file():
                try:
                    if vendor_p.read_text(encoding="utf-8").strip() == "0x15b3":
                        return iface
                except OSError:
                    pass
            speed_p = entry / "speed"
            if speed_p.is_file():
                try:
                    raw_spd = speed_p.read_text(encoding="utf-8").strip()
                    if raw_spd.isdigit() and int(raw_spd) >= 100000:
                        return iface
                except OSError:
                    pass
        return None

    def scanLsblkUuids(self) -> Tuple[Set[str], Dict[str, str]]:
        """Return attached block-device UUID set and uppercase UUID->/dev map."""
        attached: Set[str] = set()
        uuid_to_dev: Dict[str, str] = {}
        try:
            res = self._runner(
                ["lsblk", "-J", "-o", "NAME,UUID"],
                capture_output=True,
                text=True,
                check=False,
            )
            if res.returncode != 0 or not (res.stdout or "").strip():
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

    @classmethod
    def resolveExportPaths(
        cls,
        uid: str,
        local_mounts: Sequence[Mapping[str, Any]],
        shared_subdirs: Optional[Sequence[str]] = None,
    ) -> List[str]:
        """Return deduplicated safe NFS export paths excluding /home/metaclaw."""
        candidates: List[str] = []
        if uid != "peridot":
            raw_shared = (
                shared_subdirs
                if shared_subdirs is not None
                else cls.DEFAULT_SHARED_SUBDIRS
            )
            for item in raw_shared:
                norm = str(item or "").rstrip("/")
                if not norm or norm in cls.FORBIDDEN_EXPORT_PATHS:
                    continue
                parts = Path(norm).parts
                if ".ssh" in parts or "secrets" in parts or ".config" in parts:
                    continue
                candidates.append(norm)
        for mount_cfg in local_mounts:
            mp = str(mount_cfg.get("mountpoint") or "").rstrip("/")
            if mp.startswith("/mnt/cluster/ext/"):
                candidates.append(mp)
        return list(dict.fromkeys(candidates))

    @classmethod
    def buildExportsLines(
        cls, export_paths: Sequence[str], allowed_ips: Sequence[str]
    ) -> List[str]:
        """Render /etc/exports lines scoped strictly to /32 peer IPv4 hosts."""
        clean_ips: List[str] = []
        for raw in allowed_ips:
            ip_val = cls._normalizeIpv4(raw)
            if ip_val and ip_val not in clean_ips:
                clean_ips.append(ip_val)
        if not clean_ips:
            return []
        lines: List[str] = []
        fsid = 1
        for exp_path in export_paths:
            norm = str(exp_path or "").rstrip("/")
            if not norm or norm in cls.FORBIDDEN_EXPORT_PATHS:
                continue
            for ip_val in clean_ips:
                lines.append(f"{norm} {ip_val}/32({cls.EXPORT_OPTS_TPL}{fsid})")
            fsid += 1
        return lines

    def mountDrive(
        self, mount_cfg: Mapping[str, Any], uuid_to_dev: Mapping[str, str]
    ) -> bool:
        """Mount one local drive without recursive chmod 0777 or chown -R."""
        mp = str(mount_cfg.get("mountpoint") or "")
        uuid = str(mount_cfg.get("uuid") or "")
        fstype = str(mount_cfg.get("fstype") or "")
        if not mp or not uuid or mp == "/":
            return False

        is_mounted = self._ismount(mp)
        if is_mounted and fstype in self.DOS_FSTYPES:
            needs_remount = self._stat_uid(mp) != 1000
            if fstype == "exfat" and not needs_remount:
                chk = self._runner(
                    ["mount"], capture_output=True, text=True, check=False
                )
                needs_remount = any(
                    f"on {mp} type" in ln and "fuseblk" not in ln
                    for ln in (chk.stdout or "").splitlines()
                )
            if needs_remount:
                self._log(f"DIAGNOSTIC: Remounting {mp} for FUSE/uid=1000...")
                self._runner(["sudo", "umount", mp], check=False)
                is_mounted = False

        if is_mounted:
            return True

        self._runner(["sudo", "mkdir", "-p", mp], check=False)
        self._runner(["sudo", "chown", "1000:1000", mp], check=False)
        self._runner(["sudo", "chmod", "0755", mp], check=False)

        dev_path = uuid_to_dev.get(uuid.upper())
        if not dev_path:
            res_bl = self._runner(
                ["blkid", "-U", uuid], capture_output=True, text=True, check=False
            )
            dev_path = (
                (res_bl.stdout or "").strip()
                if res_bl.returncode == 0
                else f"UUID={uuid}"
            )

        if fstype == "exfat":
            cmd = ["sudo", "mount.exfat-fuse", "-o", self.FUSE_OPTS, dev_path, mp]
        else:
            cmd = ["sudo", "mount"]
            if fstype:
                cmd.extend(["-t", fstype])
            if fstype in self.DOS_FSTYPES:
                cmd.extend(["-o", self.FUSE_OPTS])
            cmd.extend([f"UUID={uuid}", mp])

        res = self._runner(cmd, check=False, capture_output=True, text=True)
        if res.returncode != 0:
            err = (res.stderr or "").strip()
            self._log(f"DIAGNOSTIC: Failed to mount UUID {uuid} to {mp}: {err}")
            return False
        self._log(f"Mounted local physical drive: {uuid} to {mp}")
        return True

    def applyNfsExports(self, export_lines: Sequence[str]) -> bool:
        """Install /etc/exports.d/metaclaw.exports and reload via exportfs -ra."""
        with tempfile.NamedTemporaryFile(
            "w", prefix="metaclaw_exports_", suffix=".exports", delete=False,
            encoding="utf-8",
        ) as handle:
            tmp_path = Path(handle.name)
            payload = ("\n".join(export_lines) + "\n") if export_lines else ""
            handle.write(payload)
        try:
            self._runner(["sudo", "mkdir", "-p", "/etc/exports.d"], check=False)
            self._runner(
                ["sudo", "mv", str(tmp_path), "/etc/exports.d/metaclaw.exports"],
                check=True,
            )
            if self._which("systemctl"):
                self._runner(
                    ["sudo", "systemctl", "start", "nfs-kernel-server"],
                    check=False,
                    stderr=subprocess.DEVNULL,
                )
            if self._which("exportfs"):
                res = self._runner(
                    ["sudo", "exportfs", "-ra"],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if res.returncode != 0:
                    self._log(f"DIAGNOSTIC: exportfs failed: {(res.stderr or '').strip()}")
                    return False
            self._log("NFS exports reloaded successfully.")
            return True
        except Exception as exc:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            self._log(f"DIAGNOSTIC: Failed to configure NFS exports: {exc}")
            return False

    def buildAutofsLines(
        self,
        my_device: Device,
        all_devices: Mapping[str, Device],
        attached_uuids: Set[str],
        profile_ips: Mapping[str, str],
        shared_subdirs: Optional[Sequence[str]] = None,
    ) -> List[str]:
        """Build hard NFSv4 AutoFS direct-map entries for shared subdirs and SSDs."""
        my_dac_ip = my_device.data.get("dac_ip")
        all_nodes = [
            d for d in all_devices.values() if d.device_type in ("node", "compute_node")
        ]
        safe_shared = self.resolveExportPaths(
            my_device.uid, (), shared_subdirs=shared_subdirs
        )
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
                if not target_ip:
                    continue
                for exp_path in safe_shared:
                    leaf = Path(exp_path).name
                    remote_mp = f"/mnt/cluster/{uid}/{leaf}"
                    self._runner(["sudo", "mkdir", "-p", remote_mp], check=False)
                    self._runner(["sudo", "chown", "1000:1000", remote_mp], check=False)
                    lines.append(f"{remote_mp} {self.NFS_MOUNT_OPTS} {target_ip}:{exp_path}")
            elif dev.device_type == "ssd":
                dev_mounts = dev.mounts()
                if any(str(m.get("uuid") or "") in attached_uuids for m in dev_mounts):
                    continue
                for m_cfg in dev_mounts:
                    mp = str(m_cfg.get("mountpoint") or "").rstrip("/")
                    if not mp.startswith("/mnt/cluster/ext/"):
                        continue
                    self._runner(["sudo", "mkdir", "-p", mp], check=False)
                    self._runner(["sudo", "chown", "1000:1000", mp], check=False)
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
                        lines.append(f"{mp} {self.NFS_MOUNT_OPTS} {','.join(locs)}:{mp}")
        return lines

    def _prepareLinuxStorage(self, uid: str) -> None:
        """Install missing NFS/AutoFS packages and prepare /mnt/cluster/ext."""
        if self._os_name == "Linux":
            missing: List[str] = []
            if not self._which("exportfs"):
                missing.append("nfs-kernel-server")
            if not self._which("automount"):
                missing.extend(["autofs", "nfs-common"])
            if not self._which("mount.exfat-fuse"):
                missing.append("exfat-fuse")
            if missing:
                env = {**dict(self.environ), "DEBIAN_FRONTEND": "noninteractive"}
                self._runner(
                    ["sudo", "-E", "apt-get", "update"],
                    env=env, check=False, stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                self._runner(
                    ["sudo", "-E", "apt-get", "install", "-y", *missing],
                    env=env, check=False,
                )
            for svc in ("autofs", "nfs-kernel-server"):
                self._runner(
                    ["sudo", "systemctl", "stop", svc],
                    check=False, stderr=subprocess.DEVNULL,
                )
        legacy_link = f"/mnt/cluster/{uid}"
        if os.path.islink(legacy_link):
            self._runner(["sudo", "rm", "-f", legacy_link], check=False)
        self._runner(["sudo", "mkdir", "-p", "/mnt/cluster/ext"], check=False)

    def _configureDacInterface(self, my_dac_ip: Optional[str]) -> None:
        """Assign static /24 DAC IP via Netplan when a high-speed NIC exists."""
        if not my_dac_ip or self._os_name != "Linux":
            return
        best_iface = self.detectDacIface()
        if not best_iface:
            return
        chk = self._runner(
            ["ip", "addr", "show", best_iface],
            capture_output=True, text=True, check=False,
        )
        if my_dac_ip in (chk.stdout or ""):
            return
        if self._which("nmcli"):
            self._runner(
                ["sudo", "nmcli", "dev", "set", best_iface, "managed", "no"],
                check=False, stderr=subprocess.DEVNULL,
            )
        yaml_txt = (
            "network:\n  version: 2\n  ethernets:\n"
            f"    {best_iface}:\n      addresses: [{my_dac_ip}/24]\n"
            "      dhcp4: false\n      dhcp6: false\n      optional: true\n"
        )
        etc_yaml = f"/etc/netplan/99-dac-{best_iface}.yaml"
        with tempfile.NamedTemporaryFile(
            "w", prefix="99-dac-", suffix=".yaml", delete=False, encoding="utf-8"
        ) as handle:
            tmp_yaml = Path(handle.name)
            handle.write(yaml_txt)
        try:
            self._runner(["sudo", "mv", str(tmp_yaml), etc_yaml], check=True)
            self._runner(["sudo", "chmod", "600", etc_yaml], check=True)
            self._runner(["sudo", "netplan", "apply"], check=True)
        except Exception as exc:
            if tmp_yaml.exists():
                tmp_yaml.unlink(missing_ok=True)
            self._log(f"DIAGNOSTIC: Failed to apply netplan configuration: {exc}")

    def _applyAutofsMaps(self, autofs_lines: Sequence[str]) -> bool:
        """Install /etc/auto.metaclaw.direct and restart autofs service."""
        with tempfile.NamedTemporaryFile(
            "w", prefix="auto_metaclaw_", delete=False, encoding="utf-8"
        ) as h_dir:
            tmp_direct = Path(h_dir.name)
            h_dir.write("\n".join(autofs_lines) + "\n")
        with tempfile.NamedTemporaryFile(
            "w", prefix="metaclaw_autofs_", delete=False, encoding="utf-8"
        ) as h_mas:
            tmp_master = Path(h_mas.name)
            h_mas.write("/- /etc/auto.metaclaw.direct --timeout=0\n")
        try:
            self._runner(
                ["sudo", "mv", str(tmp_direct), "/etc/auto.metaclaw.direct"], check=True
            )
            self._runner(["sudo", "mkdir", "-p", "/etc/auto.master.d"], check=False)
            self._runner(
                ["sudo", "mv", str(tmp_master), "/etc/auto.master.d/metaclaw.autofs"],
                check=True,
            )
            if self._which("systemctl"):
                res = self._runner(
                    ["sudo", "systemctl", "restart", "autofs"],
                    capture_output=True, text=True, check=False,
                )
                return res.returncode == 0
            return True
        except Exception as exc:
            for p_tmp in (tmp_direct, tmp_master):
                if p_tmp.exists():
                    p_tmp.unlink(missing_ok=True)
            self._log(f"DIAGNOSTIC: Failed to configure AutoFS: {exc}")
            return False

    def _allowedClientIps(
        self,
        my_device: Device,
        all_devices: Mapping[str, Device],
        profile_ips: Mapping[str, str],
    ) -> List[str]:
        """Collect deduplicated peer IPv4 addresses from profile.json and DAC."""
        ips: List[str] = []
        my_uid_low = my_device.uid.lower()
        for host, ip_val in profile_ips.items():
            if host != my_uid_low and ip_val not in ips:
                ips.append(ip_val)
        if my_device.data.get("dac_ip"):
            for uid, dev in all_devices.items():
                if uid != my_device.uid and dev.data.get("dac_ip"):
                    dac_val = self._normalizeIpv4(dev.data.get("dac_ip"))
                    if dac_val and dac_val not in ips:
                        ips.append(dac_val)
        return ips

    def setupNode(
        self,
        my_uid: str,
        shared_subdirs: Optional[Sequence[str]] = None,
    ) -> Dict[str, Any]:
        """Execute full ClawDisk mount, /32 NFS export, and AutoFS setup."""
        all_devices = self.registry.loadDevices()
        my_device = next(
            (
                dev for uid, dev in all_devices.items()
                if my_uid.lower() in (uid.lower(), dev.name.lower())
            ),
            None,
        )
        if my_device is None or my_device.device_type not in ("node", "compute_node"):
            self._log(f"Device '{my_uid}' is not a registered compute node. Skipping.")
            return {"ok": False, "skipped": True, "exports": [], "autofs": []}

        my_dac_ip = my_device.data.get("dac_ip")
        self._prepareLinuxStorage(my_device.uid)
        self._configureDacInterface(str(my_dac_ip) if my_dac_ip else None)

        attached_uuids, uuid_to_dev = self.scanLsblkUuids()
        local_mounts: List[Dict[str, Any]] = list(my_device.mounts())
        for dev in all_devices.values():
            if dev.device_type == "ssd":
                for m_cfg in dev.mounts():
                    if str(m_cfg.get("uuid") or "") in attached_uuids and m_cfg.get(
                        "mountpoint"
                    ):
                        local_mounts.append(m_cfg)

        for m_cfg in local_mounts:
            self.mountDrive(m_cfg, uuid_to_dev)

        profile_ips = self.loadProfileIps()
        export_paths = self.resolveExportPaths(
            my_device.uid, local_mounts, shared_subdirs=shared_subdirs
        )
        for exp_path in export_paths:
            if not exp_path.startswith("/mnt/cluster/ext/"):
                self._runner(["sudo", "mkdir", "-p", exp_path], check=False)
                self._runner(["sudo", "chown", "1000:1000", exp_path], check=False)
                self._runner(["sudo", "chmod", "0755", exp_path], check=False)
        allowed_ips = self._allowedClientIps(my_device, all_devices, profile_ips)
        export_lines = self.buildExportsLines(export_paths, allowed_ips)
        exports_ok = self.applyNfsExports(export_lines)

        autofs_lines = self.buildAutofsLines(
            my_device, all_devices, attached_uuids, profile_ips,
            shared_subdirs=shared_subdirs,
        )
        autofs_ok = self._applyAutofsMaps(autofs_lines)
        return {
            "ok": exports_ok and autofs_ok,
            "skipped": False,
            "exports": export_lines,
            "autofs": autofs_lines,
        }
