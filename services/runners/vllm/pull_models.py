#!/usr/bin/env python3
"""Zero-CWD Docker layer and Hugging Face shard puller with speed telemetry."""

import http.client
import json
import os
import re
import socket
import subprocess
import time
import argparse
from pathlib import Path
import sys
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple
import urllib.request

_SERVICE_DIR = Path(__file__).resolve().parent
_AGENT_ROOT = _SERVICE_DIR.parents[2]
for _py_dir in (
    _AGENT_ROOT / "lib" / "python",
    _AGENT_ROOT.parent / "core" / "lib" / "python",
):
    if _py_dir.is_dir() and str(_py_dir) not in sys.path:
        sys.path.insert(0, str(_py_dir))

from mxy.agent import core, services  # HostPaths, VllmPuller  # noqa: E402



def formatBytes(num_bytes: float) -> str:
    """Delegate byte formatting to mxy.agent.services.VllmPuller."""
    return services.VllmPuller.formatBytes(num_bytes)


def formatEta(seconds: float) -> str:
    """Delegate ETA formatting to mxy.agent.services.VllmPuller."""
    return services.VllmPuller.formatEta(seconds)


def parseImageRef(image_ref: str) -> Tuple[str, str]:
    """Delegate Docker image ref parsing to mxy.agent.services.VllmPuller."""
    return services.VllmPuller.parseImageRef(image_ref)



def loadVllmConfig(agent_root: Path) -> Dict[str, str]:
    """Delegate vLLM dotenv and SecretStore loading to VllmPuller."""
    return services.VllmPuller(agent_root=agent_root).loadConfig()


def parseDockerEvent(
    evt: Mapping[str, Any],
    layers: Dict[str, Dict[str, Any]],
    now: float,
) -> Optional[str]:
    """Delegate Docker pull JSON event parsing to VllmPuller."""
    return services.VllmPuller.parseDockerEvent(evt, layers, now)


def pullDockerImage(
    image_ref: str,
    sock_path: str = "/var/run/docker.sock",
    log_interval: float = 3.0,
) -> None:
    """Delegate Docker image pulling to mxy.agent.services.VllmPuller."""
    services.VllmPuller().pullDockerImage(
        image_ref, sock_path=sock_path, log_interval=log_interval
    )


def fetchHfManifest(
    repo_id: str, token: str = ""
) -> Tuple[str, List[Tuple[str, int]]]:
    """Delegate Hugging Face manifest fetching to VllmPuller."""
    return services.VllmPuller().fetchHfManifest(repo_id, token=token)


def copyFromPeerCache(
    repo_id: str,
    dest_dir: Path,
    peer_roots: Sequence[Path],
    log_interval: float = 2.0,
) -> bool:
    """Delegate peer shard mirroring to mxy.agent.services.VllmPuller."""
    return services.VllmPuller().copyFromPeerCache(
        repo_id, dest_dir, peer_roots, log_interval=log_interval
    )


def downloadOneShard(
    opener: urllib.request.OpenerDirector,
    repo_id: str,
    sha: str,
    rname: str,
    fsize: int,
    dest_dir: Path,
    token: str,
    idx: int,
    count: int,
    prior_bytes: int,
    grand_tot: int,
    log_interval: float,
) -> int:
    """Delegate single-shard resumable download to VllmPuller."""
    return services.VllmPuller()._downloadOneShard(
        opener,
        repo_id,
        sha,
        rname,
        fsize,
        dest_dir,
        token,
        idx,
        count,
        prior_bytes,
        grand_tot,
        log_interval,
    )


def pullHfModel(
    repo_id: str,
    hf_root: Path,
    token: str = "",
    peer_roots: Optional[Sequence[Path]] = None,
    log_interval: float = 3.0,
) -> Path:
    """Delegate Hugging Face model staging to mxy.agent.services.VllmPuller."""
    return services.VllmPuller().pullHfModel(
        repo_id,
        hf_root,
        token=token,
        peer_roots=peer_roots,
        log_interval=log_interval,
    )


SHELL_ENV_PREFIXES: Tuple[str, ...] = (
    "VLLM_",
    "MESH_",
    "ACTIVE_",
    "HF_",
    "EXTERNAL_",
)


def formatShellEnv(cfg: Mapping[str, str]) -> str:
    """Delegate POSIX shell export formatting to VllmPuller."""
    return services.VllmPuller.formatShellEnv(cfg)

def buildParser() -> argparse.ArgumentParser:
    """Build zero-CWD CLI argument parser for vLLM image and model staging."""
    parser = argparse.ArgumentParser(
        description="Pull vLLM Docker image and Hugging Face shards with telemetry."
    )
    parser.add_argument("framework_root", nargs="?", default=None)
    parser.add_argument("--image-only", action="store_true")
    parser.add_argument("--models-only", action="store_true")
    parser.add_argument("--shell-env", action="store_true")
    parser.add_argument("--interval", type=float, default=3.0)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Stage assigned vLLM container image and Hugging Face model shards."""
    args = buildParser().parse_args(argv)
    agent_root = (
        Path(args.framework_root).expanduser().resolve()
        if args.framework_root
        else core.HostPaths.inferAgentRoot(_SERVICE_DIR)
    )
    puller = services.VllmPuller(agent_root=agent_root)
    if args.shell_env:
        rendered = puller.formatShellEnv(puller.loadConfig())
        if rendered:
            print(rendered, flush=True)
        return 0
    return puller.stageAll(
        image_only=bool(args.image_only),
        models_only=bool(args.models_only),
        interval=float(args.interval),
    )


if __name__ == "__main__":
    raise SystemExit(main())
