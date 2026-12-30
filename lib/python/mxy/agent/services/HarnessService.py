"""Agent-level execution harness service resolving farm endpoints and secrets."""

"""Agent-level execution harness service resolving farm endpoints and secrets."""

import json
import os
from pathlib import Path
import sys
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from mxy.agent import core  # HostPaths, SecretStore
from mxy.core import harness  # HarnessRunner, LocalFarmDriver
from mxy.core import log  # ProgressColumn, TextTable


class HarnessService:
    """Wires mxy.core.harness to HostPaths state dotenvs and 0600 SecretStore."""

    DEFAULT_LITELLM_PORT: int = 4000
    DEFAULT_TABLE_WIDTH: int = 80
    LITELLM_REL_PATH: str = "services/proxies/litellm"
    PLACEHOLDER_PREFIX: str = "change_me_to_"

    def __init__(
        self,
        agent_root: Optional[str | Path] = None,
        secrets_dir: Optional[str | Path] = None,
        home_dir: Optional[str | Path] = None,
        environ: Optional[Mapping[str, str]] = None,
        endpoint: Optional[str] = None,
        api_key: Optional[str] = None,
        which_fn: Optional[Any] = None,
        runner: Optional[Any] = None,
        sdk_loader: Optional[Any] = None,
        http_opener: Optional[Any] = None,
    ) -> None:
        """Bind agent root, isolated secret store, and injectable harness seams."""
        self.environ: Mapping[str, str] = (
            environ if environ is not None else os.environ
        )
        self.agent_root: Path = (
            Path(agent_root).expanduser().resolve()
            if agent_root is not None
            else core.HostPaths.inferAgentRoot(environ=self.environ)
        )
        self.projects_root: Path = core.HostPaths.resolveProjectsDir(
            self.agent_root, environ=self.environ
        )
        self.secret_store: core.SecretStore = core.SecretStore(
            agent_root=self.agent_root,
            secrets_dir=secrets_dir,
            home_dir=home_dir,
            environ=self.environ,
        )
        self._explicit_endpoint: Optional[str] = endpoint
        self._explicit_api_key: Optional[str] = api_key
        self._which_fn: Optional[Any] = which_fn
        self._sdk_loader: Optional[Any] = sdk_loader
        self._http_opener: Optional[Any] = http_opener
        self._runner: Optional[Any] = runner

    @classmethod
    def _parseDotenvFile(cls, file_path: Path) -> Dict[str, str]:
        """Parse KEY=VALUE pairs from one dotenv file while skipping placeholders."""
        parsed: Dict[str, str] = {}
        if not file_path.is_file():
            return parsed
        try:
            lines = file_path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return parsed
        for raw_line in lines:
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            ckey = key.strip()
            cval = val.strip().strip("\"'")
            if ckey and cval and not cval.startswith(cls.PLACEHOLDER_PREFIX):
                parsed[ckey] = cval
        return parsed

    def _readStateDotenvs(self) -> Dict[str, str]:
        """Load evacuated state/agent dotenvs in ascending precedence order."""
        state_dir = core.HostPaths.resolveAgentStateDir(
            self.agent_root, environ=self.environ
        )
        merged: Dict[str, str] = {}
        candidates = (
            state_dir / ".env",
            state_dir / ".env.cluster",
            state_dir / self.LITELLM_REL_PATH / ".env",
        )
        for cand in candidates:
            merged.update(self._parseDotenvFile(cand))
        return merged

    def _resolveCredentials(self) -> Tuple[str, str, str]:
        """Resolve (endpoint, api_key, source) from state dotenvs and SecretStore."""
        dotenv_map = self._readStateDotenvs()
        endpoint = str(self._explicit_endpoint or "").strip()
        source = "explicit" if endpoint else "unresolved"
        if not endpoint:
            for key in ("LITELLM_PROXY_URL", "LITELLM_ENDPOINT"):
                raw_url = str(self.environ.get(key) or dotenv_map.get(key) or "").strip()
                if raw_url and not raw_url.startswith(self.PLACEHOLDER_PREFIX):
                    endpoint = raw_url
                    source = f"env:{key}" if self.environ.get(key) else f"state:{key}"
                    break
        if not endpoint:
            proxy_host = str(
                self.environ.get("ACTIVE_PROXY_HOST")
                or dotenv_map.get("ACTIVE_PROXY_HOST")
                or ""
            ).strip()
            bind_ip = str(
                self.environ.get("MESH_BIND_IP")
                or dotenv_map.get("MESH_BIND_IP")
                or ""
            ).strip()
            raw_port = str(
                self.environ.get("LITELLM_PORT")
                or dotenv_map.get("LITELLM_PORT")
                or self.DEFAULT_LITELLM_PORT
            ).strip()
            if proxy_host and not proxy_host.startswith(self.PLACEHOLDER_PREFIX):
                endpoint = f"http://{proxy_host}:{raw_port}/v1"
                source = "state:ACTIVE_PROXY_HOST"
            elif bind_ip and not bind_ip.startswith(self.PLACEHOLDER_PREFIX):
                endpoint = f"http://{bind_ip}:{raw_port}/v1"
                source = "state:MESH_BIND_IP"

        api_key = str(self._explicit_api_key or "").strip()
        if not api_key:
            litellm_dir = self.agent_root / self.LITELLM_REL_PATH
            for scope_dir in (litellm_dir, self.agent_root):
                sec = self.secret_store.loadScope(scope_dir, migrate_legacy=False)
                for key_name in ("ACTIVE_PROXY_KEY", "LITELLM_MASTER_KEY"):
                    val = str(sec.get(key_name) or "").strip()
                    if val and not val.startswith(self.PLACEHOLDER_PREFIX):
                        api_key = val
                        break
                if api_key:
                    break
        if not api_key:
            for key_name in ("ACTIVE_PROXY_KEY", "LITELLM_MASTER_KEY"):
                val = str(self.environ.get(key_name) or "").strip()
                if val and not val.startswith(self.PLACEHOLDER_PREFIX):
                    api_key = val
                    break
        return endpoint.rstrip("/"), api_key, source

    def resolveFarmConfig(self) -> Dict[str, Any]:
        """Return secret-free LiteLLM farm endpoint and credential readiness."""
        endpoint, api_key, source = self._resolveCredentials()
        return {
            "endpoint": endpoint,
            "endpoint_source": source,
            "has_api_key": bool(api_key),
            "secrets_dir": str(self.secret_store.secrets_dir),
            "agent_state_dir": str(
                core.HostPaths.resolveAgentStateDir(
                    self.agent_root, environ=self.environ
                )
            ),
        }

    def buildRunner(self) -> Any:
        """Return cached or freshly constructed mxy.core.harness.HarnessRunner."""
        if self._runner is not None:
            return self._runner
        endpoint, api_key, _source = self._resolveCredentials()
        farm_driver = harness.LocalFarmDriver(
            endpoint=endpoint,
            api_key=api_key,
            sdk_loader=self._sdk_loader,
            http_opener=self._http_opener,
        )
        self._runner = harness.HarnessRunner(
            projects_root=self.projects_root,
            which_fn=self._which_fn,
            farm_driver=farm_driver,
        )
        return self._runner

    def listProviders(self) -> List[Dict[str, Any]]:
        """Return readiness rows across CLI and local-farm harness providers."""
        return self.buildRunner().listProviders()

    def doctor(self) -> Dict[str, Any]:
        """Return full provider readiness and secret-free farm diagnostics."""
        report = self.buildRunner().doctor()
        farm_meta = self.resolveFarmConfig()
        merged_farm = {**dict(report.get("farm") or {}), **farm_meta}
        report["farm"] = merged_farm
        report["agent_root"] = str(self.agent_root)
        report["projects_root"] = str(self.projects_root)
        return report

    def _resolveInputFile(
        self, raw_path: str, base_dir: Optional[Path] = None
    ) -> Path:
        """Resolve an input spec or prompt file across CWD, base_dir, and root."""
        cand = Path(raw_path).expanduser()
        if cand.is_file():
            return cand.resolve()
        if not cand.is_absolute():
            if base_dir is not None and (base_dir / cand).is_file():
                return (base_dir / cand).resolve()
            if (self.projects_root / cand).is_file():
                return (self.projects_root / cand).resolve()
        raise ValueError(f"Harness input file not found: {raw_path}")

    def _loadPromptText(
        self,
        raw_source: str,
        base_dir: Optional[Path] = None,
        stdin_text: Optional[str] = None,
    ) -> str:
        """Load UTF-8 prompt text from stdin ('-') or a resolved disk file."""
        clean = str(raw_source or "").strip()
        if clean == "-":
            return stdin_text if stdin_text is not None else sys.stdin.read()
        target = self._resolveInputFile(clean, base_dir=base_dir)
        return target.read_text(encoding="utf-8")

    def resolveTaskRequest(
        self,
        cli_args: Mapping[str, Any],
        stdin_text: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Merge optional --spec-file, --prompt-file, and CLI overrides."""
        merged: Dict[str, Any] = {}
        spec_base: Optional[Path] = None
        raw_spec = str(cli_args.get("spec_file") or "").strip()
        if raw_spec:
            spec_path = self._resolveInputFile(raw_spec)
            spec_base = spec_path.parent
            loaded = json.loads(spec_path.read_text(encoding="utf-8"))
            if not isinstance(loaded, Mapping):
                raise ValueError("Harness spec_file must contain a JSON object.")
            merged.update(dict(loaded))
        for key in (
            "provider",
            "transport",
            "model",
            "effort",
            "mode",
            "cwd",
            "timeout_sec",
        ):
            val = cli_args.get(key)
            if val is not None:
                merged[key] = val
        if cli_args.get("prompt") is not None:
            merged["prompt"] = cli_args["prompt"]
        else:
            p_file = cli_args.get("prompt_file") or merged.pop("prompt_file", None)
            if p_file:
                merged["prompt"] = self._loadPromptText(
                    str(p_file), base_dir=spec_base, stdin_text=stdin_text
                )
        for lkey in ("add_dirs", "changed_files"):
            combined = [
                *list(merged.get(lkey) or ()),
                *list(cli_args.get(lkey) or ()),
            ]
            if combined:
                merged[lkey] = list(dict.fromkeys(str(x) for x in combined if x))
        for bkey in ("sandbox", "verify"):
            merged[bkey] = bool(cli_args.get(bkey) or merged.get(bkey, False))
        if cli_args.get("stream") is not None:
            merged["stream"] = bool(cli_args["stream"])
        else:
            merged["stream"] = bool(merged.get("stream", False))
        merged.setdefault("provider", "agy")
        merged.setdefault("timeout_sec", 120.0)
        return merged

    def runTask(self, request: Mapping[str, Any]) -> Dict[str, Any]:
        """Execute one vendor-neutral harness request through HarnessRunner."""
        return self.buildRunner().runTask(request)

    @classmethod
    def formatProvidersTable(
        cls,
        rows: Sequence[Mapping[str, Any]],
        max_width: int = DEFAULT_TABLE_WIDTH,
    ) -> str:
        """Render provider readiness rows as a <= 80-column TextTable string."""
        cols = [
            log.ProgressColumn("id", label="PROVIDER", width=10, align="left"),
            log.ProgressColumn("state", label="STATE", width=5, align="left"),
            log.ProgressColumn("transports", label="TRANSPORTS", width=14, align="left"),
            log.ProgressColumn("detail", label="DETAIL", width=45, align="left"),
        ]
        table = log.TextTable(cols, sep="  ", max_width=max_width)
        formatted_rows: List[Dict[str, str]] = []
        for row in rows:
            avail = ",".join(row.get("available_transports") or ()) or "-"
            detail = str(
                row.get("binary_path")
                or row.get("endpoint")
                or row.get("reason")
                or ""
            )
            formatted_rows.append(
                {
                    "id": str(row.get("id") or ""),
                    "state": "READY" if row.get("ready") else "MISS",
                    "transports": avail,
                    "detail": detail,
                }
            )
        return table.render(formatted_rows)

    @classmethod
    def formatDoctorText(
        cls,
        report: Mapping[str, Any],
        max_width: int = DEFAULT_TABLE_WIDTH,
    ) -> str:
        """Format doctor verdict, farm summary, and provider table at <= 80 cols."""
        verdict = "OK" if report.get("ok") else "WARN"
        ready_cnt = int(report.get("ready_count") or 0)
        total_cnt = int(report.get("total_count") or 0)
        farm = report.get("farm") or {}
        endpoint = str(farm.get("endpoint") or "unconfigured")
        key_lbl = "present" if farm.get("has_api_key") else "missing"
        backend = (
            "google_antigravity_sdk"
            if farm.get("sdk_available")
            else "urllib_openai_http"
        )
        header = (
            f"[{verdict}] Meta(Agent) Harness Doctor "
            f"({ready_cnt}/{total_cnt} providers ready)\n"
            f"  farm_endpoint : {endpoint}\n"
            f"  farm_api_key  : {key_lbl}\n"
            f"  farm_backend  : {backend}\n"
        )
        table_txt = cls.formatProvidersTable(
            report.get("providers") or (), max_width=max_width
        )
        return f"{header}\n{table_txt}"
