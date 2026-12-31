"""Provider-agnostic operational status and log probe for cluster services."""

"""Provider-agnostic operational status and log probe for cluster services."""

from collections import deque
import json
import os
from pathlib import Path
import subprocess
from typing import Any, Callable, Mapping, Optional, Sequence

from mxy.agent import core  # HostPaths

ProbeRunner = Callable[[Sequence[str]], subprocess.CompletedProcess[str]]

ProbeRunner = Callable[[Sequence[str]], subprocess.CompletedProcess[str]]


class ServiceProbe:
    """Inspects operational status and logs for Docker or bare-metal services."""

    def __init__(
        self,
        service_uid: str,
        provider_uid: str,
        is_dockerized: bool = True,
        agent_root: Optional[str | Path] = None,
        log_path: Optional[str | Path] = None,
        pid_path: Optional[str | Path] = None,
        container_name: Optional[str] = None,
        environ: Optional[Mapping[str, str]] = None,
        runner: Optional[ProbeRunner] = None,
    ) -> None:
        """Bind service UID, provider UID, runtime mode, paths, and runner seam."""
        self.environ: Mapping[str, str] = (
            environ if environ is not None else os.environ
        )
        self.service_uid: str = str(service_uid).strip().lower()
        self.provider_uid: str = str(provider_uid).strip().lower()
        self.is_dockerized: bool = bool(is_dockerized)
        self.container_name: str = (
            str(container_name).strip()
            if container_name
            else f"{self.provider_uid}-{self.service_uid}"
        )
        self.agent_root: Path = (
            Path(agent_root).expanduser().resolve()
            if agent_root is not None
            else core.HostPaths.inferAgentRoot(environ=self.environ)
        )
        self._log_path: Optional[Path] = (
            Path(log_path).expanduser().resolve()
            if log_path is not None
            else None
        )
        self._pid_path: Optional[Path] = (
            Path(pid_path).expanduser().resolve()
            if pid_path is not None
            else None
        )
        self._runner: ProbeRunner = runner or self._defaultRun

    @staticmethod
    def _defaultRun(cmd: Sequence[str]) -> subprocess.CompletedProcess[str]:
        """Execute probe subprocess without a shell and capture UTF-8 output."""
        try:
            return subprocess.run(
                list(cmd),
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            return subprocess.CompletedProcess(list(cmd), 127, "", str(exc))

    @classmethod
    def fromProviderSpec(
        cls,
        service_uid: str,
        spec: Mapping[str, Any] | str,
        agent_root: Optional[str | Path] = None,
        environ: Optional[Mapping[str, str]] = None,
        runner: Optional[ProbeRunner] = None,
    ) -> "ServiceProbe":
        """Construct ServiceProbe from a profile.json provider mapping or UID."""
        if isinstance(spec, Mapping):
            provider_uid = str(spec.get("uid") or "")
            metal = bool(spec.get("metal", False))
        else:
            provider_uid = str(spec or "")
            metal = False
        return cls(
            service_uid=service_uid,
            provider_uid=provider_uid,
            is_dockerized=(not metal),
            agent_root=agent_root,
            environ=environ,
            runner=runner,
        )

    def _resolveProviderDir(self) -> Path:
        """Resolve provider directory via active symlink or .service.json uids."""
        services_dir = self.agent_root / "services"
        sym_dir = services_dir / self.service_uid
        if sym_dir.is_symlink():
            resolved = sym_dir.resolve()
            if resolved.is_dir():
                return resolved
        if services_dir.is_dir():
            for folder in sorted(services_dir.iterdir()):
                if not folder.is_dir() or folder.is_symlink():
                    continue
                svc_json = folder / ".service.json"
                if not svc_json.is_file():
                    continue
                try:
                    data = json.loads(svc_json.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
                if (
                    isinstance(data, dict)
                    and str(data.get("uid") or "").strip().lower()
                    == self.service_uid
                ):
                    plural_dir = str(data.get("uids") or folder.name).strip()
                    return services_dir / plural_dir / self.provider_uid
        return services_dir / f"{self.service_uid}s" / self.provider_uid

    def resolveLogPath(self) -> Path:
        """Return bare-metal log path under state/agent with legacy fallback."""
        if self._log_path is not None:
            return self._log_path
        prov_dir = self._resolveProviderDir()
        state_dir = core.HostPaths.resolveTargetStateDir(
            prov_dir, agent_root=self.agent_root, environ=self.environ
        )
        state_log = state_dir / f"{self.provider_uid}.log"
        legacy_log = prov_dir / f"{self.provider_uid}.log"
        if legacy_log.is_file() and not state_log.is_file():
            return legacy_log.resolve()
        return state_log

    def resolvePidPath(self) -> Path:
        """Return bare-metal PID path under state/agent with legacy fallback."""
        if self._pid_path is not None:
            return self._pid_path
        prov_dir = self._resolveProviderDir()
        state_dir = core.HostPaths.resolveTargetStateDir(
            prov_dir, agent_root=self.agent_root, environ=self.environ
        )
        state_pid = state_dir / f".{self.provider_uid}.pid"
        legacy_pid = prov_dir / f".{self.provider_uid}.pid"
        if legacy_pid.is_file() and not state_pid.is_file():
            return legacy_pid.resolve()
        return state_pid

    def _bareStatus(self) -> str:
        """Determine bare-metal process status from PID file or pgrep probe."""
        pid_file = self.resolvePidPath()
        if pid_file.is_file():
            try:
                raw_pid = pid_file.read_text(encoding="utf-8").strip()
                if raw_pid.isdigit():
                    os.kill(int(raw_pid), 0)
                    return "running"
            except ProcessLookupError:
                return "stopped"
            except PermissionError:
                return "running"
            except OSError:
                pass
        res = self._runner(["pgrep", "-x", self.provider_uid])
        if res.returncode == 0 and res.stdout.strip():
            return "running"
        if res.returncode == 1:
            return "stopped"
        return "unknown"

    def status(self) -> str:
        """Return operational status string across Docker or bare-metal runners."""
        if not self.is_dockerized:
            return self._bareStatus()
        res = self._runner(
            [
                "docker",
                "inspect",
                "--format",
                "{{.State.Status}}",
                self.container_name,
            ]
        )
        cleaned = (res.stdout or "").strip().lower()
        return cleaned if (res.returncode == 0 and cleaned) else "unknown"

    def isRunning(self) -> bool:
        """Return True when the underlying container or process is running."""
        return self.status() == "running"

    def _bareLogs(self, tail_lines: int) -> str:
        """Read trailing tail_lines from the bare-metal provider log file."""
        target = self.resolveLogPath()
        if not target.is_file():
            return f"Log file not found for {self.container_name}: {target}"
        try:
            with target.open("r", encoding="utf-8", errors="replace") as handle:
                recent = deque(handle, maxlen=tail_lines)
            return "".join(recent)
        except OSError as exc:
            return f"Error reading log file {target}: {exc}"

    def logs(self, tail: int = 50) -> str:
        """Retrieve the trailing N log lines from Docker or bare-metal log file."""
        limit = max(1, int(tail))
        if not self.is_dockerized:
            return self._bareLogs(limit)
        res = self._runner(
            ["docker", "logs", "--tail", str(limit), self.container_name]
        )
        if res.returncode == 0:
            return (res.stdout or "") + (res.stderr or "")
        detail = (res.stderr or res.stdout or f"rc={res.returncode}").strip()
        return f"Error retrieving Docker logs for {self.container_name}: {detail}"
