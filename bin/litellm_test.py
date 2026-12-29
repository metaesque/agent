#!/usr/bin/env python3
"""Zero-CWD LiteLLM proxy routing tester backed by isolated SecretStore."""

import argparse
import os
from pathlib import Path
import sys
from typing import Dict, MutableMapping, Optional, Sequence

import requests

_SCRIPT_DIR = Path(__file__).resolve().parent
_AGENT_ROOT = _SCRIPT_DIR.parent
for _py_dir in (
    _AGENT_ROOT / "lib" / "python",
    _AGENT_ROOT.parent / "core" / "lib" / "python",
):
    if _py_dir.is_dir() and str(_py_dir) not in sys.path:
        sys.path.insert(0, str(_py_dir))

from mxy.agent import core  # HostPaths, SecretStore  # noqa: E402

PROMPTS: Dict[str, str] = {
    "simple": "What is 2+2?",
    "medium": "Summarize the history of the Roman Empire in three sentences.",
    "complex": "Write a Python script using recursion to solve the Tower of Hanoi.",
    "frontier": (
        "If I have three apples and you take away two, how many apples do I "
        "have left? Explain the logic."
    ),
}

MODEL_MAP: Dict[str, str] = {
    "simple": "simple-model",
    "medium": "medium-model",
    "complex": "complex-model",
    "frontier": "frontier-model",
}

DEFAULT_TIMEOUTS: Dict[str, int] = {
    "simple": 30,
    "medium": 60,
    "complex": 180,
    "frontier": 30,
}


def loadDotenvFile(env_path: Path, target_env: MutableMapping[str, str]) -> None:
    """Populate missing keys in target_env from a simple KEY=VALUE dotenv file."""
    if not env_path.is_file():
        return
    try:
        lines = env_path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return
    for raw_line in lines:
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        clean_key = key.strip()
        if clean_key and clean_key not in target_env:
            target_env[clean_key] = val.strip("\"' ")


def loadProxyEnv(
    agent_root: Path,
    target_env: Optional[MutableMapping[str, str]] = None,
) -> MutableMapping[str, str]:
    """Load LiteLLM proxy credentials from SecretStore and state/repo .env files."""
    env_out = target_env if target_env is not None else os.environ
    store = core.SecretStore(agent_root=agent_root, environ=env_out)
    litellm_dir = agent_root / "services" / "proxies" / "litellm"
    state_agent = core.HostPaths.resolveStateDir(agent_root, environ=env_out) / "agent"
    state_litellm = state_agent / "services" / "proxies" / "litellm"

    for scope_dir in (litellm_dir, agent_root):
        for key, val in store.loadScope(scope_dir).items():
            if key not in env_out and val is not None:
                env_out[str(key)] = str(val)

    for dotenv_path in (
        state_litellm / ".env",
        state_agent / ".env",
        state_agent / ".env.cluster",
        litellm_dir / ".env",
        agent_root / ".env",
        agent_root / ".env.cluster",
    ):
        loadDotenvFile(dotenv_path, env_out)
    return env_out


def buildParser() -> argparse.ArgumentParser:
    """Build zero-CWD argument parser for LiteLLM proxy routing verification."""
    parser = argparse.ArgumentParser(description="LiteLLM Proxy Routing Tester")
    parser.add_argument(
        "-t",
        "--type",
        choices=["simple", "medium", "complex", "frontier"],
        default="simple",
        help="Prompt complexity tier to dispatch through LiteLLM.",
    )
    parser.add_argument(
        "-w",
        "--timeout",
        type=int,
        default=0,
        help="Override HTTP read timeout in seconds.",
    )
    parser.add_argument(
        "--host",
        default=None,
        help="Override proxy host IP (defaults to LITELLM_HOST, MESH_BIND_IP, or 127.0.0.1).",
    )
    parser.add_argument(
        "--tool-test",
        action="store_true",
        help="Run a two-turn OpenAI function-calling round-trip check.",
    )
    return parser


def runToolRoundTrip(
    url: str,
    headers: Dict[str, str],
    model_name: str,
    req_timeout: int,
) -> int:
    """Execute a two-turn tool-call round-trip and fail closed on loops."""
    import json

    tools = [
        {
            "type": "function",
            "function": {
                "name": "get_node_temp",
                "description": "Return current thermal sensor temperature for a node.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "host": {"type": "string"},
                    },
                    "required": ["host"],
                },
            },
        }
    ]
    user_msg = {
        "role": "user",
        "content": "Use get_node_temp to check host spark1 and report the celsius value.",
    }
    print(f"--- Running 2-Turn Tool-Call Round-Trip on {model_name} ---")
    res1 = requests.post(
        url,
        headers=headers,
        json={
            "model": model_name,
            "messages": [user_msg],
            "tools": tools,
            "tool_choice": "auto",
            "temperature": 0.0,
        },
        timeout=req_timeout,
    )
    if res1.status_code != 200:
        sys.stderr.write(f"FAILURE (Turn 1 HTTP {res1.status_code}): {res1.text}\n")
        return 1

    msg1 = res1.json()["choices"][0]["message"]
    tool_calls = msg1.get("tool_calls") or []
    if not tool_calls:
        sys.stderr.write(
            "FAILURE: Model returned text instead of structured tool_calls:\n"
            f"{msg1.get('content')}\n"
        )
        return 1
    first_call = tool_calls[0]
    fn_name = (first_call.get("function") or {}).get("name")
    raw_args = (first_call.get("function") or {}).get("arguments") or "{}"
    try:
        parsed_args = json.loads(raw_args)
    except ValueError:
        parsed_args = None
    if fn_name != "get_node_temp" or not isinstance(parsed_args, dict):
        sys.stderr.write(f"FAILURE: Unexpected tool payload: {first_call}\n")
        return 1

    tool_reply = {
        "role": "tool",
        "tool_call_id": first_call.get("id") or "call_test_1",
        "name": "get_node_temp",
        "content": json.dumps({"host": "spark1", "temp_c": 41.5}),
    }
    res2 = requests.post(
        url,
        headers=headers,
        json={
            "model": model_name,
            "messages": [user_msg, msg1, tool_reply],
            "tools": tools,
            "temperature": 0.0,
        },
        timeout=req_timeout,
    )
    if res2.status_code != 200:
        sys.stderr.write(f"FAILURE (Turn 2 HTTP {res2.status_code}): {res2.text}\n")
        return 1

    msg2 = res2.json()["choices"][0]["message"]
    if msg2.get("tool_calls"):
        sys.stderr.write(f"FAILURE: Model re-emitted tool_calls on Turn 2: {msg2}\n")
        return 1
    final_text = str(msg2.get("content") or "").strip()
    print(f"SUCCESS (Tool round-trip verified on {model_name})")
    print("-" * 40)
    print(final_text)
    print("-" * 40)
    return 0

def main(argv: Optional[Sequence[str]] = None) -> int:
    """Send a tier test prompt or tool round-trip to LiteLLM proxy."""
    args = buildParser().parse_args(argv)
    agent_root = core.HostPaths.inferAgentRoot(__file__)
    loadProxyEnv(agent_root)

    master_key = os.getenv("ACTIVE_PROXY_KEY") or os.getenv("LITELLM_MASTER_KEY")
    port = os.getenv("LITELLM_PORT", "4000")
    host = (
        args.host
        or os.getenv("LITELLM_HOST")
        or os.getenv("MESH_BIND_IP")
        or "127.0.0.1"
    )

    if not master_key:
        sys.stderr.write(
            "FATAL: ACTIVE_PROXY_KEY not found in SecretStore, environment, "
            f"or .env files under {agent_root}.\n"
        )
        return 1

    url = f"http://{host}:{port}/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {master_key}",
        "Content-Type": "application/json",
    }
    req_timeout = (
        args.timeout if args.timeout > 0 else DEFAULT_TIMEOUTS[args.type]
    )
    if args.tool_test:
        try:
            return runToolRoundTrip(
                url, headers, MODEL_MAP[args.type], req_timeout
            )
        except Exception as exc:
            sys.stderr.write(f"ERROR: Tool round-trip failed: {exc}\n")
            return 1

    payload = {
        "model": MODEL_MAP[args.type],
        "messages": [{"role": "user", "content": PROMPTS[args.type]}],
        "temperature": 0.1,
    }

    print(
        f"--- Sending {args.type.upper()} request to LiteLLM Proxy "
        f"(timeout={req_timeout}s) ---"
    )
    print(f"Endpoint: {url}")
    print(f"Prompt:   '{PROMPTS[args.type]}'\n")

    try:
        response = requests.post(
            url, headers=headers, json=payload, timeout=req_timeout
        )
    except Exception as exc:
        sys.stderr.write(
            f"ERROR: Connection failed. Is the proxy running on {host}:{port}?\n"
            f"Details: {exc}\n"
        )
        return 1

    if response.status_code != 200:
        sys.stderr.write(
            f"FAILURE: Received HTTP {response.status_code}\n{response.text}\n"
        )
        return 1

    result = response.json()
    content = result["choices"][0]["message"]["content"]
    actual_model = result.get("model", "unknown")
    print(f"SUCCESS (Routed to: {actual_model})")
    print("-" * 40)
    print(content)
    print("-" * 40)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
