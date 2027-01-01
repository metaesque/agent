"""Zero-CWD transactional farm uv, bashrc, and workspace venv bootstrapper."""

import getpass
import io
import os
from pathlib import Path
import shlex
import socket
import subprocess
import sys
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, TextIO

from mxy.core import log, platform  # AtomicUtf8Io, ProgressColumn, TextTable

from .ClusterRepoPlan import ClusterRepoPlan
from .HostPaths import HostPaths

SubprocessRunner = Callable[[Sequence[str], int], subprocess.CompletedProcess[str]]


class FarmEnvBootstrapper:
    """Bootstraps uv, ~/.bashrc METAXY_ROOT init, and venvs across farm nodes."""

    RECORD_PREFIX: str = "MXY_BOOT|"
    DEFAULT_REMOTE_ROOT: str = "$HOME/workspace/src/projects"
    BLOCK_START: str = "# >>> mxy-farm-env >>>"
    BLOCK_END: str = "# <<< mxy-farm-env <<<"
    LEGACY_PATTERN: str = "source bin/.venv/bin/activate"

    def __init__(
        self,
        agent_root: Optional[str | Path] = None,
        hostname: Optional[str] = None,
        home_dir: Optional[str | Path] = None,
        environ: Optional[Mapping[str, str]] = None,
        runner: Optional[SubprocessRunner] = None,
        stream: Optional[TextIO] = None,
    ) -> None:
        """Bind agent root, host identity, output stream, and subprocess seam."""
        self.environ: Mapping[str, str] = (
            environ if environ is not None else os.environ
        )
        self.agent_root: Path = (
            Path(agent_root).expanduser().resolve()
            if agent_root is not None
            else HostPaths.inferAgentRoot(environ=self.environ)
        )
        self.hostname: str = hostname or socket.gethostname()
        self.home_dir: Path = (
            Path(home_dir).expanduser().resolve()
            if home_dir is not None
            else Path.home().resolve()
        )
        self._runner: SubprocessRunner = runner or self._defaultRun
        self._stream: TextIO = stream if stream is not None else sys.stdout

    @staticmethod
    def _defaultRun(
        cmd: Sequence[str], timeout_sec: int
    ) -> subprocess.CompletedProcess[str]:
        """Run cmd without a shell and capture UTF-8 stdout/stderr safely."""
        try:
            return subprocess.run(
                list(cmd),
                capture_output=True,
                text=True,
                timeout=timeout_sec,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return subprocess.CompletedProcess(
                list(cmd), 124, "", f"Timed out after {timeout_sec}s"
            )
        except OSError as exc:
            return subprocess.CompletedProcess(list(cmd), 127, "", str(exc))

    def _defaultUser(self) -> str:
        """Resolve SSH username from environment or OS account database."""
        env_user = str(self.environ.get("USER") or "").strip()
        return env_user if env_user else getpass.getuser()

    def _isLocalHost(self, node_hostname: str) -> bool:
        """Match short or FQDN node hostnames against local machine hostname."""
        clean_node = str(node_hostname or "").strip().lower()
        clean_self = str(self.hostname or "").strip().lower()
        if not clean_node or not clean_self:
            return False
        return (
            clean_node == clean_self
            or clean_node.split(".", 1)[0] == clean_self.split(".", 1)[0]
        )

    def resolveSshKey(self) -> Optional[str]:
        """Return optional deployment SSH private key path when present on disk."""
        explicit = str(self.environ.get("METACLAW_SSH_KEY") or "").strip()
        if explicit:
            exp_path = Path(explicit).expanduser().resolve()
            return str(exp_path) if exp_path.is_file() else None
        key_path = self.home_dir / ".ssh" / "id_ed25519_metaesque"
        return str(key_path) if key_path.is_file() else None

    def loadProfile(
        self, profile_path: Optional[str | Path] = None
    ) -> Dict[str, Any]:
        """Read and validate cluster profile dictionary from state or legacy."""
        prof_file = HostPaths.resolveProfilePath(
            self.agent_root, profile_path=profile_path, environ=self.environ
        )
        if not prof_file.is_file():
            raise FileNotFoundError(
                f"profile.json not found at {prof_file}. Run make setup first."
            )
        loaded = platform.AtomicUtf8Io.readJson(prof_file, default={})
        if not isinstance(loaded, dict):
            raise ValueError(f"Invalid JSON object in {prof_file}.")
        return loaded

    @staticmethod
    def filterNodes(
        nodes: Sequence[Mapping[str, Any]],
        selected: Optional[Sequence[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Filter cluster nodes by optional case-insensitive short hostname."""
        if not selected:
            return [dict(n) for n in nodes]
        wanted = {s.strip().lower().split(".", 1)[0] for s in selected if s.strip()}
        if not wanted:
            return [dict(n) for n in nodes]
        out: List[Dict[str, Any]] = []
        for node in nodes:
            host = str(node.get("hostname") or "").strip().lower()
            if host and (host in wanted or host.split(".", 1)[0] in wanted):
                out.append(dict(node))
        return out

    @classmethod
    def _uvStepScript(cls, apply: bool) -> str:
        """Build POSIX sh snippet verifying or installing uv on target node."""
        detect = (
            'export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"; '
            'if command -v uv >/dev/null 2>&1; then UV_ST="present"; '
        )
        if not apply:
            return detect + 'else UV_ST="missing"; fi'
        return (
            detect
            + 'else if curl -LsSf https://astral.sh/uv/install.sh | sh >/dev/null 2>&1 '
            '&& command -v uv >/dev/null 2>&1; then UV_ST="installed"; '
            'else UV_ST="install_err"; fi; fi'
        )

    @classmethod
    def _bashrcStepScript(cls, apply: bool) -> str:
        """Build POSIX sh snippet migrating ~/.bashrc with one-time backup."""
        start_q = shlex.quote(cls.BLOCK_START)
        end_q = shlex.quote(cls.BLOCK_END)
        leg_q = shlex.quote(cls.LEGACY_PATTERN)
        env_q = shlex.quote("config/shell/metaxy_env.sh")
        auto_q = shlex.quote("export MXY_AUTO_ACTIVATE=1")
        if not apply:
            return (
                'RC="$HOME/.bashrc"; BAK="$HOME/.bashrc.pre-mxy"; '
                'if [ -f "$BAK" ]; then BAK_ST="exists"; '
                'elif [ -f "$RC" ]; then BAK_ST="would_bak"; '
                'else BAK_ST="none"; fi; '
                f'if [ -f "$RC" ] && (grep -Fq {leg_q} "$RC" '
                f'|| grep -Fq {env_q} "$RC"); then '
                'RC_ST="has_legacy"; '
                f'elif [ -f "$RC" ] && grep -Fq {start_q} "$RC" '
                f'&& grep -Fq {auto_q} "$RC"; then '
                'RC_ST="managed"; else RC_ST="needs_init"; fi'
            )
        awk_prog = (
            f"/{cls.BLOCK_START}/{{skip=1;next}} "
            f"/{cls.BLOCK_END}/{{skip=0;next}} "
            "index($0, leg)>0 || index($0, lenv)>0{next} !skip{print}"
        )
        return (
            'RC="$HOME/.bashrc"; BAK="$HOME/.bashrc.pre-mxy"; '
            'if [ -f "$BAK" ]; then BAK_ST="exists"; '
            'elif [ -f "$RC" ]; then cp -p "$RC" "$BAK" && BAK_ST="created" '
            '|| BAK_ST="bak_err"; else BAK_ST="none"; fi; '
            'TMP_RC="${RC}.mxy.tmp.$$"; '
            'if [ -f "$RC" ]; then '
            f"awk -v leg={leg_q} -v lenv={env_q} "
            f'{shlex.quote(awk_prog)} "$RC" > "$TMP_RC"; '
            'else : > "$TMP_RC"; fi; '
            'if [ -s "$TMP_RC" ]; then printf "\\n" >> "$TMP_RC"; fi; '
            f"printf '%s\\nexport METAXY_ROOT=\"%s\"\\n"
            "export MXY_AUTO_ACTIVATE=1\\n"
            '[ -f "$METAXY_ROOT/config/init.sh" ] && '
            '. "$METAXY_ROOT/config/init.sh"\\n%s\\n\' '
            f'{start_q} "$METAXY_ROOT" {end_q} >> "$TMP_RC" && '
            'mv "$TMP_RC" "$RC" && RC_ST="migrated" || '
            '{ rm -f "$TMP_RC"; RC_ST="rc_err"; }'
        )

    @classmethod
    def _envStepScript(cls, apply: bool) -> str:
        """Build POSIX sh snippet running remote make install-env && check-env."""
        if not apply:
            return (
                'if [ -f "$METAXY_ROOT/Makefile" ] && '
                '[ -f "$METAXY_ROOT/config/init.sh" ]; then '
                'ENV_ST="ready"; else ENV_ST="missing_root"; fi; '
                'ACTION="dry_run"'
            )
        return (
            'if [ "$UV_ST" = "install_err" ] || [ "$RC_ST" = "rc_err" ] '
            '|| [ "$BAK_ST" = "bak_err" ]; then '
            'ENV_ST="skipped"; ACTION="err"; '
            'elif [ ! -f "$METAXY_ROOT/Makefile" ]; then '
            'ENV_ST="no_makefile"; ACTION="err"; '
            'else [ -f "$METAXY_ROOT/config/init.sh" ] && '
            '. "$METAXY_ROOT/config/init.sh" >/dev/null 2>&1 || true; '
            'if ! make -C "$METAXY_ROOT" install-env; then '
            'ENV_ST="install_err"; ACTION="err"; '
            'elif "$METAXY_ROOT/.venv/bin/python3" '
            '"$METAXY_ROOT/core/bin/install_workspace_env.py" '
            '--check --require-venv --no-node-check; then '
            'ENV_ST="ok"; ACTION="applied"; '
            'else ENV_ST="check_err"; ACTION="err"; fi; fi'
        )

    @classmethod
    def buildRemoteScript(
        cls,
        node_name: str,
        apply: bool = False,
        metaxy_root_expr: Optional[str] = None,
    ) -> str:
        """Build self-contained POSIX sh bootstrap script emitting MXY_BOOT."""
        node_q = shlex.quote(node_name)
        raw_root = str(metaxy_root_expr or "").strip()
        if raw_root:
            root_assign = f'METAXY_ROOT={shlex.quote(raw_root)}'
        else:
            root_assign = f'METAXY_ROOT="{cls.DEFAULT_REMOTE_ROOT}"'
        uv_step = cls._uvStepScript(apply=apply)
        rc_step = cls._bashrcStepScript(apply=apply)
        env_step = cls._envStepScript(apply=apply)
        emit = (
            f"printf '{cls.RECORD_PREFIX}%s|%s|%s|%s|%s|%s\\n' "
            f'{node_q} "$UV_ST" "$RC_ST" "$BAK_ST" "$ENV_ST" "$ACTION"'
        )
        return f"{root_assign}; export METAXY_ROOT; {uv_step}; {rc_step}; {env_step}; {emit}"

    @classmethod
    def parseTelemetry(
        cls, node_name: str, stdout_text: str
    ) -> Optional[Dict[str, str]]:
        """Parse trailing MXY_BOOT telemetry record from remote shell stdout."""
        record: Optional[Dict[str, str]] = None
        for raw_line in (stdout_text or "").splitlines():
            line = raw_line.strip()
            if not line.startswith(cls.RECORD_PREFIX):
                continue
            fields = line[len(cls.RECORD_PREFIX) :].split("|")
            if len(fields) != 6:
                continue
            rec_node, uv_st, rc_st, bak_st, env_st, action = fields
            record = {
                "node": rec_node or node_name,
                "uv": uv_st,
                "bashrc": rc_st,
                "backup": bak_st,
                "env": env_st,
                "action": action,
            }
        return record

    def bootstrapNode(
        self,
        node: Mapping[str, Any],
        apply: bool = False,
        ssh_key: Optional[str] = None,
        metaxy_root_expr: Optional[str] = None,
        verbose: bool = False,
    ) -> Dict[str, Any]:
        """Execute dry-run audit or transactional bootstrap on one cluster node."""
        node_name = str(node.get("hostname") or "unknown")
        is_local = self._isLocalHost(node_name)
        ip_addr = str((node.get("hardware") or {}).get("ip_address") or "").strip()
        user = str(node.get("ssh_user") or self._defaultUser()).strip()
        if not is_local and not ip_addr:
            return {
                "node": node_name,
                "ok": False,
                "uv": "-",
                "bashrc": "-",
                "backup": "-",
                "env": "-",
                "state": "NO_IP",
                "error": f"missing hardware.ip_address for {node_name}",
            }
        local_expr = (
            metaxy_root_expr
            if metaxy_root_expr
            else (
                str(HostPaths.resolveProjectsDir(self.agent_root, environ=self.environ))
                if is_local
                else None
            )
        )
        script = self.buildRemoteScript(
            node_name, apply=apply, metaxy_root_expr=local_expr
        )
        cmd = (
            ["sh", "-c", script]
            if is_local
            else [*ClusterRepoPlan.sshBaseCmd(user, ip_addr, ssh_key), script]
        )
        res = self._runner(cmd, 300 if apply else 30)
        if verbose:
            self._stream.write(f"\n[{node_name}] rc={res.returncode}\n")
            if res.stdout.strip():
                self._stream.write(res.stdout)
            if res.stderr.strip():
                self._stream.write(res.stderr + "\n")
        rec = self.parseTelemetry(node_name, res.stdout)
        if res.returncode != 0 or rec is None:
            err = (res.stderr or res.stdout or "").strip() or f"rc={res.returncode}"
            return {
                "node": node_name,
                "ok": False,
                "uv": "-",
                "bashrc": "-",
                "backup": "-",
                "env": "-",
                "state": "SSH_ERR",
                "error": f"SSH/bootstrap failed on {node_name} ({err})",
            }
        act = rec["action"]
        if apply:
            ok = act == "applied"
            state = "APPLIED" if ok else "APPLY_ERR"
            err_lines = (res.stderr or "").strip().splitlines()
            hint = f": {err_lines[-1]}" if err_lines else ""
            error = "" if ok else f"apply failed on {node_name} (env={rec['env']}){hint}"
        else:
            ok = act == "dry_run" and rec["env"] == "ready"
            state = "DRY_OK" if ok else "DRY_WARN"
            error = "" if ok else f"missing METAXY_ROOT on {node_name}"
        return {
            "node": node_name,
            "ok": ok,
            "uv": rec["uv"],
            "bashrc": rec["bashrc"],
            "backup": rec["backup"],
            "env": rec["env"],
            "state": state,
            "error": error,
        }

    @classmethod
    def renderSummaryTable(
        cls,
        report: Mapping[str, Any],
        title: str = "Meta(Agent) Farm Environment Bootstrap",
    ) -> str:
        """Render aligned 80-column TextTable summarizing bootstrap outcomes."""
        cols = [
            log.ProgressColumn("node", label="NODE", width=12, align="left"),
            log.ProgressColumn("uv", label="UV", width=10, align="left"),
            log.ProgressColumn("bashrc", label="BASHRC", width=12, align="left"),
            log.ProgressColumn("backup", label="BACKUP", width=12, align="left"),
            log.ProgressColumn("env", label="ENV", width=10, align="left"),
            log.ProgressColumn("state", label="STATE", width=14, align="left"),
        ]
        rows = list(report.get("rows") or []) or [
            {
                "node": "-",
                "uv": "-",
                "bashrc": "-",
                "backup": "-",
                "env": "-",
                "state": "NO_NODES",
            }
        ]
        buf = io.StringIO()
        log.TextTable(cols, title=title, sep="  ", stream=buf).writeRows(rows)
        if report.get("ok"):
            mode_lbl = "apply" if report.get("apply") else "dry-run"
            buf.write(f"[OK] Farm environment bootstrap ({mode_lbl}) succeeded.\n")
        else:
            errs = "; ".join(report.get("errors") or ["bootstrap failed"])
            buf.write(f"[FAIL] Farm environment bootstrap failed: {errs}\n")
        return buf.getvalue()

    def bootstrapCluster(
        self,
        profile_path: Optional[str | Path] = None,
        apply: bool = False,
        nodes_filter: Optional[Sequence[str]] = None,
        metaxy_root_expr: Optional[str] = None,
        verbose: bool = False,
    ) -> Dict[str, Any]:
        """Run dry-run audit or transactional bootstrap across cluster nodes."""
        all_nodes = list(self.loadProfile(profile_path).get("nodes") or [])
        target_nodes = self.filterNodes(all_nodes, selected=nodes_filter)
        ssh_key = self.resolveSshKey()
        rows = [
            self.bootstrapNode(
                node,
                apply=apply,
                ssh_key=ssh_key,
                metaxy_root_expr=metaxy_root_expr,
                verbose=verbose,
            )
            for node in target_nodes
        ]
        errors = [r["error"] for r in rows if not r["ok"] and r.get("error")]
        ok = bool(rows) and not errors
        if not rows:
            errors.append("no matching cluster nodes selected")
        mode_lbl = "apply" if apply else "dry-run"
        report = {
            "ok": ok,
            "apply": apply,
            "errors": errors,
            "rows": rows,
        }
        rendered = self.renderSummaryTable(
            report, title=f"Meta(Agent) Farm Environment Bootstrap ({mode_lbl})"
        )
        self._stream.write(rendered)
        self._stream.flush()
        return {**report, "table": rendered}
