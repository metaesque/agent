#!/usr/bin/env python3
"""Zero-CWD OpenClaw config, plugin, and semantic utterance state patcher."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any, Dict, List, Mapping, MutableMapping, Optional, Sequence
import yaml

_SERVICE_DIR = Path(__file__).resolve().parent
_AGENT_ROOT = _SERVICE_DIR.parents[2]
for _py_dir in (
    _AGENT_ROOT / "lib" / "python",
    _AGENT_ROOT.parent / "core" / "lib" / "python",
):
    if _py_dir.is_dir() and str(_py_dir) not in sys.path:
        sys.path.insert(0, str(_py_dir))

from mxy.agent import core  # HostPaths, SecretStore  # noqa: E402

HANDLED_YAML_KEYS = frozenset(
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


def resolveAgentTools(
    raw_tools: Any,
    enabled_plugins: Sequence[str] = ("searxng",),
) -> tuple[Dict[str, Any], List[str]]:
    """Map YAML tools to callable OpenClaw IDs or minimal toolless profile."""
    registered = {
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
    if "searxng" in enabled_plugins:
        registered.add("web_search")

    aliases: Mapping[str, Sequence[str]] = {
        "read_workspace_file": ("read",),
        "write_workspace_file": ("write", "edit"),
        "file_write": ("write", "edit"),
        "execute_shell_command": ("exec",),
        "run_python_script": ("exec",),
        "run_test_suite": ("exec",),
        "extract_url_text": ("web_fetch",),
    }

    declared: List[str] = []
    for item in raw_tools or []:
        if isinstance(item, str) and item.strip():
            declared.append(item.strip())
        elif isinstance(item, Mapping) and item.get("name"):
            declared.append(str(item["name"]).strip())

    allowed: List[str] = []
    pruned: List[str] = []
    for name in declared:
        mapped = aliases.get(name, (name,))
        matched = [t for t in mapped if t in registered]
        if matched:
            for tool_id in matched:
                if tool_id not in allowed:
                    allowed.append(tool_id)
        elif name not in pruned:
            pruned.append(name)

    if not allowed:
        return {"profile": "minimal"}, pruned

    tools_cfg: Dict[str, Any] = {"profile": "full", "allow": allowed}
    if "sessions_send" in allowed and "sessions_spawn" not in allowed:
        tools_cfg["deny"] = ["sessions_spawn"]
    return tools_cfg, pruned

def buildParser() -> argparse.ArgumentParser:
    """Build zero-CWD CLI parser for OpenClaw gateway state patching."""
    parser = argparse.ArgumentParser(
        description="Patch evacuated OpenClaw config, plugins, and utterances."
    )
    parser.add_argument(
        "--config-dir",
        default=None,
        help="Optional explicit override for OpenClaw config directory.",
    )
    return parser


def setdefaultPath(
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


def _readDotenv(env_file: Path, env_map: Dict[str, str]) -> None:
    """Populate unset keys in env_map from a simple KEY=VALUE dotenv file."""
    if not env_file.is_file():
        return
    for raw_line in env_file.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        clean_k = key.strip()
        if clean_k and clean_k not in env_map:
            env_map[clean_k] = val.strip().strip("\"'")


def loadRuntimeSettings(agent_root: Path) -> Dict[str, str]:
    """Merge process environment, evacuated state dotenvs, and SecretStore."""
    merged: Dict[str, str] = dict(os.environ)
    state_root = core.HostPaths.resolveAgentStateDir(agent_root, environ=merged)
    gw_src = agent_root / "services" / "gateways" / "openclaw"
    prx_src = agent_root / "services" / "proxies" / "litellm"
    srch_src = agent_root / "services" / "searchers" / "searxng"

    for dotenv in (
        state_root / "services" / "gateways" / "openclaw" / ".env",
        state_root / "services" / "proxies" / "litellm" / ".env",
        state_root / "services" / "searchers" / "searxng" / ".env",
        state_root / ".env",
        state_root / ".env.cluster",
        gw_src / ".env",
        prx_src / ".env",
        agent_root / ".env",
        agent_root / ".env.cluster",
    ):
        _readDotenv(dotenv, merged)

    store = core.SecretStore(agent_root=agent_root, environ=merged)
    for scope in (gw_src, prx_src, srch_src, agent_root):
        for k, v in store.loadScope(scope).items():
            if k not in merged and v is not None:
                merged[str(k)] = str(v)
    return merged


def resolveRoutingProfile(agent_root: Path) -> tuple[str, str]:
    """Return active OpenClaw plugin strategy and semantic granularity."""
    prof_path = core.HostPaths.resolveProfilePath(agent_root)
    valid_strategies = {
        "pass_through",
        "lexical_predictive",
        "semantic_predictive",
    }
    strategy = "lexical_predictive"
    granularity = "flat"
    if prof_path.is_file():
        try:
            prof = json.loads(prof_path.read_text(encoding="utf-8"))
            raw = str(prof.get("routing_strategy") or "").strip()
            if raw in valid_strategies:
                strategy = raw
            gran_raw = str(prof.get("semantic_granularity") or "").strip()
            if gran_raw in {"flat", "hierarchical"}:
                granularity = gran_raw
        except (OSError, ValueError):
            pass
    return strategy, granularity


def provisionWorkspacePlugin(
    workspace_dir: Path,
    strategy: str,
    config_dir: Optional[Path] = None,
) -> Path:
    """Install selected routing hook into global config and workspace extensions."""
    ws_plugin_dir = (
        workspace_dir / ".openclaw" / "extensions" / "metaclaw-routing"
    )
    target_dirs = [ws_plugin_dir]
    if config_dir is not None:
        cfg_plugin_dir = config_dir / "extensions" / "metaclaw-routing"
        if cfg_plugin_dir != ws_plugin_dir:
            target_dirs.insert(0, cfg_plugin_dir)

    routing_dir = _SERVICE_DIR / "modules" / "routing"
    module_path = routing_dir / f"{strategy}.js"
    if module_path.is_file():
        manifest_txt = (
            json.dumps(
                {
                    "id": "metaclaw-routing",
                    "name": "MetaClaw Routing Hook",
                    "description": "Lexical, semantic, and predictive LLM routing.",
                    "configSchema": {
                        "type": "object",
                        "additionalProperties": False,
                        "properties": {},
                    },
                },
                indent=2,
            )
            + "\n"
        )
        hook_txt = module_path.read_text(encoding="utf-8")
        lexical_helper = routing_dir / "lexical_predictive.js"
        helper_txt = (
            lexical_helper.read_text(encoding="utf-8")
            if strategy == "semantic_predictive" and lexical_helper.is_file()
            else None
        )
        for p_dir in target_dirs:
            p_dir.mkdir(parents=True, exist_ok=True)
            (p_dir / "openclaw.plugin.json").write_text(
                manifest_txt, encoding="utf-8"
            )
            (p_dir / "index.ts").write_text(hook_txt, encoding="utf-8")
            if helper_txt is not None:
                (p_dir / "lexical_predictive.js").write_text(
                    helper_txt, encoding="utf-8"
                )
        print(
            f"SUCCESS: Provisioned Native Plugin '{strategy}' "
            f"in {target_dirs[0]}."
        )
    return target_dirs[0]


def _collectAllowedOrigins(port: str) -> List[str]:
    """Collect loopback and live Tailscale HTTP/HTTPS Control UI origins."""
    origins = {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}
    try:
        res = subprocess.run(
            ["tailscale", "status", "--json"],
            capture_output=True,
            text=True,
            check=True,
        )
        ts_data = json.loads(res.stdout)
        self_blk = ts_data.get("Self") or {}
        for ip_addr in self_blk.get("TailscaleIPs") or []:
            origins.add(f"http://{ip_addr}:{port}")
        dns_name = str(self_blk.get("DNSName") or "").rstrip(".")
        if dns_name:
            origins.add(f"https://{dns_name}")
    except Exception:
        pass
    return sorted(origins)


def applyBaselineGatewayConfig(
    data: MutableMapping[str, Any], settings: Mapping[str, str]
) -> None:
    """Configure gateway auth, proxies, hooks, offline pricing, and LiteLLM."""
    port = str(settings.get("OPENCLAW_PORT") or "18789")
    proxy_key = str(
        settings.get("ACTIVE_PROXY_KEY") or "metaclaw_secure_bypass_token"
    )
    enable_dev = str(settings.get("METACLAW_ADMIN") or "false").lower() == "true"

    gw_cfg = setdefaultPath(data, ["gateway"])
    gw_cfg["mode"] = "local"
    trusted = list(gw_cfg.get("trustedProxies") or [])
    for proxy_cidr in ("127.0.0.1", "172.16.0.0/12", "100.64.0.0/10"):
        if proxy_cidr not in trusted:
            trusted.append(proxy_cidr)
    gw_cfg["trustedProxies"] = trusted

    setdefaultPath(data, ["agents", "defaults", "experimental"])[
        "localModelLean"
    ] = False
    chat_ep = setdefaultPath(
        data, ["gateway", "http", "endpoints", "chatCompletions"]
    )
    chat_ep["enabled"] = enable_dev
    if enable_dev:
        print("WARNING: Developer APIs (chatCompletions) enabled via METACLAW_ADMIN.")
    else:
        print("SECURE: Developer APIs (chatCompletions) disabled.")

    cui = setdefaultPath(data, ["gateway", "controlUi"])
    cui["allowInsecureAuth"] = True
    existing_origins = set(cui.get("allowedOrigins") or [])
    cui["allowedOrigins"] = sorted(
        existing_origins.union(_collectAllowedOrigins(port))
    )
    setdefaultPath(data, ["gateway", "auth"])["token"] = proxy_key

    if "tools" in gw_cfg:
        del gw_cfg["tools"]

    setdefaultPath(data, ["tools", "sessions"])["visibility"] = "all"
    setdefaultPath(data, ["tools", "agentToAgent"])["enabled"] = True
    setdefaultPath(data, ["tools", "loopDetection"])["enabled"] = True

    plugins = setdefaultPath(data, ["plugins"])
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
        "127.0.0.1",
        "localhost",
        "active-searcher",
        gw_host,
    )
    searx_url = (
        "http://active-searcher:8080"
        if colocated
        else f"http://{srch_host}:{srch_port}"
    )
    entries = setdefaultPath(plugins, ["entries"])
    mc_entry = setdefaultPath(entries, ["metaclaw-routing"])
    mc_entry["enabled"] = True
    setdefaultPath(mc_entry, ["hooks"])["allowConversationAccess"] = True
    searx_entry = setdefaultPath(entries, ["searxng"])
    searx_entry["enabled"] = True
    setdefaultPath(searx_entry, ["config", "webSearch"])["baseUrl"] = searx_url
    setdefaultPath(data, ["tools", "web", "search"])["provider"] = "searxng"
    setdefaultPath(data, ["tools", "web", "fetch"])["enabled"] = True

    setdefaultPath(data, ["models", "pricing"])["enabled"] = False
    for prov_key in ("openai", "litellm"):
        prov = setdefaultPath(data, ["models", "providers", prov_key])
        prov["baseUrl"] = "http://active-proxy:4000/v1"
        prov["apiKey"] = proxy_key
        prov["timeoutSeconds"] = 600
    setdefaultPath(data, ["agents", "defaults"])["model"] = "openai/medium-model"


def _parseAgentYaml(
    yf: Path, agents_root: Path
) -> Optional[tuple[str, Dict[str, Any], Optional[Dict[str, Any]]]]:
    """Parse one workspace agent YAML definition into an OpenClaw entry."""
    raw_doc = yaml.safe_load(yf.read_text(encoding="utf-8"))
    if not isinstance(raw_doc, Mapping):
        return None
    rel_parts = yf.relative_to(agents_root).as_posix().split("/")
    name = Path(rel_parts[-1]).stem
    if len(rel_parts) > 1:
        team_dirs = rel_parts[:-1]
        team_path = "/".join(team_dirs)
        agent_id = f"{'_'.join(team_dirs)}_{name}"
        ws_ref = f"~/.openclaw/workspace/agents/{team_path}/{name}"
        abs_ws = agents_root / team_path / name
    else:
        agent_id = name
        ws_ref = f"~/.openclaw/workspace/agents/{name}"
        abs_ws = agents_root / name
    abs_ws.mkdir(parents=True, exist_ok=True)

    entry: Dict[str, Any] = {"id": agent_id, "workspace": ws_ref}
    if raw_doc.get("default") is True:
        entry["default"] = True
    if raw_doc.get("model"):
        m_name = str(raw_doc["model"])
        entry["model"] = m_name if "/" in m_name else f"openai/{m_name}"

    constraints = raw_doc.get("constraints") or {}
    params: Dict[str, Any] = {}
    if isinstance(constraints, Mapping):
        if "max_tokens" in constraints:
            params["maxTokens"] = constraints["max_tokens"]
        if "temperature" in constraints:
            params["temperature"] = constraints["temperature"]
    if params:
        entry["params"] = params

    tools_cfg, pruned_tools = resolveAgentTools(raw_doc.get("tools"))
    entry["tools"] = tools_cfg
    if pruned_tools:
        joined = ", ".join(pruned_tools)
        print(
            f"[Notice] {agent_id}: pruned unregistered tools ({joined}); "
            f"profile={tools_cfg['profile']}."
        )

    unhandled = set(raw_doc.keys()) - HANDLED_YAML_KEYS
    if unhandled:
        lines = yf.read_text(encoding="utf-8").splitlines()
        for u_key in sorted(unhandled):
            for idx, line in enumerate(lines, 1):
                if line.strip().startswith(f"{u_key}:"):
                    print(
                        f"[Warning] {yf.name}:{idx} - Unhandled key "
                        f"'{u_key}' will be ignored by OpenClaw."
                    )
                    break

    routing = raw_doc.get("routing")
    r_meta = dict(routing) if isinstance(routing, Mapping) else None
    return agent_id, entry, r_meta


def discoverAgentsAndUtterances(
    data: MutableMapping[str, Any],
    workspace_dir: Path,
    plugin_dir: Path,
    litellm_state_dir: Path,
    granularity: str,
) -> int:
    """Populate agents.list, routing_meta.json, and state utterances YAML."""
    agents_root = workspace_dir / "agents"
    yaml_files = (
        sorted(
            p
            for p in agents_root.rglob("*.yaml")
            if not p.name.endswith(".template")
        )
        if agents_root.is_dir()
        else []
    )
    yaml_ids: set[str] = set()
    yaml_entries: List[Dict[str, Any]] = []
    routing_meta: Dict[str, Dict[str, Any]] = {}
    yaml_has_default = False

    for yf in yaml_files:
        try:
            parsed = _parseAgentYaml(yf, agents_root)
        except Exception as exc:
            print(f"Warning: Could not process {yf}: {exc}")
            continue
        if parsed is None:
            continue
        agent_id, entry, r_meta = parsed
        yaml_ids.add(agent_id)
        if entry.get("default") is True:
            yaml_has_default = True
        yaml_entries.append(entry)
        if r_meta:
            routing_meta[agent_id] = r_meta

    agents_blk = setdefaultPath(data, ["agents"])
    merged_list: List[Dict[str, Any]] = []
    existing_default = False
    for existing in agents_blk.get("list") or []:
        if not isinstance(existing, Mapping):
            continue
        item = dict(existing)
        if item.get("id") in yaml_ids:
            continue
        item.pop("fromFile", None)
        if item.get("default") is True:
            existing_default = True
        merged_list.append(item)

    if not yaml_has_default and not existing_default:
        lead = next(
            (e for e in yaml_entries if e["id"] == "orchestrator_lead"), None
        )
        if lead is not None:
            lead["default"] = True
        elif yaml_entries:
            yaml_entries[0]["default"] = True
        else:
            merged_list.append({"id": "main", "default": True})

    merged_list.extend(yaml_entries)
    agents_blk["list"] = merged_list

    meta_txt = json.dumps(routing_meta, indent=2) + "\n"
    ws_ext = workspace_dir / ".openclaw" / "extensions" / "metaclaw-routing"
    for ext_dir in {plugin_dir, ws_ext}:
        if ext_dir.is_dir():
            (ext_dir / "routing_meta.json").write_text(
                meta_txt, encoding="utf-8"
            )

    utterances: Dict[str, List[str]] = {}
    for agent_id, meta in routing_meta.items():
        sig = meta.get("skill_signature")
        if sig and not (
            granularity == "hierarchical" and not meta.get("is_lead", False)
        ):
            utterances[agent_id] = [str(sig)]

    litellm_state_dir.mkdir(parents=True, exist_ok=True)
    utt_path = litellm_state_dir / "utterances-agents.yaml"
    utt_path.write_text(
        yaml.safe_dump(utterances, default_flow_style=False), encoding="utf-8"
    )
    print(
        f"SUCCESS: Auto-generated {utt_path} with "
        f"{len(utterances)} semantic skill signatures."
    )
    return len(yaml_ids)


def scrubLegacyPluginPaths(
    data: MutableMapping[str, Any], settings: Mapping[str, str]
) -> None:
    """Remove obsolete openclaw.config.js load paths while keeping active plugins."""
    plugins = data.get("plugins")
    if not isinstance(plugins, MutableMapping):
        return
    internal_home = str(
        settings.get("OPENCLAW_INTERNAL_HOME") or ("/home" + "/node")
    )
    stale_js = {
        "/root/.openclaw/openclaw.config.js",
        f"{internal_home}/.openclaw/openclaw.config.js",
    }
    load_blk = plugins.get("load")
    if isinstance(load_blk, MutableMapping):
        paths = [p for p in (load_blk.get("paths") or []) if p not in stale_js]
        if paths:
            load_blk["paths"] = paths
        else:
            plugins.pop("load", None)


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Patch OpenClaw state config, global/workspace plugins, and utterances YAML."""
    args = buildParser().parse_args(argv)
    agent_root = core.HostPaths.inferAgentRoot(_SERVICE_DIR)
    settings = loadRuntimeSettings(agent_root)

    state_root = core.HostPaths.resolveAgentStateDir(
        agent_root, environ=settings
    )
    config_dir = (
        Path(args.config_dir).expanduser().resolve()
        if args.config_dir
        else (state_root / "services" / "gateways" / "openclaw" / "config")
    )
    config_dir.mkdir(parents=True, exist_ok=True)
    (config_dir / "openclaw.config.js").unlink(missing_ok=True)

    workspace_dir = core.HostPaths.resolveWorkspace(
        agent_root, environ=settings
    )
    strategy, granularity = resolveRoutingProfile(agent_root)
    plugin_dir = provisionWorkspacePlugin(
        workspace_dir, strategy, config_dir=config_dir
    )

    cfg_path = config_dir / "openclaw.json"
    data: Dict[str, Any] = {}
    if cfg_path.is_file():
        try:
            loaded = json.loads(cfg_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data = loaded
        except ValueError:
            data = {}

    applyBaselineGatewayConfig(data, settings)
    litellm_state = state_root / "services" / "proxies" / "litellm"
    agent_count = discoverAgentsAndUtterances(
        data, workspace_dir, plugin_dir, litellm_state, granularity
    )
    scrubLegacyPluginPaths(data, settings)

    cfg_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(
        f"SUCCESS: Patched {cfg_path} and discovered {agent_count} YAML agents."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
