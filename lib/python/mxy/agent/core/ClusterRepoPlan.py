"""Zero-CWD cluster repository discovery, probe script, and OpenSSH builder."""

import os
from pathlib import Path
import shlex
from typing import Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from mxy.core import platform  # AtomicUtf8Io

from .HostPaths import HostPaths


class ClusterRepoPlan:
    """Resolves multi-repo cluster sync targets and accept-new SSH commands."""

    REQUIRED_REPOS: Tuple[str, ...] = ("metaxy", "agent")
    LOCAL_REPO_ID: str = "local"
    DEFAULT_SPARSE_DIRS: Tuple[str, ...] = ("config", "agent")
    FALLBACK_SPECS: Tuple[Tuple[str, str], ...] = (
        ("metaxy", "."),
        ("agent", "agent"),
    )
    RECORD_PREFIX: str = "MXY_SYNC|"
    SSH_OPTS: Tuple[str, ...] = (
        "-o",
        "BatchMode=yes",
        "-o",
        "ConnectTimeout=10",
        "-o",
        "StrictHostKeyChecking=accept-new",
        "-o",
        "LogLevel=ERROR",
    )

    def __init__(
        self,
        agent_root: Optional[str | Path] = None,
        environ: Optional[Mapping[str, str]] = None,
    ) -> None:
        """Bind agent root and environment mapping for repo plan resolution."""
        self.environ: Mapping[str, str] = (
            environ if environ is not None else os.environ
        )
        self.agent_root: Path = (
            Path(agent_root).expanduser().resolve()
            if agent_root is not None
            else HostPaths.inferAgentRoot(environ=self.environ)
        )

    def loadRepoSpecs(self) -> List[Dict[str, str]]:
        """Load sibling repo definitions from PROJECTS_ROOT/config/repos.json."""
        proj_dir = HostPaths.resolveProjectsDir(
            self.agent_root, environ=self.environ
        )
        cfg_file = proj_dir / "config" / "repos.json"
        specs: List[Dict[str, str]] = []
        seen: set[str] = set()
        if cfg_file.is_file():
            raw = platform.AtomicUtf8Io.readJson(cfg_file, default={})
            repos = raw.get("repos") if isinstance(raw, Mapping) else None
            if isinstance(repos, Sequence):
                for item in repos:
                    if not isinstance(item, Mapping):
                        continue
                    repo_id = str(item.get("id") or item.get("repo") or "").strip()
                    if not repo_id or repo_id in seen:
                        continue
                    rel_dir = str(
                        item.get("dir") or ("." if repo_id == "metaxy" else repo_id)
                    ).strip()
                    specs.append({"id": repo_id, "dir": rel_dir or repo_id})
                    seen.add(repo_id)
        for req_id, req_dir in self.FALLBACK_SPECS:
            if req_id not in seen:
                specs.append({"id": req_id, "dir": req_dir})
                seen.add(req_id)
        return specs

    def repoIds(
        self, include_workspace: bool = True, include_local: bool = True
    ) -> List[str]:
        """Return ordered repository labels with optional workspace and local."""
        ids = [spec["id"] for spec in self.loadRepoSpecs()]
        if include_workspace:
            ids = ["workspace", *ids]
        if include_local and self.LOCAL_REPO_ID not in ids:
            ids.append(self.LOCAL_REPO_ID)
        return ids

    @classmethod
    def sshBaseCmd(
        cls, user: str, ip_addr: str, ssh_key: Optional[str] = None
    ) -> List[str]:
        """Build non-interactive OpenSSH argv using accept-new host key check."""
        cmd = ["ssh", *cls.SSH_OPTS]
        if ssh_key:
            cmd.extend(["-i", ssh_key])
        cmd.append(f"{user}@{ip_addr}")
        return cmd

    @classmethod
    def rsyncSshCmd(cls, ssh_key: Optional[str] = None) -> str:
        """Build quoted OpenSSH transport string for rsync -e."""
        parts = ["ssh", *cls.SSH_OPTS]
        if ssh_key:
            parts.extend(["-i", ssh_key])
        return " ".join(shlex.quote(part) for part in parts)

    @classmethod
    def buildRsyncCmd(
        cls,
        local_cfg: Path,
        user: str,
        ip_addr: str,
        ssh_key: Optional[str] = None,
    ) -> List[str]:
        """Build rsync argv syncing local METACLAW_CONFIG to a remote host."""
        dest_dir = "~/local/" if local_cfg.name == "local" else "~/config/"
        return [
            "rsync",
            "-az",
            "--delete",
            "-e",
            cls.rsyncSshCmd(ssh_key),
            f"{local_cfg}/",
            f"{user}@{ip_addr}:{dest_dir}",
        ]

    def localSpecs(self, include_local: bool = True) -> List[Tuple[str, Path]]:
        """Resolve deduplicated local (label, Path) tuples for all repos."""
        ws_dir = HostPaths.resolveWorkspace(self.agent_root, environ=self.environ)
        proj_dir = HostPaths.resolveProjectsDir(
            self.agent_root, environ=self.environ
        )
        raw_specs: List[Tuple[str, Path]] = [("workspace", ws_dir)]
        for spec in self.loadRepoSpecs():
            repo_id = spec["id"]
            rel_dir = spec["dir"]
            if rel_dir in (".", ""):
                target = proj_dir
            elif repo_id == "agent":
                target = self.agent_root
            else:
                target = proj_dir / rel_dir
            raw_specs.append((repo_id, target))
        if include_local:
            local_dir = HostPaths.resolveLocalOverlayDir(
                self.agent_root, environ=self.environ
            )
            raw_specs.append((self.LOCAL_REPO_ID, local_dir))

        seen: set[Path] = set()
        out: List[Tuple[str, Path]] = []
        for label, path_obj in raw_specs:
            resolved = path_obj.resolve()
            if resolved in seen:
                continue
            seen.add(resolved)
            out.append((label, resolved))
        return out

    def remoteSpecs(self, include_local: bool = True) -> List[Tuple[str, str]]:
        """Build remote POSIX shell REPO_DIR assignments for all repos."""
        specs: List[Tuple[str, str]] = [
            ("workspace", 'REPO_DIR="$HOME/workspace"')
        ]
        for spec in self.loadRepoSpecs():
            repo_id = spec["id"]
            rel_dir = spec["dir"]
            if rel_dir in (".", ""):
                expr = 'REPO_DIR="$HOME/workspace/src/projects"'
            elif repo_id == "agent":
                expr = (
                    'if [ -e "$HOME/workspace/src/projects/agent/.git" ]; then '
                    'REPO_DIR="$HOME/workspace/src/projects/agent"; '
                    'else REPO_DIR="$HOME/repo"; fi'
                )
            else:
                expr = (
                    f'REPO_DIR="$HOME/workspace/src/projects/"'
                    f"{shlex.quote(rel_dir)}"
                )
            specs.append((repo_id, expr))
        if include_local:
            local_expr = (
                'if [ -n "$METAXY_ROOT" ] && [ -e "$METAXY_ROOT/local/.git" ]; then '
                'REPO_DIR="$METAXY_ROOT/local"; '
                'elif [ -e "$HOME/workspace/src/projects/local/.git" ]; then '
                'REPO_DIR="$HOME/workspace/src/projects/local"; '
                'elif [ -e "$HOME/local/.git" ]; then '
                'REPO_DIR="$HOME/local"; '
                'elif [ -n "$METAXY_ROOT" ]; then '
                'REPO_DIR="$METAXY_ROOT/local"; '
                'elif [ -d "$HOME/workspace/src/projects" ]; then '
                'REPO_DIR="$HOME/workspace/src/projects/local"; '
                'else REPO_DIR="$HOME/local"; fi'
            )
            specs.append((self.LOCAL_REPO_ID, local_expr))
        return specs

    @classmethod
    def _statusTailCmd(cls, lbl_q: str) -> str:
        """Build POSIX sh status telemetry footer emitting one MXY_SYNC line."""
        return (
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
            f'{lbl_q} "$BRANCH" "$H_SHA" "$U_SHA" "$D_CNT" "$U_CNT" "$ACTION"'
        )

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
                op_block = (
                    "TP=$(git status --porcelain --untracked-files=no 2>/dev/null); "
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
            f"{cls._statusTailCmd(lbl_q)} )"
        )

    @classmethod
    def buildLocalOverlayCmd(
        cls,
        dir_expr: str,
        mode: str = "status",
        force_hard: bool = False,
        dry_run: bool = False,
        fetch_remote: bool = False,
        local_url: Optional[str] = None,
        sparse_dirs: Sequence[str] = DEFAULT_SPARSE_DIRS,
    ) -> str:
        """Build POSIX sh subshell cloning (sparse) or syncing the local overlay."""
        clean_url = str(local_url or "").strip()
        if mode != "pull" or not clean_url:
            return cls.buildGitProbeCmd(
                cls.LOCAL_REPO_ID,
                dir_expr,
                mode=mode,
                force_hard=force_hard,
                dry_run=dry_run,
                fetch_remote=fetch_remote,
            )
        lbl_q = shlex.quote(cls.LOCAL_REPO_ID)
        existing_cmd = cls.buildGitProbeCmd(
            cls.LOCAL_REPO_ID,
            'REPO_DIR="$REPO_DIR"',
            mode=mode,
            force_hard=force_hard,
            dry_run=dry_run,
            fetch_remote=fetch_remote,
        )
        if dry_run:
            absent_block = (
                f"printf '{cls.RECORD_PREFIX}%s|ABSENT|-|-|0|0|dry_clone\\n' {lbl_q}"
            )
        else:
            url_q = shlex.quote(clean_url)
            clean_dirs = [str(d).strip().strip("/") for d in sparse_dirs if str(d).strip()]
            sparse_cmd = (
                "git sparse-checkout init --cone >/dev/null && "
                f"git sparse-checkout set {' '.join(shlex.quote(d) for d in clean_dirs)} >/dev/null && "
                if clean_dirs
                else ""
            )
            absent_block = (
                'mkdir -p "$(dirname "$REPO_DIR")" && '
                f'git clone --no-checkout {url_q} "$REPO_DIR" >/dev/null && '
                'cd "$REPO_DIR" && '
                f"{sparse_cmd}"
                "git checkout >/dev/null && "
                f'ACTION="cloned" && {cls._statusTailCmd(lbl_q)} || '
                f"printf '{cls.RECORD_PREFIX}%s|ERR|-|-|0|0|pull_err\\n' {lbl_q}"
            )
        return (
            f"( {dir_expr}; "
            'if [ -e "$REPO_DIR/.git" ]; then '
            f"{existing_cmd}; "
            f"else {absent_block}; fi )"
        )

    def buildLocalScript(
        self,
        mode: str = "status",
        force_hard: bool = False,
        dry_run: bool = False,
        fetch_remote: bool = False,
        probe_builder: Optional[Callable[..., str]] = None,
        include_local: bool = True,
        local_url: Optional[str] = None,
        sparse_dirs: Sequence[str] = DEFAULT_SPARSE_DIRS,
    ) -> str:
        """Build combined local probe/sync shell script across all repos."""
        builder = probe_builder or self.buildGitProbeCmd
        parts: List[str] = []
        for label, path_obj in self.localSpecs(include_local=include_local):
            dir_expr = f"REPO_DIR={shlex.quote(str(path_obj))}"
            if label == self.LOCAL_REPO_ID and local_url:
                parts.append(
                    self.buildLocalOverlayCmd(
                        dir_expr,
                        mode=mode,
                        force_hard=force_hard,
                        dry_run=dry_run,
                        fetch_remote=fetch_remote,
                        local_url=local_url,
                        sparse_dirs=sparse_dirs,
                    )
                )
            else:
                parts.append(
                    builder(
                        label,
                        dir_expr,
                        mode=mode,
                        force_hard=force_hard,
                        dry_run=dry_run,
                        fetch_remote=fetch_remote,
                    )
                )
        return "; ".join(parts)

    def buildRemoteScript(
        self,
        mode: str = "status",
        force_hard: bool = False,
        dry_run: bool = False,
        fetch_remote: bool = False,
        probe_builder: Optional[Callable[..., str]] = None,
        include_local: bool = True,
        local_url: Optional[str] = None,
        sparse_dirs: Sequence[str] = DEFAULT_SPARSE_DIRS,
    ) -> str:
        """Build combined remote probe/sync shell script across all repos."""
        builder = probe_builder or self.buildGitProbeCmd
        parts: List[str] = []
        for label, expr in self.remoteSpecs(include_local=include_local):
            if label == self.LOCAL_REPO_ID and local_url:
                parts.append(
                    self.buildLocalOverlayCmd(
                        expr,
                        mode=mode,
                        force_hard=force_hard,
                        dry_run=dry_run,
                        fetch_remote=fetch_remote,
                        local_url=local_url,
                        sparse_dirs=sparse_dirs,
                    )
                )
            else:
                parts.append(
                    builder(
                        label,
                        expr,
                        mode=mode,
                        force_hard=force_hard,
                        dry_run=dry_run,
                        fetch_remote=fetch_remote,
                    )
                )
        return "; ".join(parts)
