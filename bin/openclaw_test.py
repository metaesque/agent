#!/usr/bin/env python3
"""Zero-CWD OpenClaw Gateway routing tester backed by HostPaths and SecretStore."""

import argparse
import os
from pathlib import Path
import sys
from typing import Dict, Optional, Sequence

import requests
import yaml

_SCRIPT_DIR = Path(__file__).resolve().parent
_AGENT_ROOT = _SCRIPT_DIR.parent
for _py_dir in (
    _AGENT_ROOT / "lib" / "python",
    _AGENT_ROOT.parent / "core" / "lib" / "python",
):
    if _py_dir.is_dir() and str(_py_dir) not in sys.path:
        sys.path.insert(0, str(_py_dir))

from mxy.agent import core  # EnvInstantiator, HostPaths, SecretStore  # noqa: E402

DEFAULT_PROMPTS: Dict[str, str] = {
    "simple": "What is 2+2?",
    "medium": "Summarize the history of the Roman Empire in three sentences.",
    "complex": "Write a Python script that uses recursion to solve the Tower of Hanoi.",
    "frontier": "If I have three apples and you take away two, how many do I have?",
}

BYPASS_TOKENS = frozenset({"metaclaw_secure_bypass_token"})


def loadLocalEnv(agent_root: Path) -> None:
    """Populate gateway defaults from SecretStore and evacuated state .env."""
    store = core.SecretStore(agent_root=agent_root)
    state_root = core.HostPaths.resolveAgentStateDir(agent_root)
    gw_dir = agent_root / "services" / "gateways" / "openclaw"

    for scope_dir in (gw_dir, agent_root):
        for key, val in store.loadScope(scope_dir).items():
            if key not in os.environ and val is not None:
                os.environ[key] = str(val)

    for env_file in (
        state_root / "services" / "gateways" / "openclaw" / ".env",
        state_root / ".env",
        state_root / ".env.cluster",
        gw_dir / ".env",
        agent_root / ".env",
    ):
        if not env_file.is_file():
            continue
        for raw_line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw_line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip("\"' "))


def resolveTestPrompt(agent_root: Path, agent_arg: str, prompt_type: str) -> str:
    """Resolve agent-specific YAML test prompt from METACLAW_WORKSPACE."""
    agent_name = (
        "orchestrator" if agent_arg == "openclaw" else agent_arg.split("/", 1)[-1]
    )
    agents_dir = core.HostPaths.resolveWorkspace(agent_root) / "agents"
    if agents_dir.is_dir():
        for yf in sorted(agents_dir.rglob("*.yaml")):
            rel_parts = yf.relative_to(agents_dir).as_posix().split("/")
            stem = yf.stem
            cand_id = (
                f"{'_'.join(rel_parts[:-1])}_{stem}" if len(rel_parts) > 1 else stem
            )
            if cand_id not in (agent_name, stem) and stem != agent_name:
                continue
            try:
                doc = yaml.safe_load(yf.read_text(encoding="utf-8")) or {}
                for item in doc.get("tests") or []:
                    t_mod = str(item.get("model") or "").replace("-model", "")
                    if t_mod == prompt_type and item.get("prompt"):
                        return str(item["prompt"])
            except Exception:
                pass
    return DEFAULT_PROMPTS[prompt_type]


def buildParser() -> argparse.ArgumentParser:
    """Build zero-CWD CLI argument parser for openclaw_test.py."""
    parser = argparse.ArgumentParser(description="OpenClaw Gateway Routing Tester")
    parser.add_argument(
        "-t",
        "--type",
        choices=["simple", "medium", "complex", "frontier"],
        default="simple",
        help="Complexity tier prompt to simulate.",
    )
    parser.add_argument(
        "-p",
        "--prompt",
        default=None,
        help="Optional explicit user prompt overriding YAML tier test prompts.",
    )
    parser.add_argument(
        "-a",
        "--agent",
        default="openclaw",
        help="Target agent ID (defaults to global openclaw entry).",
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Override gateway host IP (defaults to 127.0.0.1).",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=180,
        help="HTTP completion timeout in seconds (defaults to 180).",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Send one test completion request to OpenClaw Gateway and print route."""
    args = buildParser().parse_args(argv)
    agent_root = core.HostPaths.inferAgentRoot(__file__)
    loadLocalEnv(agent_root)

    token = str(os.getenv("OPENCLAW_GATEWAY_TOKEN") or "").strip()
    port = os.getenv("OPENCLAW_PORT", "18789")
    invalid = (
        not token
        or token.startswith(core.HostPaths.PLACEHOLDER_PREFIX)
        or token in core.EnvInstantiator.POISONED_VALUES
        or token in BYPASS_TOKENS
    )
    if invalid:
        print(
            "FATAL: OPENCLAW_GATEWAY_TOKEN not found or invalid in SecretStore or env."
        )
        return 1

    prompt_text = (
        str(args.prompt).strip()
        if args.prompt
        else resolveTestPrompt(agent_root, args.agent, args.type)
    )
    label = "CUSTOM" if args.prompt else args.type.upper()
    url = f"http://{args.host}:{port}/v1/chat/completions"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    payload = {
        "model": args.agent,
        "messages": [{"role": "user", "content": prompt_text}],
        "temperature": 0.1,
    }
    print(f"--- Sending {label} request to {url} (agent={args.agent}) ---")
    try:
        resp = requests.post(
            url, headers=headers, json=payload, timeout=max(5, int(args.timeout))
        )
        if resp.status_code != 200:
            print(f"FAILURE: HTTP {resp.status_code}\n{resp.text}")
            return 1
        data = resp.json()
        print(f"SUCCESS (Resolved to: {data.get('model', 'unknown')})")
        print("-" * 40)
        print(data["choices"][0]["message"]["content"])
        print("-" * 40)
        return 0
    except Exception as exc:
        print(f"ERROR: Connection failed on port {port}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
