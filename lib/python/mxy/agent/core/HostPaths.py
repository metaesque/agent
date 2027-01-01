"""Zero-CWD path resolution across nested PROJECTS_ROOT and legacy layouts."""

import os
from pathlib import Path
from typing import Dict, Mapping, Optional


class HostPaths:
    """Resolves zero-CWD MetaClaw umbrella, workspace, config, and state paths."""

    DEFAULT_AGENT_ROOT: Path = Path(__file__).resolve().parents[5]
    PLACEHOLDER_PREFIX: str = "change_me_to_"

    @classmethod
    def isNestedInProjects(cls, agent_root: str | Path) -> bool:
        """Return True when agent_root sits under workspace/src/projects/<slug>."""
        resolved = Path(agent_root).expanduser().resolve()
        return (
            len(resolved.parts) >= 5
            and resolved.parent.name == "projects"
            and resolved.parents[1].name == "src"
            and resolved.parents[2].name == "workspace"
        )

    @classmethod
    def inferAgentRoot(
        cls,
        anchor_file: Optional[str | Path] = None,
        environ: Optional[Mapping[str, str]] = None,
    ) -> Path:
        """Resolve the agent repository root from anchor_file, env, or module."""
        if anchor_file is not None:
            raw = Path(anchor_file).expanduser().resolve()
            start = raw.parent if (raw.is_file() or bool(raw.suffix)) else raw
            for cand in (start, *start.parents):
                if (cand / ".planes.json").is_file() or (
                    cand / "project.json"
                ).is_file():
                    return cand
                if (cand / "services").is_dir() and (cand / "bin").is_dir():
                    return cand
                if (
                    cand.parent.name == "projects"
                    and len(cand.parents) >= 2
                    and cand.parents[1].name == "src"
                    and (cand / "bin").is_dir()
                ):
                    return cand
            return start

        env = environ if environ is not None else os.environ
        raw_env = str(env.get("METACLAW_ROOT") or "").strip().strip("\"'")
        if raw_env and not raw_env.startswith(cls.PLACEHOLDER_PREFIX):
            cand_env = Path(raw_env).expanduser().resolve()
            if cand_env.is_dir():
                return cand_env
        return cls.DEFAULT_AGENT_ROOT

    @classmethod
    def _readDotenvMap(
        cls,
        agent_root: Path,
        environ: Optional[Mapping[str, str]] = None,
    ) -> Dict[str, str]:
        """Parse KEY=VALUE lines from state .env, .env.cluster, or root .env."""
        state_dir = cls.resolveAgentStateDir(agent_root, environ=environ)
        candidates = (
            state_dir / ".env",
            state_dir / ".env.cluster",
            agent_root / ".env",
        )
        parsed: Dict[str, str] = {}
        for env_path in candidates:
            if not env_path.is_file():
                continue
            try:
                lines = env_path.read_text(
                    encoding="utf-8", errors="replace"
                ).splitlines()
            except OSError:
                continue
            for raw_line in lines:
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                clean_key = key.strip()
                clean_val = val.strip().strip("\"'")
                if (
                    clean_key
                    and clean_val
                    and clean_key not in parsed
                    and not clean_val.startswith(cls.PLACEHOLDER_PREFIX)
                ):
                    parsed[clean_key] = clean_val
        return parsed

    @classmethod
    def _lookupSetting(
        cls,
        key: str,
        agent_root: Path,
        environ: Optional[Mapping[str, str]] = None,
    ) -> str:
        """Look up key in environ first, then fall back to state or root .env."""
        env = environ if environ is not None else os.environ
        direct = str(env.get(key) or "").strip().strip("\"'")
        if direct and not direct.startswith(cls.PLACEHOLDER_PREFIX):
            return direct
        return cls._readDotenvMap(agent_root, environ=environ).get(key, "")

    @classmethod
    def resolveParentDir(
        cls,
        agent_root: Optional[str | Path] = None,
        environ: Optional[Mapping[str, str]] = None,
    ) -> Path:
        """Resolve METACLAW_PARENT directory across legacy and nested layouts."""
        env = environ if environ is not None else os.environ
        explicit = str(env.get("METACLAW_PARENT") or "").strip().strip("\"'")
        if explicit and not explicit.startswith(cls.PLACEHOLDER_PREFIX):
            return Path(explicit).expanduser().resolve()
        ar = (
            Path(agent_root).expanduser().resolve()
            if agent_root is not None
            else cls.inferAgentRoot(environ=environ)
        )
        if cls.isNestedInProjects(ar):
            return ar.parents[3]
        return ar.parent

    @classmethod
    def resolveProjectsDir(
        cls,
        agent_root: Optional[str | Path] = None,
        environ: Optional[Mapping[str, str]] = None,
    ) -> Path:
        """Resolve PROJECTS_ROOT containing metaxy core and sibling repositories."""
        ar = (
            Path(agent_root).expanduser().resolve()
            if agent_root is not None
            else cls.inferAgentRoot(environ=environ)
        )
        if cls.isNestedInProjects(ar) or (
            ar.parent / "core" / "lib" / "python"
        ).is_dir():
            return ar.parent
        return cls.resolveParentDir(ar, environ=environ) / "workspace" / "src" / "projects"

    @classmethod
    def resolveWorkspace(
        cls,
        agent_root: Optional[str | Path] = None,
        environ: Optional[Mapping[str, str]] = None,
    ) -> Path:
        """Resolve METACLAW_WORKSPACE directory without symlink parent drift."""
        ar = (
            Path(agent_root).expanduser().resolve()
            if agent_root is not None
            else cls.inferAgentRoot(environ=environ)
        )
        raw = cls._lookupSetting("METACLAW_WORKSPACE", ar, environ=environ)
        if raw:
            cand = Path(raw).expanduser().resolve()
            if cand.exists() or not cand.as_posix().endswith("/workspace/src/workspace"):
                return cand
        return cls.resolveParentDir(ar, environ=environ) / "workspace"

    @classmethod
    def resolveConfigDir(
        cls,
        agent_root: Optional[str | Path] = None,
        environ: Optional[Mapping[str, str]] = None,
    ) -> Path:
        """Resolve METACLAW_CONFIG directory preferring local overlays over config."""
        ar = (
            Path(agent_root).expanduser().resolve()
            if agent_root is not None
            else cls.inferAgentRoot(environ=environ)
        )
        projects_cfg = (cls.resolveProjectsDir(ar, environ=environ) / "config").resolve()
        raw = cls._lookupSetting("METACLAW_CONFIG", ar, environ=environ)
        if raw:
            cand = Path(raw).expanduser().resolve()
            if cand != projects_cfg and (
                cand.exists() or not cand.as_posix().endswith("/workspace/src/config")
            ):
                return cand
        data_local = ar / "data" / "local"
        if data_local.is_dir() and (
            (data_local / "data" / "hardware").is_dir()
            or (data_local / "hardware").is_dir()
        ):
            return data_local.resolve()
        parent_dir = cls.resolveParentDir(ar, environ=environ)
        parent_local = parent_dir / "local"
        if parent_local.is_dir():
            return parent_local
        return parent_dir / "config"

    @classmethod
    def resolveLocalOverlayDir(
        cls,
        agent_root: Optional[str | Path] = None,
        environ: Optional[Mapping[str, str]] = None,
    ) -> Path:
        """Resolve private local overlay repo preferring METAXY_ROOT/local."""
        env = environ if environ is not None else os.environ
        raw_mxy = str(env.get("METAXY_ROOT") or "").strip().strip("\"'")
        if raw_mxy and not raw_mxy.startswith(cls.PLACEHOLDER_PREFIX):
            return (Path(raw_mxy).expanduser().resolve() / "local")
        ar = (
            Path(agent_root).expanduser().resolve()
            if agent_root is not None
            else cls.inferAgentRoot(environ=environ)
        )
        proj_local = cls.resolveProjectsDir(ar, environ=environ) / "local"
        if (proj_local / ".git").exists():
            return proj_local.resolve()
        return cls.resolveParentDir(ar, environ=environ) / "local"

    @classmethod
    def resolveExternalDir(
        cls,
        agent_root: Optional[str | Path] = None,
        environ: Optional[Mapping[str, str]] = None,
    ) -> Path:
        """Resolve EXTERNAL_DRIVE_PATH storage directory under METACLAW_PARENT."""
        ar = (
            Path(agent_root).expanduser().resolve()
            if agent_root is not None
            else cls.inferAgentRoot(environ=environ)
        )
        raw = cls._lookupSetting("EXTERNAL_DRIVE_PATH", ar, environ=environ)
        if raw:
            cand = Path(raw).expanduser().resolve()
            if cand.exists() or "/workspace/src/external" not in cand.as_posix():
                return cand
        return cls.resolveParentDir(ar, environ=environ) / "external" / "metaclaw"

    @classmethod
    def resolveSecretsDir(
        cls,
        home_dir: Optional[str | Path] = None,
        environ: Optional[Mapping[str, str]] = None,
    ) -> Path:
        """Resolve isolated 0700 host secrets directory outside workspace mounts."""
        env = environ if environ is not None else os.environ
        raw = str(env.get("METACLAW_SECRETS_DIR") or "").strip().strip("\"'")
        if raw:
            return Path(raw).expanduser().resolve()
        base_home = (
            Path(home_dir).expanduser().resolve()
            if home_dir is not None
            else Path.home().resolve()
        )
        return base_home / ".config" / "mxy" / "agent"

    @classmethod
    def resolveStateDir(
        cls,
        agent_root: Optional[str | Path] = None,
        environ: Optional[Mapping[str, str]] = None,
    ) -> Path:
        """Resolve mutable runtime state directory outside git worktrees."""
        env = environ if environ is not None else os.environ
        raw = str(env.get("METACLAW_STATE_DIR") or "").strip().strip("\"'")
        if raw:
            return Path(raw).expanduser().resolve()
        return cls.resolveParentDir(agent_root, environ=environ) / "state"

    @classmethod
    def resolveAgentStateDir(
        cls,
        agent_root: Optional[str | Path] = None,
        environ: Optional[Mapping[str, str]] = None,
    ) -> Path:
        """Resolve namespaced METACLAW_PARENT/state/agent runtime directory."""
        return cls.resolveStateDir(agent_root, environ=environ) / "agent"

    @classmethod
    def resolveTargetStateDir(
        cls,
        target_dir: Optional[str | Path] = None,
        agent_root: Optional[str | Path] = None,
        environ: Optional[Mapping[str, str]] = None,
    ) -> Path:
        """Map agent root or provider directory to its state/agent mirror path."""
        ar = (
            Path(agent_root).expanduser().resolve()
            if agent_root is not None
            else cls.inferAgentRoot(anchor_file=target_dir, environ=environ)
        )
        state_root = cls.resolveAgentStateDir(ar, environ=environ)
        if target_dir is None:
            return state_root
        cur = Path(target_dir).expanduser().resolve()
        if cur == ar:
            return state_root
        if cur == state_root or cur.is_relative_to(state_root):
            return cur
        if cur.is_relative_to(ar):
            return state_root / cur.relative_to(ar)
        return state_root / cur.name

    @classmethod
    def resolveProfilePath(
        cls,
        agent_root: Optional[str | Path] = None,
        profile_path: Optional[str | Path] = None,
        environ: Optional[Mapping[str, str]] = None,
    ) -> Path:
        """Resolve cluster profile.json in state/agent with legacy fallback."""
        if profile_path is not None:
            return Path(profile_path).expanduser().resolve()
        ar = (
            Path(agent_root).expanduser().resolve()
            if agent_root is not None
            else cls.inferAgentRoot(environ=environ)
        )
        state_prof = cls.resolveAgentStateDir(ar, environ=environ) / "profile.json"
        legacy_prof = ar / "profile.json"
        if state_prof.is_file() or not legacy_prof.is_file():
            return state_prof
        return legacy_prof

    @classmethod
    def resolveAutoPwd(
        cls,
        target_dir: str | Path,
        explicit_default: Optional[str] = None,
        agent_root: Optional[str | Path] = None,
        environ: Optional[Mapping[str, str]] = None,
    ) -> Path:
        """Resolve AUTO_PWD template placeholders relative to parent or service dir."""
        cur = Path(target_dir).expanduser().resolve()
        if not explicit_default:
            return cur
        ar = (
            Path(agent_root).expanduser().resolve()
            if agent_root is not None
            else cls.inferAgentRoot(anchor_file=cur, environ=environ)
        )
        if cur == ar and explicit_default.startswith("../"):
            rel = explicit_default[3:].strip("/")
            if rel == "config":
                return cls.resolveConfigDir(ar, environ=environ)
            if rel == "workspace":
                return cls.resolveWorkspace(ar, environ=environ)
            return (cls.resolveParentDir(ar, environ=environ) / rel).resolve()
        return (cur / explicit_default).resolve()

    @classmethod
    def resolveTsdbUrl(
        cls,
        agent_root: Optional[str | Path] = None,
        environ: Optional[Mapping[str, str]] = None,
    ) -> str:
        """Resolve VictoriaMetrics base URL from env or state dotenv files."""
        ar = (
            Path(agent_root).expanduser().resolve()
            if agent_root is not None
            else cls.inferAgentRoot(environ=environ)
        )
        direct_url = cls._lookupSetting("VICTORIAMETRICS_URL", ar, environ=environ)
        if direct_url:
            return direct_url.rstrip("/")
        host = (
            cls._lookupSetting("ACTIVE_TSDB_HOST", ar, environ=environ)
            or "127.0.0.1"
        )
        port = (
            cls._lookupSetting("VICTORIAMETRICS_PORT", ar, environ=environ)
            or "8428"
        )
        return f"http://{host}:{port}"
