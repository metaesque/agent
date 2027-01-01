"""Zero-CWD OpenClaw gateway config, plugin, and scratch state patcher."""

import json
import os
from pathlib import Path
import subprocess
from typing import (
    Any,
    Callable,
    Dict,
    List,
    Mapping,
    MutableMapping,
    Optional,
    Sequence,
)
import yaml

from mxy.agent import core  # EnvInstantiator, HostPaths, SecretStore

TailscaleRunner = Callable[..., subprocess.CompletedProcess]


class GatewayConfigPatcher:
    """Patches OpenClaw state config, evacuated plugins, and agent scratch."""

    BYPASS_TOKENS: frozenset[str] = frozenset({"metaclaw_secure_bypass_token"})
    HANDLED_YAML_KEYS: frozenset[str] = frozenset(
        {
            "name",
            "description",
            "default",
            "model",
            "tools",
            "constraints",
            "routing",
            "system_prompt",
            "tests",
        }
    )
    CORE_TOOLS: frozenset[str] = frozenset(
        {
            "read",
            "write",
            "edit",
            "apply_patch",
            "exec",
            "bash",
            "process",
            "sessions_list",
            "sessions_history",
            "sessions_send",
            "sessions_spawn",
            "sessions_yield",
            "subagents",
            "session_status",
            "memory_search",
            "memory_get",
            "web_fetch",
            "image",
            "browser",
        }
    )
    TOOL_ALIASES: Mapping[str, Sequence[str]] = {
        "read_workspace_file": ("read",),
        "write_workspace_file": ("write", "edit"),
        "file_write": ("write", "edit"),
        "execute_shell_command": ("exec",),
        "run_python_script": ("exec",),
        "run_test_suite": ("exec",),
        "extract_url_text": ("web_fetch",),
    }
    BOOTSTRAP_MD_FILES: tuple[str, ...] = (
        "AGENTS.md",
        "SOUL.md",
        "IDENTITY.md",
        "USER.md",
        "TOOLS.md",
        "HEARTBEAT.md",
        "SECURITY.md",
        "MEMORY.md",
    )

    def __init__(
        self,
        agent_root: Optional[str | Path] = None,
        secret_store: Optional[core.SecretStore] = None,
        environ: Optional[Mapping[str, str]] = None,
        tailscale_runner: Optional[TailscaleRunner] = None,
    ) -> None:
        """Bind agent root, SecretStore, environment, and subprocess seam."""
        self.environ: Mapping[str, str] = (
            environ if environ is not None else os.environ
        )
        self.agent_root: Path = (
            Path(agent_root).expanduser().resolve()
            if agent_root is not None
            else core.HostPaths.inferAgentRoot(environ=self.environ)
        )
        self.secret_store: core.SecretStore = secret_store or core.SecretStore(
            agent_root=self.agent_root, environ=self.environ
        )
        self._ts_runner: TailscaleRunner = tailscale_runner or subprocess.run

    @staticmethod
    def _setdefaultPath(
        root: MutableMapping[str, Any], path_keys: Sequence[str]
    ) -> MutableMapping[str, Any]:
        """Traverse or create nested dictionary keys and return leaf mapping."""
        cur: MutableMapping[str, Any] = root
        for key in path_keys:
            nxt = cur.get(key)
            if not isinstance(nxt, MutableMapping):
                nxt = {}
                cur[key] = nxt
            cur = nxt
        return cur

    @staticmethod
    def _readDotenv(env_file: Path, env_map: Dict[str, str]) -> None:
        """Populate unset keys in env_map from a simple KEY=VALUE file."""
        if not env_file.is_file():
            return
        text = env_file.read_text(encoding="utf-8", errors="replace")
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            clean_k = key.strip()
            if clean_k and clean_k not in env_map:
                env_map[clean_k] = val.strip().strip("\"'")

    @classmethod
    def resolveAgentTools(
        cls,
        raw_tools: Any,
        enabled_plugins: Sequence[str] = ("searxng",),
    ) -> tuple[Dict[str, Any], List[str]]:
        """Map YAML tools to callable OpenClaw IDs or minimal profile."""
        registered = set(cls.CORE_TOOLS)
        if "searxng" in enabled_plugins:
            registered.add("web_search")

        declared: List[str] = []
        for item in raw_tools or []:
            if isinstance(item, str) and item.strip():
                declared.append(item.strip())
            elif isinstance(item, Mapping) and item.get("name"):
                declared.append(str(item["name"]).strip())

        allowed: List[str] = []
        pruned: List[str] = []
        for name in declared:
            mapped = cls.TOOL_ALIASES.get(name, (name,))
            matched = [t for t in mapped if t in registered]
            if matched:
                for tool_id in matched:
                    if tool_id not in allowed:
                        allowed.append(tool_id)
            elif name not in pruned:
                pruned.append(name)

        if not allowed:
            return {"profile": "minimal"}, pruned
        cfg: Dict[str, Any] = {"profile": "full", "allow": allowed}
        if "sessions_send" in allowed and "sessions_spawn" not in allowed:
            cfg["deny"] = ["sessions_spawn"]
        return cfg, pruned

    @classmethod
    def resolveGatewayToken(cls, settings: Mapping[str, str]) -> str:
        """Validate dedicated OPENCLAW_GATEWAY_TOKEN or raise ValueError."""
        token = str(settings.get("OPENCLAW_GATEWAY_TOKEN") or "").strip()
        proxy_key = str(settings.get("ACTIVE_PROXY_KEY") or "").strip()
        invalid = (
            not token
            or token.startswith(core.HostPaths.PLACEHOLDER_PREFIX)
            or token in core.EnvInstantiator.POISONED_VALUES
            or token in cls.BYPASS_TOKENS
        )
        if invalid:
            raise ValueError(
                "OPENCLAW_GATEWAY_TOKEN must be a minted non-bypass secret."
            )
        if proxy_key and token == proxy_key:
            raise ValueError(
                "OPENCLAW_GATEWAY_TOKEN must differ from ACTIVE_PROXY_KEY."
            )
        return token

    def loadRuntimeSettings(self) -> Dict[str, str]:
        """Merge process environment, evacuated state dotenvs, and secrets."""
        merged: Dict[str, str] = dict(self.environ)
        state_root = core.HostPaths.resolveAgentStateDir(
            self.agent_root, environ=merged
        )
        gw_src = self.agent_root / "services" / "gateways" / "openclaw"
        prx_src = self.agent_root / "services" / "proxies" / "litellm"
        srch_src = self.agent_root / "services" / "searchers" / "searxng"
        for dotenv in (
            state_root / "services" / "gateways" / "openclaw" / ".env",
            state_root / "services" / "proxies" / "litellm" / ".env",
            state_root / "services" / "searchers" / "searxng" / ".env",
            state_root / ".env",
            state_root / ".env.cluster",
        ):
            self._readDotenv(dotenv, merged)
        for scope in (gw_src, prx_src, srch_src, self.agent_root):
            for k, v in self.secret_store.loadScope(scope).items():
                if k not in merged and v is not None:
                    merged[str(k)] = str(v)
        return merged

    def resolveRoutingProfile(self) -> tuple[str, str]:
        """Return active OpenClaw plugin strategy and semantic granularity."""
        prof_path = core.HostPaths.resolveProfilePath(
            self.agent_root, environ=self.environ
        )
        valid = {"pass_through", "lexical_predictive", "semantic_predictive"}
        strategy, granularity = "lexical_predictive", "flat"
        if prof_path.is_file():
            try:
                prof = json.loads(prof_path.read_text(encoding="utf-8"))
                raw = str(prof.get("routing_strategy") or "").strip()
                if raw in valid:
                    strategy = raw
                gran = str(prof.get("semantic_granularity") or "").strip()
                if gran in {"flat", "hierarchical"}:
                    granularity = gran
            except (OSError, ValueError):
                pass
        return strategy, granularity

    def provisionPlugin(self, strategy: str, config_dir: Path) -> Path:
        """Install routing hook strictly under state config_dir/extensions."""
        plugin_dir = config_dir / "extensions" / "metaclaw-routing"
        routing_dir = (
            self.agent_root
            / "services"
            / "gateways"
            / "openclaw"
            / "modules"
            / "routing"
        )
        module_path = routing_dir / f"{strategy}.js"
        if not module_path.is_file():
            return plugin_dir
        manifest = {
            "id": "metaclaw-routing",
            "name": "MetaClaw Routing Hook",
            "description": "Lexical, semantic, and predictive LLM routing.",
            "configSchema": {
                "type": "object",
                "additionalProperties": False,
                "properties": {},
            },
        }
        plugin_dir.mkdir(parents=True, exist_ok=True)
        (plugin_dir / "openclaw.plugin.json").write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
        )
        (plugin_dir / "index.ts").write_text(
            module_path.read_text(encoding="utf-8"), encoding="utf-8"
        )
        helper = routing_dir / "lexical_predictive.js"
        if strategy == "semantic_predictive" and helper.is_file():
            (plugin_dir / "lexical_predictive.js").write_text(
                helper.read_text(encoding="utf-8"), encoding="utf-8"
            )
        return plugin_dir

    def _collectAllowedOrigins(self, port: str) -> List[str]:
        """Collect loopback and Tailscale HTTP/HTTPS Control UI origins."""
        origins = {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}
        try:
            res = self._ts_runner(
                ["tailscale", "status", "--json"],
                capture_output=True,
                text=True,
                check=True,
            )
            self_blk = (json.loads(res.stdout) or {}).get("Self") or {}
            for ip_addr in self_blk.get("TailscaleIPs") or []:
                origins.add(f"http://{ip_addr}:{port}")
            dns_name = str(self_blk.get("DNSName") or "").rstrip(".")
            if dns_name:
                origins.add(f"https://{dns_name}")
        except Exception:
            pass
        return sorted(origins)

    def applyBaselineConfig(
        self, data: MutableMapping[str, Any], settings: Mapping[str, str]
    ) -> None:
        """Configure gateway auth, TLS policy, plugins, and LiteLLM proxy."""
        gw_token = self.resolveGatewayToken(settings)
        proxy_key = str(settings.get("ACTIVE_PROXY_KEY") or "").strip()
        port = str(settings.get("OPENCLAW_PORT") or "18789")
        enable_dev = str(settings.get("METACLAW_ADMIN") or "false").lower() == "true"

        gw_cfg = self._setdefaultPath(data, ["gateway"])
        gw_cfg["mode"] = "local"
        trusted = list(gw_cfg.get("trustedProxies") or [])
        for cidr in ("127.0.0.1", "172.16.0.0/12", "100.64.0.0/10"):
            if cidr not in trusted:
                trusted.append(cidr)
        gw_cfg["trustedProxies"] = trusted
        gw_cfg.pop("tools", None)

        self._setdefaultPath(data, ["agents", "defaults", "experimental"])[
            "localModelLean"
        ] = False
        self._setdefaultPath(
            data, ["gateway", "http", "endpoints", "chatCompletions"]
        )["enabled"] = enable_dev

        cui = self._setdefaultPath(data, ["gateway", "controlUi"])
        merged_origins = sorted(
            set(cui.get("allowedOrigins") or []).union(
                self._collectAllowedOrigins(port)
            )
        )
        cui["allowedOrigins"] = merged_origins
        cui["allowInsecureAuth"] = not any(
            o.lower().startswith("https://") for o in merged_origins
        )
        self._setdefaultPath(data, ["gateway", "auth"])["token"] = gw_token
        self._applyToolsAndProviders(data, settings, proxy_key)

    def _applyToolsAndProviders(
        self,
        data: MutableMapping[str, Any],
        settings: Mapping[str, str],
        proxy_key: str,
    ) -> None:
        """Configure tool policies, SearXNG/routing plugins, and LiteLLM."""
        self._setdefaultPath(data, ["tools", "sessions"])["visibility"] = "all"
        self._setdefaultPath(data, ["tools", "agentToAgent"])["enabled"] = True
        self._setdefaultPath(data, ["tools", "loopDetection"])["enabled"] = True

        plugins = self._setdefaultPath(data, ["plugins"])
        plugins["enabled"] = True
        allow_list = list(plugins.get("allow") or [])
        for slug in ("metaclaw-routing", "searxng"):
            if slug not in allow_list:
                allow_list.append(slug)
        plugins["allow"] = allow_list

        srch_host = str(settings.get("ACTIVE_SEARCHER_HOST") or "").strip()
        gw_host = str(settings.get("ACTIVE_GATEWAY_HOST") or "").strip()
        srch_port = str(settings.get("SEARXNG_PORT") or "9003").strip()
        colocated = (not srch_host) or srch_host in (
            "127.0.0.1", "localhost", "active-searcher", gw_host,
        )
        searx_url = (
            "http://active-searcher:8080"
            if colocated
            else f"http://{srch_host}:{srch_port}"
        )
        entries = self._setdefaultPath(plugins, ["entries"])
        mc_entry = self._setdefaultPath(entries, ["metaclaw-routing"])
        mc_entry["enabled"] = True
        self._setdefaultPath(mc_entry, ["hooks"])["allowConversationAccess"] = True
        searx_entry = self._setdefaultPath(entries, ["searxng"])
        searx_entry["enabled"] = True
        self._setdefaultPath(searx_entry, ["config", "webSearch"])["baseUrl"] = searx_url
        self._setdefaultPath(data, ["tools", "web", "search"])["provider"] = "searxng"
        self._setdefaultPath(data, ["tools", "web", "fetch"])["enabled"] = True

        self._setdefaultPath(data, ["models", "pricing"])["enabled"] = False
        for prov_key in ("openai", "litellm"):
            prov = self._setdefaultPath(data, ["models", "providers", prov_key])
            prov["baseUrl"] = "http://active-proxy:4000/v1"
            prov["apiKey"] = proxy_key
            prov["timeoutSeconds"] = 600
        self._setdefaultPath(data, ["agents", "defaults"])["model"] = (
            "openai/medium-model"
        )

    @classmethod
    def _syncPersonaMarkdown(
        cls,
        workspace_dir: Path,
        agents_root: Path,
        yf: Path,
        agent_id: str,
        agent_scratch: Path,
    ) -> List[str]:
        """Sync root bootstrap and agent-specific Markdown into scratch."""
        agent_scratch.mkdir(parents=True, exist_ok=True)
        had_memory = (agent_scratch / "MEMORY.md").is_file()
        synced: List[str] = []

        for fname in cls.BOOTSTRAP_MD_FILES:
            if fname == "MEMORY.md" and had_memory:
                continue
            src = workspace_dir / fname
            if src.is_file():
                (agent_scratch / fname).write_bytes(src.read_bytes())
                synced.append(fname)

        overlay_dirs: List[Path] = []
        for cand in (yf.parent / yf.stem, agents_root / agent_id):
            if cand.is_dir() and cand not in overlay_dirs:
                overlay_dirs.append(cand)

        for odir in overlay_dirs:
            for src in sorted(odir.glob("*.md")):
                if not src.is_file():
                    continue
                if src.name == "MEMORY.md" and had_memory:
                    continue
                (agent_scratch / src.name).write_bytes(src.read_bytes())
                if src.name not in synced:
                    synced.append(src.name)
        return synced

    def _parseAgentYaml(
        self,
        yf: Path,
        agents_root: Path,
        scratch_dir: Path,
        workspace_dir: Optional[Path] = None,
    ) -> Optional[tuple[str, Dict[str, Any], Optional[Dict[str, Any]]]]:
        """Parse one agent YAML and sync its isolated scratch persona files."""
        raw_doc = yaml.safe_load(yf.read_text(encoding="utf-8"))
        if not isinstance(raw_doc, Mapping):
            return None
        rel_parts = yf.relative_to(agents_root).as_posix().split("/")
        name = Path(rel_parts[-1]).stem
        agent_id = (
            f"{'_'.join(rel_parts[:-1])}_{name}" if len(rel_parts) > 1 else name
        )
        ws_dir = workspace_dir if workspace_dir is not None else agents_root.parent
        self._syncPersonaMarkdown(
            ws_dir, agents_root, yf, agent_id, scratch_dir / agent_id
        )
        entry: Dict[str, Any] = {
            "id": agent_id,
            "workspace": f"~/.openclaw/scratch/{agent_id}",
        }
        if raw_doc.get("default") is True:
            entry["default"] = True
        if raw_doc.get("model"):
            m_name = str(raw_doc["model"])
            entry["model"] = m_name if "/" in m_name else f"openai/{m_name}"
        constraints = raw_doc.get("constraints") or {}
        if isinstance(constraints, Mapping):
            params: Dict[str, Any] = {}
            if "max_tokens" in constraints:
                params["maxTokens"] = constraints["max_tokens"]
            if "temperature" in constraints:
                params["temperature"] = constraints["temperature"]
            if params:
                entry["params"] = params
        entry["tools"], _ = self.resolveAgentTools(raw_doc.get("tools"))
        routing = raw_doc.get("routing")
        r_meta = dict(routing) if isinstance(routing, Mapping) else None
        return agent_id, entry, r_meta

    def discoverAgents(
        self,
        data: MutableMapping[str, Any],
        workspace_dir: Path,
        plugin_dir: Path,
        litellm_state_dir: Path,
        scratch_dir: Path,
        granularity: str = "flat",
    ) -> int:
        """Populate agents.list, evacuated scratch dirs, routing_meta, and YAML."""
        agents_root = workspace_dir / "agents"
        yaml_files = (
            sorted(
                p for p in agents_root.rglob("*.yaml")
                if not p.name.endswith(".template")
            )
            if agents_root.is_dir()
            else []
        )
        scratch_dir.mkdir(parents=True, exist_ok=True)
        yaml_ids: set[str] = set()
        yaml_entries: List[Dict[str, Any]] = []
        routing_meta: Dict[str, Dict[str, Any]] = {}
        yaml_has_default = False

        for yf in yaml_files:
            try:
                parsed = self._parseAgentYaml(yf, agents_root, scratch_dir)
            except Exception:
                continue
            if parsed is None:
                continue
            agent_id, entry, r_meta = parsed
            yaml_ids.add(agent_id)
            yaml_has_default = yaml_has_default or (entry.get("default") is True)
            yaml_entries.append(entry)
            if r_meta:
                routing_meta[agent_id] = r_meta

        agents_blk = self._setdefaultPath(data, ["agents"])
        merged: List[Dict[str, Any]] = []
        existing_default = False
        for existing in agents_blk.get("list") or []:
            if not isinstance(existing, Mapping) or existing.get("id") in yaml_ids:
                continue
            item = dict(existing)
            item.pop("fromFile", None)
            existing_default = existing_default or (item.get("default") is True)
            merged.append(item)

        if not yaml_has_default and not existing_default:
            lead = next(
                (e for e in yaml_entries if e["id"] in ("orchestrator", "orchestrator_lead")),
                None,
            )
            if lead is not None:
                lead["default"] = True
            elif yaml_entries:
                yaml_entries[0]["default"] = True
            else:
                merged.append({"id": "main", "default": True})

        merged.extend(yaml_entries)
        agents_blk["list"] = merged
        if plugin_dir.is_dir():
            (plugin_dir / "routing_meta.json").write_text(
                json.dumps(routing_meta, indent=2) + "\n", encoding="utf-8"
            )
        utterances = {
            aid: [str(meta["skill_signature"])]
            for aid, meta in routing_meta.items()
            if meta.get("skill_signature")
            and not (granularity == "hierarchical" and not meta.get("is_lead", False))
        }
        litellm_state_dir.mkdir(parents=True, exist_ok=True)
        (litellm_state_dir / "utterances-agents.yaml").write_text(
            yaml.safe_dump(utterances, default_flow_style=False), encoding="utf-8"
        )
        return len(yaml_ids)

    @classmethod
    def scrubLegacyPluginPaths(
        cls, data: MutableMapping[str, Any], settings: Mapping[str, str]
    ) -> None:
        """Remove obsolete openclaw.config.js load paths from plugins.load."""
        plugins = data.get("plugins")
        if not isinstance(plugins, MutableMapping):
            return
        home = str(settings.get("OPENCLAW_INTERNAL_HOME") or ("/home" + "/node"))
        stale = {
            "/root/.openclaw/openclaw.config.js",
            f"{home}/.openclaw/openclaw.config.js",
        }
        load_blk = plugins.get("load")
        if isinstance(load_blk, MutableMapping):
            kept = [p for p in (load_blk.get("paths") or []) if p not in stale]
            if kept:
                load_blk["paths"] = kept
            else:
                plugins.pop("load", None)

    def patch(self, config_dir: Optional[str | Path] = None) -> Dict[str, Any]:
        """Patch evacuated OpenClaw config, state plugins, and scratch dirs."""
        settings = self.loadRuntimeSettings()
        state_root = core.HostPaths.resolveAgentStateDir(
            self.agent_root, environ=settings
        )
        cfg_dir = (
            Path(config_dir).expanduser().resolve()
            if config_dir is not None
            else (state_root / "services" / "gateways" / "openclaw" / "config")
        )
        cfg_dir.mkdir(parents=True, exist_ok=True)
        (cfg_dir / "openclaw.config.js").unlink(missing_ok=True)

        workspace_dir = core.HostPaths.resolveWorkspace(
            self.agent_root, environ=settings
        )
        strategy, granularity = self.resolveRoutingProfile()
        plugin_dir = self.provisionPlugin(strategy, cfg_dir)

        cfg_path = cfg_dir / "openclaw.json"
        data: Dict[str, Any] = {}
        if cfg_path.is_file():
            try:
                loaded = json.loads(cfg_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    data = loaded
            except ValueError:
                data = {}

        self.applyBaselineConfig(data, settings)
        scratch_dir = state_root / "scratch"
        litellm_state = state_root / "services" / "proxies" / "litellm"
        count = self.discoverAgents(
            data, workspace_dir, plugin_dir, litellm_state, scratch_dir, granularity
        )
        self.scrubLegacyPluginPaths(data, settings)
        cfg_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        return {
            "config_path": str(cfg_path),
            "plugin_dir": str(plugin_dir),
            "scratch_dir": str(scratch_dir),
            "agent_count": count,
        }
