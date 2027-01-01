"""Dual-mode OpenClaw Control UI launcher with Tier-2 farm tunnel fallback."""

import json
import os
from pathlib import Path
import socket
import subprocess
from typing import Any, Callable, Dict, Mapping, Optional, Tuple
import webbrowser

from mxy.agent import core  # ClusterRepoPlan, HostPaths, SecretStore

ScriptRunner = Callable[..., Any]
PortProbe = Callable[[int], bool]
BrowserOpener = Callable[[str], bool]
HostnameFn = Callable[[], str]


class GuiLauncher:
    """Resolves local vs. farm control hosts, tokens, and SSH tunnels for GUI."""

    DEFAULT_PORT: int = 18789
    FALLBACK_LOCAL_PORT: int = 18790
    DEFAULT_SSH_USER: str = "metaclaw"
    DEFAULT_FARM_IP: str = "100.123.133.121"
    FARM_SCOPE: str = "farm"
    FARM_PROFILE_NAME: str = "farm_profile.json"
    PLACEHOLDER_PREFIX: str = "change_me_to_"
    LOOPBACK_HOSTS: Tuple[str, ...] = ("127.0.0.1", "localhost", "0.0.0.0", "::1")

    def __init__(
        self,
        agent_root: Optional[str | Path] = None,
        environ: Optional[Mapping[str, str]] = None,
        secrets_dir: Optional[str | Path] = None,
        script_runner: Optional[ScriptRunner] = None,
        port_probe: Optional[PortProbe] = None,
        browser_opener: Optional[BrowserOpener] = None,
        hostname_fn: Optional[HostnameFn] = None,
    ) -> None:
        """Bind agent root, secret store, and injectable network/UI seams."""
        self.environ: Mapping[str, str] = (
            environ if environ is not None else os.environ
        )
        self.agent_root: Path = (
            Path(agent_root).expanduser().resolve()
            if agent_root is not None
            else core.HostPaths.inferAgentRoot(environ=self.environ)
        )
        self.secret_store: core.SecretStore = core.SecretStore(
            agent_root=self.agent_root,
            secrets_dir=secrets_dir,
            environ=self.environ,
        )
        self._script_runner: ScriptRunner = script_runner or subprocess.run
        self._port_probe: PortProbe = port_probe or self.isLoopbackOpen
        self._browser_opener: BrowserOpener = browser_opener or webbrowser.open
        self._hostname_fn: HostnameFn = hostname_fn or socket.gethostname

    @staticmethod
    def isLoopbackOpen(port: int) -> bool:
        """Return True when 127.0.0.1:port accepts a TCP connection."""
        try:
            with socket.create_connection(("127.0.0.1", int(port)), timeout=0.4):
                return True
        except OSError:
            return False

    @classmethod
    def _isLoopbackHost(cls, value: str) -> bool:
        """Return True when host string targets a local loopback address."""
        return str(value or "").strip().lower() in cls.LOOPBACK_HOSTS

    @classmethod
    def _isLocalTierProfile(cls, state_dir: Path) -> bool:
        """Return True when state/agent/profile.json is a local Tier-0/1 profile."""
        prof_path = state_dir / "profile.json"
        if not prof_path.is_file():
            return False
        try:
            data = json.loads(prof_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False
        if not isinstance(data, Mapping):
            return False
        raw_tier = data.get("tier")
        if raw_tier is None:
            raw_tier = data.get("cluster_tier")
        if raw_tier is not None:
            tier_str = str(raw_tier).strip().lower()
            if tier_str in ("0", "1", "tier0", "tier1", "tier-0", "tier-1", "local"):
                return True
        nodes = data.get("nodes")
        if isinstance(nodes, list):
            if len(nodes) <= 1:
                return True
            ctrl = next(
                (
                    n
                    for n in nodes
                    if isinstance(n, Mapping) and "control" in (n.get("planes") or ())
                ),
                None,
            )
            if isinstance(ctrl, Mapping):
                c_ip = str((ctrl.get("hardware") or {}).get("ip_address") or "").strip()
                if c_ip and cls._isLoopbackHost(c_ip):
                    return True
        return False

    @classmethod
    def _readProfileControlNode(cls, prof_path: Path) -> Tuple[str, str]:
        """Extract (short_hostname, ip_address) for the control/gateway node."""
        if not prof_path.is_file():
            return "", ""
        try:
            data = json.loads(prof_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return "", ""
        if not isinstance(data, Mapping):
            return "", ""
        nodes = [n for n in (data.get("nodes") or ()) if isinstance(n, Mapping)]
        for plane in ("control", "gateway"):
            for node in nodes:
                if plane not in (node.get("planes") or ()):
                    continue
                host = str(node.get("hostname") or "").split(".", 1)[0].lower()
                ip_val = str((node.get("hardware") or {}).get("ip_address") or "").strip()
                return host, ip_val
        for top_key in ("ACTIVE_GATEWAY_HOST", "control_ip", "ACTIVE_PROXY_HOST"):
            val = str(data.get(top_key) or "").strip()
            if val and not cls._isLoopbackHost(val):
                return "", val
        return "", ""

    def _loadFarmScope(self) -> Dict[str, str]:
        """Load non-placeholder key-value entries from SecretStore secrets/farm.json."""
        farm_file = Path(self.secret_store.secrets_dir) / f"{self.FARM_SCOPE}.json"
        if not farm_file.is_file():
            return {}
        try:
            parsed = json.loads(farm_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        if not isinstance(parsed, Mapping):
            return {}
        cleaned: Dict[str, str] = {}
        for k, v in parsed.items():
            ck = str(k or "").strip()
            cv = str(v or "").strip()
            if ck and cv and not cv.startswith(self.PLACEHOLDER_PREFIX):
                cleaned[ck] = cv
        return cleaned

    def _resolveFarmControlIp(self, state_dir: Path) -> Tuple[str, str]:
        """Resolve remote Tier-2 control IP from farm SecretStore or farm_profile."""
        farm_sec = self._loadFarmScope()
        for key in (
            "ACTIVE_GATEWAY_HOST",
            "CONTROL_HOST",
            "FARM_CONTROL_HOST",
            "ACTIVE_PROXY_HOST",
        ):
            val = str(farm_sec.get(key) or "").strip()
            if val and not self._isLoopbackHost(val):
                return val, f"secret:farm:{key}"
        _host, farm_ip = self._readProfileControlNode(state_dir / self.FARM_PROFILE_NAME)
        if farm_ip and not self._isLoopbackHost(farm_ip):
            return farm_ip, f"state:{self.FARM_PROFILE_NAME}"
        return "", ""

    def _readClusterEnvHost(self, state_dir: Path) -> str:
        """Read non-loopback gateway or proxy host from state/agent/.env.cluster."""
        dns_p = state_dir / ".env.cluster"
        if not dns_p.is_file():
            return ""
        for ln in dns_p.read_text(encoding="utf-8", errors="ignore").splitlines():
            if ln.startswith(("ACTIVE_GATEWAY_HOST=", "ACTIVE_PROXY_HOST=")):
                val = ln.split("=", 1)[1].strip().strip("\"'")
                if val and not self._isLoopbackHost(val):
                    return val
        return ""

    def resolveTarget(
        self,
        explicit_host: Optional[str] = None,
        force_farm: bool = False,
        force_local: bool = False,
    ) -> Tuple[str, bool, str]:
        """Resolve (host_ip, is_local, source) honoring --farm, --local, and Tier-0."""
        if force_farm and force_local:
            raise ValueError("Cannot specify both --farm and --local.")
        if force_local:
            return "127.0.0.1", True, "flag:local"
        if explicit_host:
            clean = explicit_host.strip()
            return clean, self._isLoopbackHost(clean), "flag:host"

        state_dir = core.HostPaths.resolveAgentStateDir(
            self.agent_root, environ=self.environ
        )
        local_short = self._hostname_fn().split(".", 1)[0].lower()
        farm_ip, farm_src = self._resolveFarmControlIp(state_dir)
        if force_farm:
            if farm_ip:
                return farm_ip, False, farm_src
            env_ip = self._readClusterEnvHost(state_dir)
            if env_ip:
                return env_ip, False, "state:.env.cluster"
            return self.DEFAULT_FARM_IP, False, "default:farm"

        if self._isLocalTierProfile(state_dir):
            if farm_ip:
                return farm_ip, False, farm_src
            return "127.0.0.1", True, "profile:local_tier"

        prof_p = core.HostPaths.resolveProfilePath(self.agent_root, environ=self.environ)
        c_host, c_ip = self._readProfileControlNode(prof_p)
        if c_host and c_host == local_short:
            return "127.0.0.1", True, "profile:control_local"
        if c_ip and not self._isLoopbackHost(c_ip):
            return c_ip, False, "profile:control"

        env_ip = self._readClusterEnvHost(state_dir)
        if env_ip:
            return env_ip, False, "state:.env.cluster"
        if farm_ip:
            return farm_ip, False, farm_src
        return self.DEFAULT_FARM_IP, local_short == "control", "default"

    def resolveToken(
        self,
        host_ip: str,
        is_local: bool,
        ssh_user: str = DEFAULT_SSH_USER,
    ) -> str:
        """Read OPENCLAW_GATEWAY_TOKEN locally or from remote control over SSH."""
        if is_local:
            gw_dir = self.agent_root / "services" / "gateways" / "openclaw"
            return str(
                self.secret_store.loadScope(gw_dir).get("OPENCLAW_GATEWAY_TOKEN") or ""
            ).strip()
        py_snip = (
            "python3 -c 'from pathlib import Path; import sys; "
            'r=Path.home()/"workspace/src/projects"; '
            'sys.path[:0]=[str(r/"agent/lib/python"),str(r/"core/lib/python")]; '
            'from mxy.agent import core; a=r/"agent"; '
            's=core.SecretStore(a).loadScope(a/"services/gateways/openclaw"); '
            'print(s.get("OPENCLAW_GATEWAY_TOKEN",""))'
            "'"
        )
        ssh_base = core.ClusterRepoPlan.sshBaseCmd(ssh_user, host_ip)
        res = self._script_runner(
            [*ssh_base, py_snip], capture_output=True, text=True, check=False
        )
        tok = str(getattr(res, "stdout", "") or "").strip()
        if getattr(res, "returncode", 1) == 0 and tok:
            return tok
        return ""

    def ensureTunnel(
        self,
        host_ip: str,
        ssh_user: str = DEFAULT_SSH_USER,
        remote_port: int = DEFAULT_PORT,
    ) -> Tuple[int, bool]:
        """Ensure SSH loopback forward, falling back to 18790 when 18789 is busy."""
        local_port = int(remote_port)
        fallback_used = False
        if local_port == self.DEFAULT_PORT and self._port_probe(local_port):
            local_port = self.FALLBACK_LOCAL_PORT
            fallback_used = True
        if not self._port_probe(local_port):
            tun_cmd = [
                "ssh",
                "-fN",
                "-o",
                "ExitOnForwardFailure=yes",
                *core.ClusterRepoPlan.SSH_OPTS,
                "-L",
                f"{local_port}:127.0.0.1:{int(remote_port)}",
                f"{ssh_user}@{host_ip}",
            ]
            res = self._script_runner(
                tun_cmd, capture_output=True, text=True, check=False
            )
            if getattr(res, "returncode", 1) != 0:
                raise RuntimeError(
                    f"SSH tunnel to {host_ip}:{remote_port} "
                    f"(local {local_port}) failed."
                )
        return local_port, fallback_used

    def launch(
        self,
        explicit_host: Optional[str] = None,
        ssh_user: str = DEFAULT_SSH_USER,
        port: int = DEFAULT_PORT,
        force_farm: bool = False,
        force_local: bool = False,
        no_open: bool = False,
    ) -> Dict[str, Any]:
        """Resolve host, fetch token, establish optional SSH tunnel, and open UI."""
        remote_port = int(port)
        host_ip, is_local, source = self.resolveTarget(
            explicit_host=explicit_host,
            force_farm=force_farm,
            force_local=force_local,
        )
        tok = self.resolveToken(host_ip, is_local=is_local, ssh_user=ssh_user)
        if not tok:
            if is_local:
                raise RuntimeError("OPENCLAW_GATEWAY_TOKEN is empty.")
            raise RuntimeError(f"Unable to read gateway token from {host_ip}.")

        local_port = remote_port
        tunneled = False
        fallback_used = False
        if not is_local:
            local_port, fallback_used = self.ensureTunnel(
                host_ip, ssh_user=ssh_user, remote_port=remote_port
            )
            tunneled = True

        url = f"http://127.0.0.1:{local_port}/#token={tok}"
        opened = False if no_open else bool(self._browser_opener(url))
        return {
            "ok": True,
            "host": host_ip,
            "source": source,
            "port": local_port,
            "local_port": local_port,
            "remote_port": remote_port,
            "tunneled": tunneled,
            "fallback_port_used": fallback_used,
            "opened": opened,
            "url": url,
        }
