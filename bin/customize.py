#!/usr/bin/env python3
"""Zero-CWD interactive CLI to customize routing strategy and host paths."""

import argparse
import json
from pathlib import Path
import socket
import sys
from typing import Any, Callable, Dict, Optional, Sequence

_SCRIPT_DIR = Path(__file__).resolve().parent
_AGENT_ROOT = _SCRIPT_DIR.parent
for _py_dir in (
    _AGENT_ROOT / "lib" / "python",
    _AGENT_ROOT.parent / "core" / "lib" / "python",
):
    if _py_dir.is_dir() and str(_py_dir) not in sys.path:
        sys.path.insert(0, str(_py_dir))

from mxy.agent import core  # EnvInstantiator, HostPaths, SecretStore  # noqa: E402


def promptRoutingStrategy(
    profile: Dict[str, Any], input_fn: Callable[[str], str] = input
) -> str:
    """Prompt operator for OpenClaw prompt routing strategy and granularity."""
    print("\nSelect Prompt Routing Strategy for OpenClaw:")
    print("  [1] Lexical + Predictive (Uses local Judge Model to score complexity)")
    print("  [2] Pass-Through (Rigid 1:1 mapping based entirely on YAML profiles)")
    print("  [3] Semantic-Predictive (Hybrid Vector + LLM Judge Routing)")
    choices = {
        "": "lexical_predictive",
        "1": "lexical_predictive",
        "2": "pass_through",
        "3": "semantic_predictive",
    }
    while True:
        pick = input_fn("Enter choice [1]: ").strip()
        if pick in choices:
            strategy = choices[pick]
            break
        print("Invalid choice.")

    profile["routing_strategy"] = strategy
    if strategy == "semantic_predictive":
        print("\nSelect Semantic Granularity:")
        print("  [1] Hierarchical Semantic Routing (Team Leads only)")
        print("  [2] Flat Semantic Routing (All team members and leads)")
        while True:
            g_pick = input_fn("Enter choice [1]: ").strip()
            if g_pick in ("", "1"):
                profile["semantic_granularity"] = "hierarchical"
                break
            if g_pick == "2":
                profile["semantic_granularity"] = "flat"
                break
            print("Invalid choice.")
    return strategy


def promptHostPaths(
    agent_root: Path, input_fn: Callable[[str], str] = input
) -> tuple[Path, Path]:
    """Prompt operator for persistent workspace and METACLAW_CONFIG paths."""
    default_ws = core.HostPaths.resolveWorkspace(agent_root)
    print(f"\nEnter persistent MetaClaw workspace path [{default_ws}]: ")
    raw_ws = input_fn("> ").strip()
    ws_path = Path(raw_ws).expanduser().resolve() if raw_ws else default_ws
    if ws_path.exists():
        print(f"  -> Workspace exists at {ws_path}. Preserving user data.")
    else:
        print(f"  -> Workspace does not exist at {ws_path}; provision manually.")

    default_cfg = core.HostPaths.resolveConfigDir(agent_root)
    print(f"\nEnter persistent MetaClaw configuration path [{default_cfg}]: ")
    raw_cfg = input_fn("> ").strip()
    cfg_path = Path(raw_cfg).expanduser().resolve() if raw_cfg else default_cfg
    if cfg_path.exists():
        print(f"  -> Configuration exists at {cfg_path}. Preserving user data.")
    else:
        print(f"  -> Creating empty config directory structure: {cfg_path}")
        for sub in core.EnvInstantiator.CONFIG_SUBDIRS:
            (cfg_path / sub).mkdir(parents=True, exist_ok=True)
    return ws_path, cfg_path


def buildParser() -> argparse.ArgumentParser:
    """Build zero-CWD CLI argument parser for customize.py."""
    parser = argparse.ArgumentParser(
        description="Customize MetaClaw routing strategy and host directories."
    )
    parser.add_argument("--profile", default=None, help="Override profile.json path.")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Run interactive Control-plane routing and directory customization."""
    args = buildParser().parse_args(argv)
    agent_root = core.HostPaths.inferAgentRoot(__file__)
    profile_path = core.HostPaths.resolveProfilePath(
        agent_root, profile_path=args.profile
    )
    if not profile_path.is_file():
        print(f"Error: profile.json not found at {profile_path}. Run setup first.")
        return 1

    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    hostname = socket.gethostname()
    my_node = next(
        (n for n in profile.get("nodes", []) if n.get("hostname") == hostname),
        None,
    )
    if not my_node:
        print(f"Error: Node '{hostname}' not found in {profile_path}.")
        return 1

    if "control" not in my_node.get("planes", []):
        print("Node does not operate the Control plane. Skipping customizations.")
        return 0

    strategy = promptRoutingStrategy(profile)
    dest_prof = (
        profile_path
        if args.profile
        else (core.HostPaths.resolveAgentStateDir(agent_root) / "profile.json")
    )
    dest_prof.parent.mkdir(parents=True, exist_ok=True)
    dest_prof.write_text(json.dumps(profile, indent=2) + "\n", encoding="utf-8")
    if not args.profile and (agent_root / "profile.json") != dest_prof:
        (agent_root / "profile.json").unlink(missing_ok=True)
    print(f"  -> Routing Strategy saved: {strategy}")

    ws_path, cfg_path = promptHostPaths(agent_root)
    store = core.SecretStore(agent_root=agent_root)
    env_data = store.loadScope(agent_root, migrate_legacy=True, delete_legacy=True)
    env_data["METACLAW_WORKSPACE"] = str(ws_path)
    env_data["METACLAW_CONFIG"] = str(cfg_path)
    store.saveScope(agent_root, env_data, remove_legacy=True)
    print("  -> Paths saved to isolated MetaClaw SecretStore.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
