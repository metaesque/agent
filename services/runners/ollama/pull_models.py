#!/usr/bin/env python3
"""Zero-CWD Ollama model puller and hot-primary VRAM pre-warmer."""

import argparse
import json
import os
from pathlib import Path
import re
import sys
import time
from typing import Any, Dict, List, Mapping, Optional, Sequence
import urllib.request

_SERVICE_DIR = Path(__file__).resolve().parent
_AGENT_ROOT = _SERVICE_DIR.parents[2]
for _py_dir in (
    _AGENT_ROOT / "lib" / "python",
    _AGENT_ROOT.parent / "core" / "lib" / "python",
):
    if _py_dir.is_dir() and str(_py_dir) not in sys.path:
        sys.path.insert(0, str(_py_dir))

from mxy.agent import core  # HostPaths, SecretStore  # noqa: E402


def buildParser() -> argparse.ArgumentParser:
    """Build zero-CWD CLI parser for Ollama target model synchronization."""
    parser = argparse.ArgumentParser(
        description="Validate, pull, and pre-warm assigned local Ollama models."
    )
    parser.add_argument(
        "framework_root",
        nargs="?",
        default=None,
        help="Optional explicit Meta(Agent) root directory.",
    )
    return parser


def _readDotenv(env_path: Path, out: Dict[str, str]) -> None:
    """Read simple KEY=VALUE lines from env_path when present on disk."""
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        clean_k = key.strip()
        if clean_k and clean_k not in out:
            out[clean_k] = val.strip().strip("\"'")


def loadRunnerConfig(agent_root: Path) -> Dict[str, str]:
    """Merge process env, evacuated state/agent dotenvs, and SecretStore."""
    cfg: Dict[str, str] = {}
    state_root = core.HostPaths.resolveAgentStateDir(agent_root)
    ollama_dir = agent_root / "services" / "runners" / "ollama"
    gw_dir = agent_root / "services" / "gateways" / "openclaw"
    has_gateway = (agent_root / "services" / "gateway").is_symlink()

    env_files: List[Path] = [
        state_root / "services" / "runners" / "ollama" / ".env",
        state_root / ".env",
        state_root / ".env.cluster",
        ollama_dir / ".env",
        agent_root / ".env",
    ]
    scope_dirs: List[Path] = [ollama_dir, agent_root]
    if has_gateway:
        env_files.insert(
            1, state_root / "services" / "gateways" / "openclaw" / ".env"
        )
        env_files.append(gw_dir / ".env")
        scope_dirs.insert(1, gw_dir)

    for env_file in env_files:
        _readDotenv(env_file, cfg)

    store = core.SecretStore(agent_root=agent_root)
    for scope_dir in scope_dirs:
        for key, val in store.loadScope(scope_dir).items():
            if key not in cfg and val is not None:
                cfg[str(key)] = str(val)
    return cfg


def resolveProbeEndpoint(cfg: Mapping[str, str]) -> tuple[str, str]:
    """Resolve active Ollama probe host and port from config or environment."""
    port = str(
        os.environ.get("OLLAMA_PORT") or cfg.get("OLLAMA_PORT") or "11434"
    ).strip()
    raw_host = str(
        os.environ.get("OLLAMA_HOST")
        or cfg.get("OLLAMA_HOST")
        or os.environ.get("MESH_BIND_IP")
        or cfg.get("MESH_BIND_IP")
        or "127.0.0.1"
    ).strip()
    bind_ip = raw_host.split(":", 1)[0].strip()
    if not bind_ip or bind_ip == "0.0.0.0":
        bind_ip = "127.0.0.1"
    return bind_ip, port


def cleanModelTokens(raw_text: str) -> List[str]:
    """Normalize space- or comma-separated Ollama tags while dropping virtual IDs."""
    tokens: List[str] = []
    for tok in re.split(r"[\s,]+", str(raw_text or "")):
        cleaned = re.sub(r"^ollama(_chat)?/", "", tok.strip("\"'[] "))
        if (
            cleaned
            and not cleaned.endswith("-model")
            and not cleaned.startswith(("gemini/", "openai/", "change_me_to_"))
        ):
            tokens.append(cleaned)
    return list(dict.fromkeys(tokens))


def normalizeKeepAlive(raw_keep_alive: str) -> Any:
    """Convert -1 string to integer -1 so Ollama pins models indefinitely."""
    text = str(raw_keep_alive or "-1").strip().strip("\"'")
    if not text or text == "-1":
        return -1
    return int(text) if text.lstrip("-").isdigit() else text


def resolveModelPlan(
    cfg: Mapping[str, str],
    has_gateway: bool = False,
    environ: Optional[Mapping[str, str]] = None,
) -> tuple[List[str], Optional[str]]:
    """Return deduplicated pull list and single primary hot pre-warm model."""
    env = environ if environ is not None else os.environ
    primary = cleanModelTokens(
        str(env.get("OLLAMA_PRIMARY_MODEL") or cfg.get("OLLAMA_PRIMARY_MODEL") or "")
    )
    targets = cleanModelTokens(
        str(env.get("OLLAMA_TARGET_MODELS") or cfg.get("OLLAMA_TARGET_MODELS") or "")
    )
    specialty = cleanModelTokens(
        str(
            env.get("OLLAMA_SPECIALTY_MODELS")
            or cfg.get("OLLAMA_SPECIALTY_MODELS")
            or ""
        )
    )
    judge = (
        cleanModelTokens(
            str(
                env.get("OPENCLAW_JUDGE_MODEL")
                or cfg.get("OPENCLAW_JUDGE_MODEL")
                or ""
            )
        )
        if has_gateway
        else []
    )
    pull_list = list(dict.fromkeys([*primary, *targets, *judge, *specialty]))
    if primary:
        hot_model: Optional[str] = primary[0]
    elif "gemma4:e4b" in pull_list:
        hot_model = "gemma4:e4b"
    elif targets:
        hot_model = targets[0]
    else:
        hot_model = None
    return pull_list, hot_model


def isDumbTerminal(
    environ: Optional[Mapping[str, str]] = None,
    isatty: Optional[bool] = None,
) -> bool:
    """Return True when stdout lacks ANSI cursor control (TERM=dumb or TRAMP)."""
    env = environ if environ is not None else os.environ
    tty_ok = sys.stdout.isatty() if isatty is None else bool(isatty)
    term = str(env.get("TERM") or "").strip().lower()
    if not tty_ok or term in ("", "dumb"):
        return True
    return bool(env.get("INSIDE_EMACS") or env.get("NO_COLOR"))

def pullOneModel(
    host: str,
    port: str,
    model_name: str,
    dumb_term: Optional[bool] = None,
) -> None:
    """Stream /api/pull progress with TERM=dumb and Emacs TRAMP line fallback."""
    t0 = time.time()
    use_lines = isDumbTerminal() if dumb_term is None else bool(dumb_term)
    interval = 3.0 if use_lines else 0.25
    print(f"  -> Pulling {model_name} via {host}:{port}...", flush=True)
    url = f"http://{host}:{port}/api/pull"
    payload = json.dumps({"name": model_name, "stream": True}).encode("utf-8")
    req = urllib.request.Request(
        url, data=payload, headers={"Content-Type": "application/json"}
    )

    try:
        with urllib.request.urlopen(req, timeout=3600) as resp:
            last_print = 0.0
            printed_bar = False
            for raw_line in resp:
                line = raw_line.decode("utf-8", errors="ignore").strip()
                if not line:
                    continue
                try:
                    evt = json.loads(line)
                except ValueError:
                    continue

                total = int(evt.get("total") or 0)
                comp = int(evt.get("completed") or 0)
                now = time.time()
                if total > 0 and (now - last_print >= interval or comp == total):
                    last_print = now
                    pct = (comp / total) * 100.0
                    elapsed = max(0.001, now - t0)
                    speed_mbs = (comp / (1024 * 1024)) / elapsed
                    rem_sec = (
                        ((total - comp) / (comp / elapsed)) if comp > 0 else 0
                    )
                    if use_lines:
                        digest = str(evt.get("digest") or "")[-12:]
                        lbl = f" {digest}" if digest else ""
                        print(
                            f"     [{model_name}{lbl}] {pct:5.1f}% "
                            f"({comp / (1024**3):.2f}/{total / (1024**3):.2f} GB) | "
                            f"{speed_mbs:5.1f} MB/s | ETA: {int(rem_sec)}s",
                            flush=True,
                        )
                    else:
                        printed_bar = True
                        filled = int(24 * comp // total)
                        bar = "#" * filled + "-" * (24 - filled)
                        sys.stdout.write(
                            f"\r     [{bar}] {pct:5.1f}% "
                            f"({comp / (1024**3):.2f}/{total / (1024**3):.2f} GB) | "
                            f"{speed_mbs:5.1f} MB/s | ETA: {int(rem_sec)}s   "
                        )
                        sys.stdout.flush()

            total_elapsed = time.time() - t0
            if printed_bar:
                sys.stdout.write("\n")
            print(
                f"     Done: {model_name} verified in {total_elapsed:.1f}s.",
                flush=True,
            )
    except Exception as exc:
        print(f"\nWARNING: Failed to pull {model_name}: {exc}", flush=True)


def prewarmModel(
    host: str,
    port: str,
    model_name: str,
    keep_alive: str,
    num_ctx: int = 32768,
) -> None:
    """Pre-load primary hot model_name at target num_ctx to prevent reloads."""
    t0 = time.time()
    ka_val = normalizeKeepAlive(keep_alive)
    ctx_val = max(2048, int(num_ctx))
    print(
        f"  -> Pre-warming primary hot model {model_name} "
        f"(keep_alive={ka_val}, num_ctx={ctx_val})...",
        flush=True,
    )
    url = f"http://{host}:{port}/api/generate"
    payload = json.dumps(
        {
            "model": model_name,
            "prompt": "",
            "keep_alive": ka_val,
            "options": {"num_ctx": ctx_val},
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        url, data=payload, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=300) as resp:
            resp.read()
        print(
            f"     Done: {model_name} pre-warmed in {time.time() - t0:.1f}s.",
            flush=True,
        )
    except Exception as exc:
        print(f"WARNING: Failed to pre-warm {model_name}: {exc}", flush=True)


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Pull all assigned models and pre-warm only the primary hot model."""
    args = buildParser().parse_args(argv)
    agent_root = (
        Path(args.framework_root).expanduser().resolve()
        if args.framework_root
        else core.HostPaths.inferAgentRoot(_SERVICE_DIR)
    )
    cfg = loadRunnerConfig(agent_root)
    host, port = resolveProbeEndpoint(cfg)
    keep_alive = str(
        os.environ.get("OLLAMA_KEEP_ALIVE")
        or cfg.get("OLLAMA_KEEP_ALIVE")
        or "-1"
    )
    raw_ctx = str(
        os.environ.get("OLLAMA_NUM_CTX")
        or cfg.get("OLLAMA_NUM_CTX")
        or "32768"
    ).strip()
    num_ctx = int(raw_ctx) if raw_ctx.isdigit() else 32768
    has_gateway = (agent_root / "services" / "gateway").is_symlink()
    models, hot_model = resolveModelPlan(cfg, has_gateway=has_gateway)

    if not models:
        print("  -> No local Ollama models assigned to this node.", flush=True)
        return 0

    for model_name in models:
        pullOneModel(host, port, model_name)

    if hot_model:
        prewarmModel(host, port, hot_model, keep_alive, num_ctx=num_ctx)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
