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
    return _makePatcher().resolveAgentTools(
        raw_tools, enabled_plugins=enabled_plugins
    )

def _makePatcher(agent_root: Optional[Path] = None) -> Any:
    """Construct a GatewayConfigPatcher bound to agent_root."""
    from mxy.agent import services  # GatewayConfigPatcher

    root = agent_root if agent_root is not None else _AGENT_ROOT
    return services.GatewayConfigPatcher(agent_root=root)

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



def loadRuntimeSettings(agent_root: Path) -> Dict[str, str]:
    """Merge process environment, evacuated state dotenvs, and SecretStore."""
    return _makePatcher(agent_root).loadRuntimeSettings()


def resolveRoutingProfile(agent_root: Path) -> tuple[str, str]:
    """Return active OpenClaw plugin strategy and semantic granularity."""
    return _makePatcher(agent_root).resolveRoutingProfile()


def provisionWorkspacePlugin(
    workspace_dir: Path,
    strategy: str,
    config_dir: Optional[Path] = None,
) -> Path:
    """Install routing hook strictly under state config_dir/extensions."""
    _ = workspace_dir
    if config_dir is None:
        state_root = core.HostPaths.resolveAgentStateDir(_AGENT_ROOT)
        cfg_dir = state_root / "services" / "gateways" / "openclaw" / "config"
    else:
        cfg_dir = config_dir
    plugin_dir = _makePatcher(_AGENT_ROOT).provisionPlugin(strategy, cfg_dir)
    print(f"SUCCESS: Provisioned Native Plugin '{strategy}' in {plugin_dir}.")
    return plugin_dir



def applyBaselineGatewayConfig(
    data: MutableMapping[str, Any], settings: Mapping[str, str]
) -> None:
    """Configure gateway auth, TLS policy, hooks, offline pricing, and proxy."""
    _makePatcher(_AGENT_ROOT).applyBaselineConfig(data, settings)



def discoverAgentsAndUtterances(
    data: MutableMapping[str, Any],
    workspace_dir: Path,
    plugin_dir: Path,
    litellm_state_dir: Path,
    granularity: str = "flat",
    scratch_dir: Optional[Path] = None,
) -> int:
    """Populate agents.list, evacuated scratch dirs, routing_meta, and YAML."""
    target_scratch = (
        scratch_dir
        if scratch_dir is not None
        else (litellm_state_dir.parent / "scratch")
    )
    count = _makePatcher(_AGENT_ROOT).discoverAgents(
        data,
        workspace_dir,
        plugin_dir,
        litellm_state_dir,
        target_scratch,
        granularity=granularity,
    )
    print(
        f"SUCCESS: Patched {count} agent(s) with scratch under {target_scratch}."
    )
    return count


def scrubLegacyPluginPaths(
    data: MutableMapping[str, Any], settings: Mapping[str, str]
) -> None:
    """Remove obsolete openclaw.config.js load paths while keeping active plugins."""
    _makePatcher(_AGENT_ROOT).scrubLegacyPluginPaths(data, settings)


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Patch OpenClaw state config, state plugins, scratch, and utterances."""
    args = buildParser().parse_args(argv)
    agent_root = core.HostPaths.inferAgentRoot(_SERVICE_DIR)
    res = _makePatcher(agent_root).patch(config_dir=args.config_dir)
    print(
        f"SUCCESS: Patched {res['config_path']} and discovered "
        f"{res['agent_count']} YAML agents."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
