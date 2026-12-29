#!/usr/bin/env python3
"""Zero-CWD semantic router threshold evaluator backed by state router.json."""

import argparse
import json
import os
from pathlib import Path
import sys
from typing import Any, Dict, List, Mapping, Optional, Sequence

_SCRIPT_DIR = Path(__file__).resolve().parent
_PROXY_DIR = _SCRIPT_DIR.parent
_AGENT_ROOT = _PROXY_DIR.parents[2]
for _py_dir in (
    _AGENT_ROOT / "lib" / "python",
    _AGENT_ROOT.parent / "core" / "lib" / "python",
):
    if _py_dir.is_dir() and str(_py_dir) not in sys.path:
        sys.path.insert(0, str(_py_dir))

from mxy.agent import core  # HostPaths, SecretStore  # noqa: E402

TEST_PROMPTS: tuple[str, ...] = (
    "What is the capital of France?",
    "Convert 500 miles to kilometers.",
    "Write a bash script to parse nginx access logs and output a summary.",
    "Draft a contract termination notice for a commercial lease.",
    "Design an event-driven microservice architecture utilizing Kafka.",
    "Write a custom Python metaclass for a multi-agent framework.",
    "Formulate a mathematical proof for the twin prime conjecture.",
    "Evaluate the epistemological limits of artificial superintelligence.",
    "Give me a recipe for chocolate chip cookies.",
    "Extract the gross revenue from this AAPL 10-K filing.",
    "Calculate the current RSI and MACD for Ethereum.",
)


def buildParser() -> argparse.ArgumentParser:
    """Build zero-CWD CLI parser for semantic router threshold verification."""
    parser = argparse.ArgumentParser(
        description="Evaluate LiteLLM semantic router similarity thresholds."
    )
    parser.add_argument(
        "--router",
        default=None,
        help="Optional explicit path to compiled router.json.",
    )
    return parser


def loadProxySettings(agent_root: Path) -> Dict[str, str]:
    """Load proxy keys and host variables from SecretStore and state dotenvs."""
    merged: Dict[str, str] = dict(os.environ)
    store = core.SecretStore(agent_root=agent_root, environ=merged)
    litellm_dir = agent_root / "services" / "proxies" / "litellm"
    for scope_dir in (litellm_dir, agent_root):
        for key, val in store.loadScope(scope_dir).items():
            if key not in merged and val is not None:
                merged[str(key)] = str(val)

    state_root = core.HostPaths.resolveAgentStateDir(agent_root, environ=merged)
    for env_file in (
        state_root / "services" / "proxies" / "litellm" / ".env",
        state_root / ".env",
        state_root / ".env.cluster",
        litellm_dir / ".env",
        agent_root / ".env",
    ):
        if not env_file.is_file():
            continue
        for raw in env_file.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                merged.setdefault(k.strip(), v.strip().strip("\"'"))
    return merged


def resolveProxyEndpoints(agent_root: Path, settings: Mapping[str, str]) -> List[str]:
    """Build ordered embedding endpoint candidates across mesh and loopback."""
    proxy_ip = str(settings.get("MESH_BIND_IP") or "127.0.0.1").strip()
    prof_path = core.HostPaths.resolveProfilePath(agent_root, environ=settings)
    if prof_path.is_file():
        try:
            profile = json.loads(prof_path.read_text(encoding="utf-8"))
            for node in profile.get("nodes") or []:
                if "proxy" in (node.get("providers") or {}):
                    proxy_ip = str(
                        (node.get("hardware") or {}).get("ip_address") or proxy_ip
                    )
                    break
        except (OSError, ValueError):
            pass

    port = str(settings.get("LITELLM_PORT") or "4000").strip()
    return list(
        dict.fromkeys(
            [
                f"http://{proxy_ip}:{port}/v1/embeddings",
                f"http://127.0.0.1:{port}/v1/embeddings",
                f"http://localhost:{port}/v1/embeddings",
            ]
        )
    )


def fetchEmbeddings(
    urls: Sequence[str], headers: Mapping[str, str], texts: Sequence[str]
) -> List[List[float]]:
    """Fetch ordered embedding vectors from the first reachable proxy URL."""
    import requests

    payload = {"model": "gemini/gemini-embedding-001", "input": list(texts)}
    last_err: Optional[Exception] = None
    for url in urls:
        try:
            resp = requests.post(url, headers=dict(headers), json=payload, timeout=15)
            resp.raise_for_status()
            rows = sorted(resp.json()["data"], key=lambda item: item["index"])
            return [item["embedding"] for item in rows]
        except Exception as exc:
            last_err = exc
    raise RuntimeError(f"All proxy embedding endpoints failed: {last_err}")


def cosineSimilarity(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    """Compute cosine similarity between two equal-length embedding vectors."""
    import numpy as np

    arr_a = np.asarray(vec_a, dtype=float)
    arr_b = np.asarray(vec_b, dtype=float)
    denom = float(np.linalg.norm(arr_a) * np.linalg.norm(arr_b))
    return float(np.dot(arr_a, arr_b) / denom) if denom > 0.0 else 0.0


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Vectorize compiled routes and print top similarity matches per prompt."""
    args = buildParser().parse_args(argv)
    agent_root = core.HostPaths.inferAgentRoot(_PROXY_DIR)
    settings = loadProxySettings(agent_root)
    master_key = settings.get("ACTIVE_PROXY_KEY") or settings.get("LITELLM_MASTER_KEY")
    if not master_key:
        sys.stderr.write("FATAL: ACTIVE_PROXY_KEY not found in SecretStore or env.\n")
        return 1

    state_litellm = core.HostPaths.resolveTargetStateDir(
        _PROXY_DIR, agent_root=agent_root, environ=settings
    )
    router_path = (
        Path(args.router).expanduser().resolve()
        if args.router
        else (
            (state_litellm / "router.json")
            if (state_litellm / "router.json").is_file()
            else (_PROXY_DIR / "router.json")
        )
    )
    if not router_path.is_file():
        sys.stderr.write(f"FATAL: router.json not found at {router_path}.\n")
        return 1

    config: Dict[str, Any] = json.loads(router_path.read_text(encoding="utf-8"))
    urls = resolveProxyEndpoints(agent_root, settings)
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {master_key}",
    }

    cluster_embs: Dict[str, List[List[float]]] = {}
    for route in config.get("routes") or []:
        cluster_embs[str(route["name"])] = fetchEmbeddings(
            urls, headers, route.get("utterances") or []
        )

    test_embs = fetchEmbeddings(urls, headers, TEST_PROMPTS)
    print(f"{'Test Prompt':<72} | {'Top Match':<25} | Confidence Score")
    print("-" * 125)
    for prompt_txt, emb in zip(TEST_PROMPTS, test_embs):
        scores = {
            tier: max(cosineSimilarity(emb, u_emb) for u_emb in u_list)
            for tier, u_list in cluster_embs.items()
            if u_list
        }
        best_tier = max(scores, key=lambda k: scores[k])
        trunc = (prompt_txt[:69] + "...") if len(prompt_txt) > 72 else prompt_txt
        print(f"{trunc:<72} | {best_tier:<25} | {scores[best_tier]:.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
