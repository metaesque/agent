"""Zero-CWD distributed cluster Git fast-forward sync and SHA parity gate."""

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

from .HostPaths import HostPaths

SubprocessRunner = Callable[[Sequence[str], int], subprocess.CompletedProcess[str]]


class ClusterSyncer:
    """Synchronizes cluster Git worktrees and verifies cross-node SHA parity."""

    REQUIRED_REPOS: tuple[str, ...] = ("metaxy", "agent")
    ALL_REPOS: tuple[str, ...] = ("workspace", "metaxy", "agent")
    GENERATED_UTTERANCES_REL: str = (
        "services/proxies/litellm/utterances-agents.yaml"
    )
    RECORD_PREFIX: str = "MXY_SYNC|"
    SHA_WIDTH: int = 7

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
        """Read and validate cluster profile dictionary from profile.json."""
        prof_file = (
            Path(profile_path).expanduser().resolve()
            if profile_path is not None
            else (self.agent_root / "profile.json")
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
    def _sshBaseCmd(
        user: str, ip_addr: str, ssh_key: Optional[str]
    ) -> List[str]:
        """Build non-interactive OpenSSH command prefix for user@ip_addr."""
        cmd = [
            "ssh",
            "-o",
            "BatchMode=yes",
            "-o",
            "ConnectTimeout=10",
            "-o",
            "StrictHostKeyChecking=no",
            "-o",
            "LogLevel=ERROR",
        ]
        if ssh_key:
            cmd.extend(["-i", ssh_key])
        cmd.append(f"{user}@{ip_addr}")
        return cmd

    @classmethod
    def buildGitProbeCmd(
        cls,
        label: str,
        dir_expr: str,
        mode: str = "status",
        force_hard: bool = False,
        dry_run: bool = False,
        fetch_remote: bool = False,
    ) -> str:
        """Build POSIX sh subshell inspecting or fast-forwarding one Git worktree."""
        utt_q = shlex.quote(cls.GENERATED_UTTERANCES_REL)
        lbl_q = shlex.quote(label)
        if mode == "pull" and not dry_run:
            if force_hard:
                op_block = (
                    "if git fetch --quiet origin && "
                    "BR=$(git rev-parse --abbrev-ref HEAD 2>/dev/null) && "
                    '[ "$BR" != "HEAD" ] && '
                    'git reset --hard "origin/$BR" >/dev/null; then '
                    'ACTION="reset"; else ACTION="pull_err"; fi'
                )
            else:
                heal = (
                    f"if [ -f {utt_q} ]; then "
                    "T1=$(git status --porcelain --untracked-files=no 2>/dev/null); "
                    'if [ -n "$T1" ] && '
                    '[ "$(printf \'%s\\n\' "$T1" | wc -l | tr -d \' \')" = "1" ] && '
                    f"git status --porcelain --untracked-files=no -- {utt_q} "
                    "2>/dev/null | grep -q .; then "
                    f"git checkout -- {utt_q} >/dev/null 2>&1 || true; fi; fi; "
                )
                op_block = (
                    heal
                    + "TP=$(git status --porcelain --untracked-files=no 2>/dev/null); "
                    'if [ -n "$TP" ]; then ACTION="skipped_dirty"; else '
                    'B_SHA=$(git rev-parse HEAD 2>/dev/null || echo "-"); '
                    'BR=$(git rev-parse --abbrev-ref HEAD 2>/dev/null || echo "HEAD"); '
                    'if [ "$BR" = "HEAD" ]; then ACTION="skipped_detached"; '
                    'elif git pull --ff-only --quiet origin "$BR"; then '
                    'A_SHA=$(git rev-parse HEAD 2>/dev/null || echo "-"); '
                    'if [ "$B_SHA" = "$A_SHA" ]; then ACTION="ok"; '
                    'else ACTION="updated"; fi; '
                    'else ACTION="pull_err"; fi; fi'
                )
        else:
            fetch_stmt = (
                "git fetch --quiet origin >/dev/null 2>&1 || true; "
                if (fetch_remote and not dry_run)
                else ""
            )
            act_val = "dry_run" if dry_run else "ok"
            op_block = f'{fetch_stmt}ACTION="{act_val}"'

        return (
            f"( {dir_expr}; "
            'if [ ! -e "$REPO_DIR/.git" ]; then '
            f"printf '{cls.RECORD_PREFIX}%s|ABSENT|-|-|0|0|absent\\n' {lbl_q}; "
            "exit 0; fi; "
            'cd "$REPO_DIR" || { '
            f"printf '{cls.RECORD_PREFIX}%s|ERR|-|-|0|0|cd_err\\n' {lbl_q}; "
            "exit 0; }; "
            f"{op_block}; "
            'BRANCH=$(git rev-parse --abbrev-ref HEAD 2>/dev/null || echo "-"); '
            'H_SHA=$(git rev-parse HEAD 2>/dev/null || echo "-"); '
            "U_SHA=$(git rev-parse --verify --quiet '@{u}' 2>/dev/null || echo \"-\"); "
            "TOUT=$(git status --porcelain --untracked-files=no 2>/dev/null); "
            'if [ -z "$TOUT" ]; then D_CNT=0; else '
            "D_CNT=$(printf '%s\\n' \"$TOUT\" | wc -l | tr -d ' '); fi; "
            "UOUT=$(git status --porcelain 2>/dev/null | grep '^?? ' || true); "
            'if [ -z "$UOUT" ]; then U_CNT=0; else '
            "U_CNT=$(printf '%s\\n' \"$UOUT\" | wc -l | tr -d ' '); fi; "
            f"printf '{cls.RECORD_PREFIX}%s|%s|%s|%s|%s|%s|%s\\n' "
            f'{lbl_q} "$BRANCH" "$H_SHA" "$U_SHA" "$D_CNT" "$U_CNT" "$ACTION" )'
        )

    def _localRepoScript(
        self,
        mode: str,
        force_hard: bool,
        dry_run: bool,
        fetch_remote: bool,
    ) -> str:
        """Build combined probe/sync shell script for local host repositories."""
        ws_dir = HostPaths.resolveWorkspace(self.agent_root, environ=self.environ)
        proj_dir = HostPaths.resolveProjectsDir(
            self.agent_root, environ=self.environ
        )
        specs = [
            ("workspace", ws_dir),
            ("metaxy", proj_dir),
            ("agent", self.agent_root),
        ]
        seen: set[Path] = set()
        parts: List[str] = []
        for label, path_obj in specs:
            resolved = path_obj.resolve()
            if resolved in seen:
                continue
            seen.add(resolved)
            parts.append(
                self.buildGitProbeCmd(
                    label,
                    f"REPO_DIR={shlex.quote(str(resolved))}",
                    mode=mode,
                    force_hard=force_hard,
                    dry_run=dry_run,
                    fetch_remote=fetch_remote,
                )
            )
        return "; ".join(parts)

    def _remoteRepoScript(
        self,
        mode: str,
        force_hard: bool,
        dry_run: bool,
        fetch_remote: bool,
    ) -> str:
        """Build combined probe/sync shell script for remote cluster hosts."""
        agent_expr = (
            'if [ -e "$HOME/workspace/src/projects/agent/.git" ]; then '
            'REPO_DIR="$HOME/workspace/src/projects/agent"; '
            'else REPO_DIR="$HOME/repo"; fi'
        )
        specs = [
            ("workspace", 'REPO_DIR="$HOME/workspace"'),
            ("metaxy", 'REPO_DIR="$HOME/workspace/src/projects"'),
            ("agent", agent_expr),
        ]
        return "; ".join(
            self.buildGitProbeCmd(
                label,
                expr,
                mode=mode,
                force_hard=force_hard,
                dry_run=dry_run,
                fetch_remote=fetch_remote,
            )
            for label, expr in specs
        )

    @classmethod
    def parseProbeOutput(
        cls, node_name: str, stdout_text: str
    ) -> List[Dict[str, Any]]:
        """Parse MXY_SYNC structured telemetry lines from node shell stdout."""
        records: List[Dict[str, Any]] = []
        for raw_line in (stdout_text or "").splitlines():
            line = raw_line.strip()
            if not line.startswith(cls.RECORD_PREFIX):
                continue
            fields = line[len(cls.RECORD_PREFIX) :].split("|")
            if len(fields) != 7:
                continue
            repo, branch, head_sha, up_sha, dirty_s, untrk_s, action = fields
            records.append(
                {
                    "node": node_name,
                    "repo": repo,
                    "branch": branch,
                    "head_sha": head_sha,
                    "upstream_sha": up_sha,
                    "dirty": int(dirty_s) if dirty_s.isdigit() else 0,
                    "untracked": int(untrk_s) if untrk_s.isdigit() else 0,
                    "action": action,
                }
            )
        return records

    def _rsyncConfig(
        self,
        node_name: str,
        user: str,
        ip_addr: str,
        local_cfg: Path,
        ssh_key: Optional[str],
        dry_run: bool,
        verbose: bool,
    ) -> bool:
        """Rsync METACLAW_CONFIG directory to remote node and return success."""
        if not local_cfg.is_dir():
            return True
        ssh_parts = ["ssh", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=no", "-o", "LogLevel=ERROR"]
        if ssh_key:
            ssh_parts.extend(["-i", ssh_key])
        dest_dir = "~/local/" if local_cfg.name == "local" else "~/config/"
        cmd = [
            "rsync",
            "-az",
            "--delete",
            "-e",
            " ".join(shlex.quote(p) for p in ssh_parts),
            f"{local_cfg}/",
            f"{user}@{ip_addr}:{dest_dir}",
        ]
        if dry_run:
            if verbose:
                self._stream.write(f"  [DRY RUN] {' '.join(cmd)}\n")
            return True
        res = self._runner(cmd, 60)
        if verbose or res.returncode != 0:
            detail = (res.stderr or res.stdout or "").strip()
            self._stream.write(
                f"  [rsync {node_name}] rc={res.returncode}"
                + (f": {detail}\n" if detail else "\n")
            )
        return res.returncode == 0

    def probeNodeRepos(
        self,
        node: Mapping[str, Any],
        mode: str = "status",
        ssh_key: Optional[str] = None,
        local_cfg: Optional[Path] = None,
        force_hard: bool = False,
        dry_run: bool = False,
        fetch_remote: bool = False,
        verbose: bool = False,
    ) -> Dict[str, Any]:
        """Execute Git status or fast-forward pull across one local or remote node."""
        node_name = str(node.get("hostname") or "unknown")
        is_local = self._isLocalHost(node_name)
        ip_addr = str((node.get("hardware") or {}).get("ip_address") or "").strip()
        user = str(node.get("ssh_user") or self._defaultUser()).strip()

        if not is_local and not ip_addr:
            return {
                "node": node_name,
                "ssh_ok": False,
                "rsync_ok": False,
                "error": f"missing hardware.ip_address for {node_name}",
                "records": [],
            }

        script = (
            self._localRepoScript(mode, force_hard, dry_run, fetch_remote)
            if is_local
            else self._remoteRepoScript(mode, force_hard, dry_run, fetch_remote)
        )
        cmd = (
            ["sh", "-c", script]
            if is_local
            else [*self._sshBaseCmd(user, ip_addr, ssh_key), script]
        )
        timeout_sec = 90 if mode == "pull" else 30
        res = self._runner(cmd, timeout_sec)
        if verbose:
            self._stream.write(f"\n[{node_name}] rc={res.returncode}\n")
            if res.stdout.strip():
                self._stream.write(res.stdout)
            if res.stderr.strip():
                self._stream.write(res.stderr + "\n")

        parsed = self.parseProbeOutput(node_name, res.stdout)
        if res.returncode != 0 or not parsed:
            err_txt = (res.stderr or res.stdout or "").strip() or f"rc={res.returncode}"
            return {
                "node": node_name,
                "ssh_ok": False,
                "rsync_ok": True,
                "error": f"SSH/probe failed on {node_name} ({err_txt})",
                "records": [],
            }

        rsync_ok = True
        if mode == "pull" and not is_local and local_cfg is not None:
            rsync_ok = self._rsyncConfig(
                node_name, user, ip_addr, local_cfg, ssh_key, dry_run, verbose
            )
        return {
            "node": node_name,
            "ssh_ok": True,
            "rsync_ok": rsync_ok,
            "error": "" if rsync_ok else f"config rsync failed on {node_name}",
            "records": parsed,
        }

    @classmethod
    def checkShaParity(
        cls, node_results: Sequence[Mapping[str, Any]], mode: str = "status"
    ) -> Dict[str, Any]:
        """Evaluate cross-cluster HEAD SHA parity, SSH health, and pull outcomes."""
        errors: List[str] = []
        warnings: List[str] = []
        skewed_repos: set[str] = set()
        repo_shas: Dict[str, Dict[str, List[str]]] = {
            r: {} for r in cls.ALL_REPOS
        }
        table_rows: List[Dict[str, Any]] = []

        for n_res in node_results:
            node_name = str(n_res.get("node") or "unknown")
            if not n_res.get("ssh_ok", False):
                errors.append(str(n_res.get("error") or f"SSH failed on {node_name}"))
                table_rows.append(
                    {
                        "node": node_name,
                        "repo": "-",
                        "branch": "-",
                        "head_sha": "-",
                        "upstream_sha": "-",
                        "dirty": 0,
                        "untracked": 0,
                        "action": "ssh_err",
                        "rsync_ok": True,
                    }
                )
                continue

            rsync_ok = bool(n_res.get("rsync_ok", True))
            if not rsync_ok:
                errors.append(str(n_res.get("error") or f"rsync failed on {node_name}"))

            by_repo = {
                str(rec["repo"]): dict(rec) for rec in (n_res.get("records") or [])
            }
            for repo in cls.ALL_REPOS:
                rec = by_repo.get(repo)
                if rec is None or rec.get("action") == "absent":
                    if repo in cls.REQUIRED_REPOS:
                        errors.append(f"missing required repo {repo} on {node_name}")
                        table_rows.append(
                            {
                                "node": node_name,
                                "repo": repo,
                                "branch": "-",
                                "head_sha": "-",
                                "upstream_sha": "-",
                                "dirty": 0,
                                "untracked": 0,
                                "action": "absent",
                                "rsync_ok": rsync_ok,
                            }
                        )
                    continue

                rec["rsync_ok"] = rsync_ok
                table_rows.append(rec)
                act = str(rec.get("action") or "ok")
                if act == "cd_err":
                    errors.append(f"cannot access {repo} directory on {node_name}")
                elif mode == "pull" and act in (
                    "skipped_dirty",
                    "skipped_detached",
                    "pull_err",
                ):
                    errors.append(f"{act} on {node_name}:{repo}")

                untrk = int(rec.get("untracked") or 0)
                if untrk > 0:
                    warnings.append(f"{node_name}:{repo}(untracked={untrk})")

                h_sha = str(rec.get("head_sha") or "-")
                if h_sha not in ("", "-"):
                    repo_shas[repo].setdefault(h_sha, []).append(node_name)

        canonical_shas: Dict[str, str] = {}
        for repo in cls.ALL_REPOS:
            sha_map = repo_shas[repo]
            if len(sha_map) == 1:
                only_sha = next(iter(sha_map.keys()))
                canonical_shas[repo] = only_sha[: cls.SHA_WIDTH]
            elif len(sha_map) > 1:
                skewed_repos.add(repo)
                parts = [
                    f"{sha[: cls.SHA_WIDTH]}({'/'.join(hosts)})"
                    for sha, hosts in sha_map.items()
                ]
                errors.append(f"SHA skew in {repo}: {', '.join(parts)}")

        display_rows = [
            cls._formatDisplayRow(row, skewed_repos, mode=mode)
            for row in table_rows
        ]
        return {
            "ok": not errors,
            "errors": errors,
            "warnings": warnings,
            "skewed_repos": sorted(skewed_repos),
            "canonical_shas": canonical_shas,
            "rows": display_rows,
        }

    @classmethod
    def _formatDisplayRow(
        cls,
        row: Mapping[str, Any],
        skewed_repos: set[str],
        mode: str,
    ) -> Dict[str, Any]:
        """Format short SHAs and concise <=15-char STATE label for TextTable."""
        act = str(row.get("action") or "ok")
        repo = str(row.get("repo") or "-")
        dirty = int(row.get("dirty") or 0)
        untrk = int(row.get("untracked") or 0)
        rsync_ok = bool(row.get("rsync_ok", True))

        state_map = {
            "ssh_err": "SSH_ERR",
            "cd_err": "PATH_ERR",
            "absent": "MISSING",
            "pull_err": "PULL_ERR",
            "skipped_dirty": "SKIP:DIRTY",
            "skipped_detached": "SKIP:DETACH",
        }
        if act in state_map:
            state = state_map[act]
        elif not rsync_ok and repo == "agent":
            state = "RSYNC_ERR"
        elif repo in skewed_repos:
            state = "SHA_SKEW"
        elif act == "reset":
            state = f"RESET (u:{untrk})" if untrk > 0 else "RESET"
        elif act == "updated":
            state = f"UPD (untrk:{untrk})" if untrk > 0 else "UPDATED"
        elif act == "dry_run":
            state = f"DRY (dirty:{dirty})" if dirty > 0 else "DRY_RUN"
        elif dirty > 0:
            state = f"DIRTY({dirty})"
        elif untrk > 0:
            state = f"OK (untrk:{untrk})"
        else:
            state = "OK"

        raw_h = str(row.get("head_sha") or "-")
        raw_u = str(row.get("upstream_sha") or "-")
        return {
            "node": str(row.get("node") or "-"),
            "repo": repo,
            "branch": str(row.get("branch") or "-"),
            "head": raw_h[: cls.SHA_WIDTH] if raw_h != "-" else "-",
            "upstream": raw_u[: cls.SHA_WIDTH] if raw_u != "-" else "-",
            "dirty": dirty,
            "untracked": untrk,
            "state": state,
        }

    @classmethod
    def renderSummaryTable(
        cls,
        parity: Mapping[str, Any],
        title: str = "Meta(Agent) Cluster Git Parity",
    ) -> str:
        """Render aligned 80-column TextTable summarizing cluster repository parity."""
        cols = [
            log.ProgressColumn("node", label="NODE", width=10, align="left"),
            log.ProgressColumn("repo", label="REPO", width=9, align="left"),
            log.ProgressColumn("branch", label="BRANCH", width=8, align="left"),
            log.ProgressColumn("head", label="HEAD", width=7, align="left"),
            log.ProgressColumn("upstream", label="UPSTRM", width=7, align="left"),
            log.ProgressColumn("dirty", label="DIRTY", width=5, align="right", fmt="d"),
            log.ProgressColumn("untracked", label="UNTRK", width=5, align="right", fmt="d"),
            log.ProgressColumn("state", label="STATE", width=15, align="left"),
        ]
        rows = list(parity.get("rows") or [])
        if not rows:
            rows = [
                {
                    "node": "-",
                    "repo": "-",
                    "branch": "-",
                    "head": "-",
                    "upstream": "-",
                    "dirty": 0,
                    "untracked": 0,
                    "state": "NO_NODES",
                }
            ]
        buf = io.StringIO()
        tbl = log.TextTable(cols, title=title, sep="  ", stream=buf)
        tbl.writeRows(rows)
        warnings = list(parity.get("warnings") or [])
        if warnings:
            buf.write(f"[WARN] Untracked hygiene: {', '.join(warnings)}\n")
        if parity.get("ok"):
            shas = parity.get("canonical_shas") or {}
            sha_desc = ", ".join(f"{k}={v}" for k, v in shas.items()) or "no repos"
            buf.write(f"[OK] Cluster SHA parity verified ({sha_desc}).\n")
        else:
            errs = "; ".join(parity.get("errors") or ["parity failure"])
            buf.write(f"[FAIL] Cluster parity gate failed: {errs}\n")
        return buf.getvalue()

    def _runNodeStatus(
        self, node: Mapping[str, Any], ssh_key: Optional[str]
    ) -> bool:
        """Print verbose disk and container status for one local or remote node."""
        node_name = str(node.get("hostname") or "unknown")
        is_local = self._isLocalHost(node_name)
        ip_addr = str((node.get("hardware") or {}).get("ip_address") or "").strip()
        user = str(node.get("ssh_user") or self._defaultUser()).strip()
        disk_cmd = (
            "df -Ph | head -n 1 && df -Ph | "
            "grep -vE '^Filesystem|tmpfs|devtmpfs|squashfs|overlay|loop|udev|map'"
        )
        if is_local:
            svc_cmd = (
                f"cd {shlex.quote(str(self.agent_root))} && "
                "make --no-print-directory status-local"
            )
            cmd = ["sh", "-c", f"{disk_cmd}; {svc_cmd}"]
        else:
            if not ip_addr:
                return False
            svc_cmd = (
                'if [ -f "$HOME/workspace/src/projects/agent/Makefile" ]; then '
                'cd "$HOME/workspace/src/projects/agent"; '
                'else cd "$HOME/repo"; fi && '
                "make --no-print-directory status-local"
            )
            cmd = [*self._sshBaseCmd(user, ip_addr, ssh_key), f"{disk_cmd}; {svc_cmd}"]

        self._stream.write(f"\n=== Node Diagnostics: {node_name} ===\n")
        res = self._runner(cmd, 60)
        if res.stdout:
            self._stream.write(res.stdout)
        if res.stderr:
            self._stream.write(res.stderr)
        return res.returncode == 0

    def syncCluster(
        self,
        profile_path: Optional[str | Path] = None,
        force_hard: bool = False,
        dry_run: bool = False,
        skip_config: bool = False,
        verbose: bool = False,
    ) -> Dict[str, Any]:
        """Fast-forward cluster Git worktrees, rsync config, and enforce SHA parity."""
        profile = self.loadProfile(profile_path)
        nodes = list(profile.get("nodes") or [])
        ssh_key = self.resolveSshKey()
        local_cfg = (
            None
            if skip_config
            else HostPaths.resolveConfigDir(self.agent_root, environ=self.environ)
        )
        node_results = [
            self.probeNodeRepos(
                node,
                mode="pull",
                ssh_key=ssh_key,
                local_cfg=local_cfg,
                force_hard=force_hard,
                dry_run=dry_run,
                verbose=verbose,
            )
            for node in nodes
        ]
        parity = self.checkShaParity(node_results, mode="pull")
        label = "pull --dry-run" if dry_run else ("pull --hard" if force_hard else "pull")
        rendered = self.renderSummaryTable(
            parity, title=f"Meta(Agent) Cluster Git Parity ({label})"
        )
        self._stream.write(rendered)
        self._stream.flush()
        return {**parity, "node_results": node_results, "table": rendered}

    def statusCluster(
        self,
        profile_path: Optional[str | Path] = None,
        fetch_remote: bool = False,
        show_services: bool = False,
        verbose: bool = False,
    ) -> Dict[str, Any]:
        """Verify cross-node Git SHA parity and optionally run service diagnostics."""
        profile = self.loadProfile(profile_path)
        nodes = list(profile.get("nodes") or [])
        ssh_key = self.resolveSshKey()
        node_results = [
            self.probeNodeRepos(
                node,
                mode="status",
                ssh_key=ssh_key,
                fetch_remote=fetch_remote,
                verbose=verbose,
            )
            for node in nodes
        ]
        parity = self.checkShaParity(node_results, mode="status")
        diag_ok = True
        if show_services or verbose:
            for node in nodes:
                if not self._runNodeStatus(node, ssh_key):
                    diag_ok = False
        if not diag_ok:
            parity["ok"] = False
            parity["errors"] = [*parity["errors"], "service diagnostics failed"]
        rendered = self.renderSummaryTable(
            parity, title="Meta(Agent) Cluster Git Parity (status)"
        )
        self._stream.write(rendered)
        self._stream.flush()
        return {**parity, "node_results": node_results, "table": rendered}
