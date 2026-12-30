"""Zero-CWD .env template renderer backed by isolated SecretStore."""

import os
from pathlib import Path
import re
import secrets
import string
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

from mxy.core import platform  # AtomicUtf8Io

from .HostPaths import HostPaths
from .SecretStore import SecretStore


class EnvInstantiator:
    """Renders .env files from .env.template and isolated 0600 secrets."""

    PLACEHOLDER_RE: re.Pattern[str] = re.compile(
        r"^(?P<var_name>[^=]+)="
        r"change_me_to_(?P<identifier>[A-Za-z0-9_]*)"
        r"(?:\[(?P<default>[^\]]*)\])?"
        r"(?P<suffix>.*)$"
    )
    ALPHABET: str = string.ascii_letters + string.digits
    CONFIG_SUBDIRS: Tuple[str, ...] = (
        "docs",
        "bin",
        "lib",
        "data",
        "data/grafana/provisioning/custom",
    )

    def __init__(
        self,
        agent_root: Optional[str | Path] = None,
        secret_store: Optional[SecretStore] = None,
        environ: Optional[Mapping[str, str]] = None,
        input_fn: Optional[Callable[[str], str]] = None,
        keep_legacy_json: bool = False,
    ) -> None:
        """Bind agent root, SecretStore, environment mapping, and prompt seam."""
        self.environ: Mapping[str, str] = (
            environ if environ is not None else os.environ
        )
        self.agent_root: Path = (
            Path(agent_root).expanduser().resolve()
            if agent_root is not None
            else HostPaths.inferAgentRoot(environ=self.environ)
        )
        self.secret_store: SecretStore = secret_store or SecretStore(
            agent_root=self.agent_root, environ=self.environ
        )
        self._input_fn: Callable[[str], str] = input_fn or input
        self.keep_legacy_json: bool = bool(keep_legacy_json)

    @classmethod
    def generatePassword(cls, length: int = 24, prefix: str = "") -> str:
        """Generate cryptographic alphanumeric token with optional prefix."""
        token = "".join(secrets.choice(cls.ALPHABET) for _ in range(int(length)))
        return f"{prefix}{token}"

    def resolveEnvPath(
        self, target_dir: Optional[str | Path] = None
    ) -> Path:
        """Return evacuated state/agent dotenv path for target_dir."""
        resolved_dir = (
            Path(target_dir).expanduser().resolve()
            if target_dir is not None
            else self.agent_root
        )
        state_dir = HostPaths.resolveTargetStateDir(
            resolved_dir, agent_root=self.agent_root, environ=self.environ
        )
        return state_dir / ".env"

    def _computeDefault(
        self, target_dir: Path, identifier: str, explicit_default: Optional[str]
    ) -> str:
        """Compute default replacement value for one change_me_to placeholder."""
        if identifier == "AUTO_PWD":
            return str(
                HostPaths.resolveAutoPwd(
                    target_dir,
                    explicit_default=explicit_default,
                    agent_root=self.agent_root,
                    environ=self.environ,
                )
            )
        if identifier == "AUTO_PASSWORD":
            return self.generatePassword()
        if identifier == "AUTO_PASSWORD_SK":
            return self.generatePassword(prefix="sk-")
        return explicit_default if explicit_default is not None else ""

    @staticmethod
    def _isDriftedParentValue(
        var_name: str, identifier: str, cached_val: Any
    ) -> bool:
        """Detect stale cached paths that drifted into workspace/src siblings."""
        if not isinstance(cached_val, str) or not cached_val:
            return False
        if "[../" in cached_val and identifier == "AUTO_PWD":
            return True
        if var_name == "METACLAW_WORKSPACE" and cached_val.endswith(
            "/workspace/src/workspace"
        ):
            return True
        if var_name == "METACLAW_CONFIG" and (
            cached_val.endswith("/workspace/src/config")
            or cached_val.endswith("/workspace/src/projects/config")
        ):
            return True
        if var_name == "EXTERNAL_DRIVE_PATH" and "/workspace/src/external" in cached_val:
            return True
        return False

    def _resolveValue(
        self,
        var_name: str,
        identifier: str,
        computed_val: str,
        env_vars: Dict[str, Any],
        skip_prompt: bool,
    ) -> str:
        """Resolve one template variable from cache, dummy teardown, or prompt."""
        cached = env_vars.get(var_name, "")
        if self._isDriftedParentValue(var_name, identifier, cached):
            env_vars[var_name] = computed_val
            cached = computed_val

        if var_name in env_vars and not str(cached).startswith("change_me_to_"):
            return str(cached)

        if skip_prompt:
            if computed_val:
                val = computed_val
            elif "PORT" in var_name:
                val = "8080"
            elif "VERSION" in var_name:
                val = "latest"
            else:
                val = "TEARDOWN_DUMMY_VALUE"
        else:
            if computed_val:
                suffix = f" [{computed_val}]"
            elif identifier and identifier != var_name:
                suffix = f" (empty default; {identifier})"
            else:
                suffix = " (empty default)"
            try:
                typed = self._input_fn(
                    f"Enter value for {var_name}{suffix}: "
                ).strip()
            except EOFError:
                typed = ""
            val = typed if typed else computed_val

        env_vars[var_name] = val
        if var_name == "METACLAW_CONFIG" and val and not skip_prompt:
            cfg_path = Path(val).expanduser()
            if not cfg_path.exists():
                for sub in self.CONFIG_SUBDIRS:
                    (cfg_path / sub).mkdir(parents=True, exist_ok=True)
        return val

    def _renderTemplateLine(
        self,
        raw_line: str,
        resolved_dir: Path,
        env_vars: Dict[str, Any],
        skip_prompt: bool,
        verbose: bool,
    ) -> str:
        """Render one template line from placeholders or seeded empty keys."""
        match = self.PLACEHOLDER_RE.match(raw_line)
        if match:
            var_name = match.group("var_name").strip()
            identifier = match.group("identifier")
            explicit_def = match.group("default")
            suffix = match.group("suffix")
            comp = self._computeDefault(resolved_dir, identifier, explicit_def)
            val = self._resolveValue(
                var_name, identifier, comp, env_vars, skip_prompt=skip_prompt
            )
            rendered = f"{var_name}={val}{suffix}"
            if verbose:
                print(f"  {rendered}")
            return rendered

        stripped = raw_line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key_part, val_part = stripped.split("=", 1)
            clean_key = key_part.strip()
            if clean_key and val_part == "" and clean_key in env_vars:
                seeded = str(env_vars.get(clean_key) or "")
                if seeded and not seeded.startswith("change_me_to_"):
                    rendered = f"{clean_key}={seeded}"
                    if verbose:
                        print(f"  {rendered}")
                    return rendered
        return raw_line

    def instantiateDir(
        self,
        target_dir: Optional[str | Path] = None,
        teardown: bool = False,
        verbose: bool = False,
        interactive: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """Render or tear down state/agent dotenv from target_dir/.env.template."""
        resolved_dir = (
            Path(target_dir).expanduser().resolve()
            if target_dir is not None
            else self.agent_root
        )
        env_path = self.resolveEnvPath(resolved_dir)
        tmp_path = env_path.parent / ".env.tmp"
        leg_env = resolved_dir / ".env"
        leg_tmp = resolved_dir / ".env.tmp"
        tpl_path = resolved_dir / ".env.template"

        if teardown:
            targets = [env_path, tmp_path]
            if leg_env != env_path:
                targets.extend([leg_env, leg_tmp])
            removed = any(p.is_file() for p in targets)
            for path_item in targets:
                path_item.unlink(missing_ok=True)
            return {"dir": str(resolved_dir), "teardown": True, "removed": removed}

        if not tpl_path.is_file():
            return {"dir": str(resolved_dir), "skipped": True}

        skip_prompt = (
            (not interactive)
            if interactive is not None
            else (self.environ.get("OPENCLAW_SKIP_ENV") == "1")
        )
        env_vars = self.secret_store.loadScope(resolved_dir, migrate_legacy=True)
        before_vars = dict(env_vars)
        raw_tpl = platform.AtomicUtf8Io.readText(tpl_path)
        out_lines = [
            self._renderTemplateLine(
                raw_line, resolved_dir, env_vars, skip_prompt, verbose
            )
            for raw_line in raw_tpl.splitlines()
        ]

        env_path.parent.mkdir(parents=True, exist_ok=True)
        platform.AtomicUtf8Io.writeTextAtomic(
            env_path, "\n".join(out_lines) + "\n", posix_mode=0o600
        )
        if leg_env != env_path:
            leg_env.unlink(missing_ok=True)
            leg_tmp.unlink(missing_ok=True)
        if not skip_prompt and env_vars != before_vars:
            self.secret_store.saveScope(
                resolved_dir,
                env_vars,
                remove_legacy=(not self.keep_legacy_json),
            )
            if self.keep_legacy_json and (resolved_dir / ".env.json").is_file():
                import json

                platform.AtomicUtf8Io.writeTextAtomic(
                    resolved_dir / ".env.json",
                    json.dumps(env_vars, indent=2) + "\n",
                    posix_mode=0o600,
                )
        return {"dir": str(resolved_dir), "env_path": str(env_path), "skipped": False}

    def instantiateAll(
        self,
        teardown: bool = False,
        verbose: bool = False,
        interactive: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """Instantiate or tear down root and active service .env files."""
        results = [
            self.instantiateDir(
                self.agent_root,
                teardown=teardown,
                verbose=verbose,
                interactive=interactive,
            )
        ]
        services_dir = self.agent_root / "services"
        if services_dir.is_dir():
            for entry in sorted(services_dir.iterdir()):
                if not entry.is_symlink():
                    continue
                real_dir = entry.resolve()
                if real_dir.is_dir() and (real_dir / ".env.template").is_file():
                    results.append(
                        self.instantiateDir(
                            real_dir,
                            teardown=teardown,
                            verbose=verbose,
                            interactive=interactive,
                        )
                    )
        return {"count": len(results), "results": results}
