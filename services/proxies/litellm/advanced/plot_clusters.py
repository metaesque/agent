#!/usr/bin/env python3
"""Zero-CWD 2D t-SNE scatter plotter for evacuated LiteLLM router.json routes."""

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

PALETTE: tuple[str, ...] = (
    "#1f77b4",
    "#2ca02c",
    "#ff7f0e",
    "#d62728",
    "#9467bd",
    "#8c564b",
    "#e377c2",
    "#7f7f7f",
    "#bcbd22",
    "#17becf",
)


def buildParser() -> argparse.ArgumentParser:
    """Build zero-CWD CLI parser for semantic router cluster plotting."""
    parser = argparse.ArgumentParser(
        description="Render a 2D t-SNE scatter plot of LiteLLM semantic routes."
    )
    parser.add_argument(
        "--router",
        default=None,
        help="Optional explicit path to compiled router.json.",
    )
    parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Optional output PNG path (defaults to state/agent litellm dir).",
    )
    return parser


def loadProxySettings(agent_root: Path) -> Dict[str, str]:
    """Load proxy credentials from SecretStore and evacuated state dotenvs."""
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
    """Build ordered embedding endpoint URLs from state profile and loopback."""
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


def renderScatterPlot(
    vectors: Sequence[Sequence[float]],
    labels: Sequence[tuple[str, str]],
    out_path: Path,
) -> None:
    """Project route embeddings with 2D t-SNE and save scatter PNG to out_path."""
    import matplotlib.pyplot as plt
    import numpy as np
    from sklearn.manifold import TSNE

    matrix = np.asarray(vectors, dtype=float)
    perplexity = max(1, min(15, len(matrix) - 1))
    tsne = TSNE(
        n_components=2,
        perplexity=perplexity,
        random_state=42,
        init="pca",
        learning_rate="auto",
    )
    proj = tsne.fit_transform(matrix)
    tier_names = [item[0] for item in labels]
    tier_colors = [item[1] for item in labels]

    plt.figure(figsize=(12, 8))
    for tier, color in zip(
        dict.fromkeys(tier_names), dict.fromkeys(tier_colors)
    ):
        indices = [i for i, lbl in enumerate(tier_names) if lbl == tier]
        plt.scatter(
            proj[indices, 0],
            proj[indices, 1],
            c=color,
            label=tier,
            alpha=0.7,
            edgecolors="w",
            s=100,
        )

    plt.title("Semantic Auto Router Boundaries: 2D t-SNE Projection", fontsize=16)
    plt.xlabel("t-SNE Dimension 1", fontsize=12)
    plt.ylabel("t-SNE Dimension 2", fontsize=12)
    plt.legend(
        title="Complexity Tiers / Agents",
        fontsize=10,
        title_fontsize=12,
        bbox_to_anchor=(1.05, 1),
        loc="upper left",
    )
    plt.grid(True, linestyle="--", alpha=0.5)
    plt.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(out_path, dpi=300, bbox_inches="tight")


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Vectorize router.json utterances and write 2D t-SNE PNG under state."""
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
    routes = config.get("routes") or []
    if not routes:
        print("No routes found in router.json.")
        return 0

    urls = resolveProxyEndpoints(agent_root, settings)
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {master_key}",
    }
    all_vecs: List[List[float]] = []
    labels: List[tuple[str, str]] = []
    for idx, route in enumerate(routes):
        tier = str(route["name"])
        utts = route.get("utterances") or []
        vecs = fetchEmbeddings(urls, headers, utts)
        all_vecs.extend(vecs)
        labels.extend([(tier, PALETTE[idx % len(PALETTE)])] * len(vecs))

    out_path = (
        Path(args.output).expanduser().resolve()
        if args.output
        else (state_litellm / "semantic_clusters.png")
    )
    renderScatterPlot(all_vecs, labels, out_path)
    print(f"Plot saved to {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
