"""Zero-CWD distributed cluster Git fast-forward sync and SHA parity gate."""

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

from .ClusterRepoPlan import ClusterRepoPlan
from .HostPaths import HostPaths

SubprocessRunner = Callable[[Sequence[str], int], subprocess.CompletedProcess[str]]

SubprocessRunner = Callable[[Sequence[str], int], subprocess.CompletedProcess[str]]


class ClusterSyncer:
    """Synchronizes cluster Git worktrees and verifies cross-node SHA parity."""

    REQUIRED_REPOS: tuple[str, ...] = ("metaxy", "agent")
    ALL_REPOS: tuple[str, ...] = ("workspace", "metaxy", "agent", "local")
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
        repo_plan: Optional[ClusterRepoPlan] = None,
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
        self.repo_plan: ClusterRepoPlan = repo_plan or ClusterRepoPlan(
            agent_root=self.agent_root, environ=self.environ
        )

    @staticmethod
    def _defaultRun(
        cmd: Sequence[str], timeout_sec: int
    ) -> subprocess.CompletedProcess[str]:
        """Run cmd without a shell and capture UTF-8 stdout/stderr safely."""
        try:
            return subprocess.run(
                list(cmd), capture_output=True, text=True,
                timeout=timeout_sec, check=False,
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

    def _resolveLocalOriginUrl(self) -> Optional[str]:
        """Infer origin remote URL from local overlay worktree when present."""
        local_dir = HostPaths.resolveLocalOverlayDir(
            self.agent_root, environ=self.environ
        )
        if not (local_dir / ".git").exists():
            return None
        res = self._runner(
            ["git", "-C", str(local_dir), "remote", "get-url", "origin"], 15
        )
        url = (res.stdout or "").strip()
        return url if (res.returncode == 0 and url) else None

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
        """Build POSIX sh subshell inspecting or fast-forwarding one worktree."""
        return ClusterRepoPlan.buildGitProbeCmd(
            label, dir_expr, mode=mode, force_hard=force_hard,
            dry_run=dry_run, fetch_remote=fetch_remote,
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
        cmd = ClusterRepoPlan.buildRsyncCmd(local_cfg, user, ip_addr, ssh_key)
        if dry_run:
            if verbose:
                self._stream.write(f"  [DRY RUN] {' '.join(cmd)}\n")
            return True
        res = self._runner(cmd, 60)
        if verbose or res.returncode != 0:
            detail = (res.stderr or res.stdout or "").strip()
            suffix = f": {detail}\n" if detail else "\n"
            self._stream.write(f"  [rsync {node_name}] rc={res.returncode}{suffix}")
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
        include_local: bool = True,
        local_url: Optional[str] = None,
        sparse_dirs: Sequence[str] = ClusterRepoPlan.DEFAULT_SPARSE_DIRS,
    ) -> Dict[str, Any]:
        """Execute Git status or fast-forward pull across one local or remote node."""
        node_name = str(node.get("hostname") or "unknown")
        is_local = self._isLocalHost(node_name)
        ip_addr = str((node.get("hardware") or {}).get("ip_address") or "").strip()
        user = str(node.get("ssh_user") or self._defaultUser()).strip()
        if not is_local and not ip_addr:
            return {
                "node": node_name, "ssh_ok": False, "rsync_ok": False,
                "error": f"missing hardware.ip_address for {node_name}",
                "records": [],
            }
        script = (
            self.repo_plan.buildLocalScript(
                mode, force_hard, dry_run, fetch_remote, self.buildGitProbeCmd,
                include_local=include_local, local_url=local_url,
                sparse_dirs=sparse_dirs,
            )
            if is_local
            else self.repo_plan.buildRemoteScript(
                mode, force_hard, dry_run, fetch_remote, self.buildGitProbeCmd,
                include_local=include_local, local_url=local_url,
                sparse_dirs=sparse_dirs,
            )
        )
        cmd = (
            ["sh", "-c", script]
            if is_local
            else [*ClusterRepoPlan.sshBaseCmd(user, ip_addr, ssh_key), script]
        )
        res = self._runner(cmd, 90 if mode == "pull" else 30)
        if verbose:
            self._stream.write(f"\n[{node_name}] rc={res.returncode}\n")
            if res.stdout.strip():
                self._stream.write(res.stdout)
            if res.stderr.strip():
                self._stream.write(res.stderr + "\n")
        parsed = self.parseProbeOutput(node_name, res.stdout)
        if res.returncode != 0 or not parsed:
            err = (res.stderr or res.stdout or "").strip() or f"rc={res.returncode}"
            return {
                "node": node_name, "ssh_ok": False, "rsync_ok": True,
                "error": f"SSH/probe failed on {node_name} ({err})", "records": [],
            }
        rsync_ok = True
        if mode == "pull" and not is_local and local_cfg is not None:
            rsync_ok = self._rsyncConfig(
                node_name, user, ip_addr, local_cfg, ssh_key, dry_run, verbose
            )
        return {
            "node": node_name, "ssh_ok": True, "rsync_ok": rsync_ok,
            "error": "" if rsync_ok else f"config rsync failed on {node_name}",
            "records": parsed,
        }

    @classmethod
    def _orderedRepos(
        cls,
        node_results: Sequence[Mapping[str, Any]],
        repo_order: Optional[Sequence[str]] = None,
    ) -> List[str]:
        """Collect deterministic repo order across configured and observed repos."""
        ordered: List[str] = list(repo_order or cls.ALL_REPOS)
        seen = set(ordered)
        for n_res in node_results:
            for rec in n_res.get("records") or []:
                name = str(rec.get("repo") or "").strip()
                if name and name != "-" and name not in seen:
                    ordered.append(name)
                    seen.add(name)
        return ordered

    @classmethod
    def _collectNodeParity(
        cls,
        n_res: Mapping[str, Any],
        ordered_repos: Sequence[str],
        mode: str,
        errors: List[str],
        warnings: List[str],
        repo_shas: Dict[str, Dict[str, List[str]]],
        table_rows: List[Dict[str, Any]],
    ) -> None:
        """Append table rows, errors, warnings, and SHA buckets for one node."""
        node_name = str(n_res.get("node") or "unknown")
        if not n_res.get("ssh_ok", False):
            errors.append(str(n_res.get("error") or f"SSH failed on {node_name}"))
            table_rows.append({
                "node": node_name, "repo": "-", "branch": "-", "head_sha": "-",
                "upstream_sha": "-", "dirty": 0, "untracked": 0,
                "action": "ssh_err", "rsync_ok": True,
            })
            return
        rsync_ok = bool(n_res.get("rsync_ok", True))
        if not rsync_ok:
            errors.append(str(n_res.get("error") or f"rsync failed on {node_name}"))
        by_repo = {str(r["repo"]): dict(r) for r in (n_res.get("records") or [])}
        for repo in ordered_repos:
            rec = by_repo.get(repo)
            if rec is None or rec.get("action") == "absent":
                if repo in cls.REQUIRED_REPOS:
                    errors.append(f"missing required repo {repo} on {node_name}")
                    table_rows.append({
                        "node": node_name, "repo": repo, "branch": "-",
                        "head_sha": "-", "upstream_sha": "-", "dirty": 0,
                        "untracked": 0, "action": "absent", "rsync_ok": rsync_ok,
                    })
                continue
            rec["rsync_ok"] = rsync_ok
            table_rows.append(rec)
            act = str(rec.get("action") or "ok")
            if act == "cd_err":
                errors.append(f"cannot access {repo} directory on {node_name}")
            elif mode == "pull" and act in (
                "skipped_dirty", "skipped_detached", "pull_err"
            ):
                errors.append(f"{act} on {node_name}:{repo}")
            untrk = int(rec.get("untracked") or 0)
            if untrk > 0:
                warnings.append(f"{node_name}:{repo}(untracked={untrk})")
            h_sha = str(rec.get("head_sha") or "-")
            if h_sha not in ("", "-"):
                repo_shas.setdefault(repo, {}).setdefault(h_sha, []).append(node_name)

    @classmethod
    def checkShaParity(
        cls,
        node_results: Sequence[Mapping[str, Any]],
        mode: str = "status",
        repo_order: Optional[Sequence[str]] = None,
    ) -> Dict[str, Any]:
        """Evaluate cross-cluster HEAD SHA parity, SSH health, and pull outcomes."""
        ordered_repos = cls._orderedRepos(node_results, repo_order)
        errors: List[str] = []
        warnings: List[str] = []
        skewed_repos: set[str] = set()
        repo_shas: Dict[str, Dict[str, List[str]]] = {r: {} for r in ordered_repos}
        table_rows: List[Dict[str, Any]] = []
        for n_res in node_results:
            cls._collectNodeParity(
                n_res, ordered_repos, mode, errors, warnings, repo_shas, table_rows
            )
        canonical_shas: Dict[str, str] = {}
        for repo in ordered_repos:
            sha_map = repo_shas.get(repo) or {}
            if len(sha_map) == 1:
                canonical_shas[repo] = next(iter(sha_map))[: cls.SHA_WIDTH]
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
        cls, row: Mapping[str, Any], skewed_repos: set[str], mode: str
    ) -> Dict[str, Any]:
        """Format short SHAs and concise <=15-char STATE label for TextTable."""
        act = str(row.get("action") or "ok")
        repo = str(row.get("repo") or "-")
        dirty = int(row.get("dirty") or 0)
        untrk = int(row.get("untracked") or 0)
        state_map = {
            "ssh_err": "SSH_ERR", "cd_err": "PATH_ERR", "absent": "MISSING",
            "pull_err": "PULL_ERR", "skipped_dirty": "SKIP:DIRTY",
            "skipped_detached": "SKIP:DETACH", "dry_clone": "DRY_CLONE",
        }
        if act in state_map:
            state = state_map[act]
        elif not bool(row.get("rsync_ok", True)) and repo == "agent":
            state = "RSYNC_ERR"
        elif repo in skewed_repos:
            state = "SHA_SKEW"
        elif act == "cloned":
            state = f"CLONED (u:{untrk})" if untrk > 0 else "CLONED"
        elif act == "reset":
            state = f"RESET (u:{untrk})" if untrk > 0 else "RESET"
        elif act == "updated":
            state = f"UPD (untrk:{untrk})" if untrk > 0 else "UPDATED"
        elif act == "dry_run":
            state = f"DRY (dirty:{dirty})" if dirty > 0 else "DRY_RUN"
        elif dirty > 0:
            state = f"DIRTY({dirty})"
        else:
            state = f"OK (untrk:{untrk})" if untrk > 0 else "OK"
        raw_h = str(row.get("head_sha") or "-")
        raw_u = str(row.get("upstream_sha") or "-")
        return {
            "node": str(row.get("node") or "-"), "repo": repo,
            "branch": str(row.get("branch") or "-"),
            "head": raw_h[: cls.SHA_WIDTH] if raw_h != "-" else "-",
            "upstream": raw_u[: cls.SHA_WIDTH] if raw_u != "-" else "-",
            "dirty": dirty, "untracked": untrk, "state": state,
        }

    @classmethod
    def renderSummaryTable(
        cls, parity: Mapping[str, Any], title: str = "Meta(Agent) Cluster Git Parity"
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
        rows = list(parity.get("rows") or []) or [{
            "node": "-", "repo": "-", "branch": "-", "head": "-",
            "upstream": "-", "dirty": 0, "untracked": 0, "state": "NO_NODES",
        }]
        buf = io.StringIO()
        log.TextTable(cols, title=title, sep="  ", stream=buf).writeRows(rows)
        warnings = list(parity.get("warnings") or [])
        if warnings:
            buf.write(f"[WARN] Untracked hygiene: {', '.join(warnings)}\n")
        if parity.get("ok"):
            shas = parity.get("canonical_shas") or {}
            desc = ", ".join(f"{k}={v}" for k, v in shas.items()) or "no repos"
            buf.write(f"[OK] Cluster SHA parity verified ({desc}).\n")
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
                'cd "$HOME/workspace/src/projects/agent"; else cd "$HOME/repo"; fi '
                "&& make --no-print-directory status-local"
            )
            cmd = [*ClusterRepoPlan.sshBaseCmd(user, ip_addr, ssh_key), f"{disk_cmd}; {svc_cmd}"]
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
        local_url: Optional[str] = None,
        sparse_dirs: Sequence[str] = ClusterRepoPlan.DEFAULT_SPARSE_DIRS,
        skip_local: bool = False,
    ) -> Dict[str, Any]:
        """Fast-forward cluster Git worktrees, rsync config, and enforce SHA parity."""
        nodes = list(self.loadProfile(profile_path).get("nodes") or [])
        ssh_key = self.resolveSshKey()
        local_cfg = (
            None
            if skip_config
            else HostPaths.resolveConfigDir(self.agent_root, environ=self.environ)
        )
        include_local = not skip_local
        resolved_url = (
            str(local_url or "").strip()
            or (self._resolveLocalOriginUrl() if include_local else None)
        )
        node_results = [
            self.probeNodeRepos(
                node, mode="pull", ssh_key=ssh_key, local_cfg=local_cfg,
                force_hard=force_hard, dry_run=dry_run, verbose=verbose,
                include_local=include_local, local_url=resolved_url,
                sparse_dirs=sparse_dirs,
            )
            for node in nodes
        ]
        parity = self.checkShaParity(
            node_results, mode="pull",
            repo_order=self.repo_plan.repoIds(include_local=include_local),
        )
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
        skip_local: bool = False,
    ) -> Dict[str, Any]:
        """Verify cross-node Git SHA parity and optionally run service diagnostics."""
        nodes = list(self.loadProfile(profile_path).get("nodes") or [])
        ssh_key = self.resolveSshKey()
        include_local = not skip_local
        node_results = [
            self.probeNodeRepos(
                node, mode="status", ssh_key=ssh_key,
                fetch_remote=fetch_remote, verbose=verbose,
                include_local=include_local,
            )
            for node in nodes
        ]
        parity = self.checkShaParity(
            node_results, mode="status",
            repo_order=self.repo_plan.repoIds(include_local=include_local),
        )
        if (show_services or verbose) and not all(
            self._runNodeStatus(node, ssh_key) for node in nodes
        ):
            parity["ok"] = False
            parity["errors"] = [*parity["errors"], "service diagnostics failed"]
        rendered = self.renderSummaryTable(
            parity, title="Meta(Agent) Cluster Git Parity (status)"
        )
        self._stream.write(rendered)
        self._stream.flush()
        return {**parity, "node_results": node_results, "table": rendered}
